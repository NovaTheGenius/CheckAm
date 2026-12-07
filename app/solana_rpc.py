"""
Solana RPC client (no heavy SDK — raw JSON-RPC over httpx).

Powers: mint/freeze authority checks, Token-2022 trap detection, and
Wallet X-Ray holdings. Free public RPC works; Helius free tier is more
reliable for the demo (set SOLANA_RPC_URL in .env).
"""
import httpx

from app.config import settings

TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"


def _d(v) -> dict:
    """Dict or {}: RPC fields come back as null, or as [bytes, encoding] lists for unparsed accounts."""
    return v if isinstance(v, dict) else {}


def _ui(amount) -> float:
    """Token amount -> float. uiAmount is null for very large balances; uiAmountString is always set."""
    a = _d(amount)
    try:
        return float(a.get("uiAmountString") or a.get("uiAmount") or 0)
    except (TypeError, ValueError):
        return 0.0


class TooLarge(Exception):
    """The RPC answer is bigger than we're willing to hold in memory (e.g. an exchange wallet)."""


MAX_RPC_BYTES = 4_000_000      # every normal answer we need is well under 1 MB


async def _rpc(method: str, params: list, max_bytes: int = MAX_RPC_BYTES, raise_large: bool = False) -> dict | None:
    """One JSON-RPC call. The body is streamed and abandoned past max_bytes: a single
    getTokenAccountsByOwner on a big wallet can be close to 1 GB, enough to crash the function."""
    import json
    try:
        async with httpx.AsyncClient(timeout=12) as c:
            async with c.stream("POST", settings.solana_rpc_url, json={
                    "jsonrpc": "2.0", "id": 1, "method": method, "params": params}) as r:
                r.raise_for_status()
                buf = bytearray()
                async for chunk in r.aiter_bytes():
                    buf += chunk
                    if len(buf) > max_bytes:
                        raise TooLarge(method)
            body = json.loads(buf)
            return body.get("result") if isinstance(body, dict) else None
    except TooLarge:
        if raise_large:
            raise
        return None
    except Exception:
        return None


def _parse_trap(ext: dict) -> dict | None:
    """Token-2022 extension -> trap dict {label, detail, severity: hard|soft} or None.
    hard = forces Avoid. soft = shown as a warning (creator *could* turn it on later)."""
    etype = _d(ext).get("extension", "")
    st = _d(_d(ext).get("state"))
    if etype == "permanentDelegate" and st.get("delegate"):
        return {"severity": "hard", "label": "Permanent delegate — creator can take tokens from your wallet",
                "detail": "A permanent delegate can move or burn tokens from ANY holder, including you."}
    if etype == "nonTransferable":
        return {"severity": "hard", "label": "Token can't be transferred",
                "detail": "This token is non-transferable — you could never sell it."}
    if etype == "transferFeeConfig":
        bps = max(int((st.get("newerTransferFee") or {}).get("transferFeeBasisPoints") or 0),
                  int((st.get("olderTransferFee") or {}).get("transferFeeBasisPoints") or 0))
        pct = bps / 100.0
        if pct > 5:
            return {"severity": "hard", "label": f"Hidden transfer tax: {pct:.1f}% per move",
                    "detail": f"Every time this token moves, {pct:.1f}% is skimmed — including when you sell."}
        if pct > 0:
            return {"severity": "soft", "label": f"Transfer fee: {pct:.2f}% per move",
                    "detail": f"Each transfer costs {pct:.2f}%. The creator may be able to raise it."}
        if st.get("transferFeeConfigAuthority"):
            return {"severity": "soft", "label": "A transfer fee can be switched on later",
                    "detail": "Fee is 0% today, but the creator kept the power to add one."}
        return None
    if etype == "defaultAccountState" and "frozen" in str(st.get("accountState", st.get("defaultAccountState", ""))).lower():
        return {"severity": "hard", "label": "Frozen-by-default accounts",
                "detail": "New wallets start frozen — the creator decides who can actually use or sell it."}
    if etype == "transferHook":
        if st.get("programId"):
            return {"severity": "hard", "label": "Transfer hook installed",
                    "detail": "A custom program runs on every transfer — it can block or tax your sells."}
        if st.get("authority"):
            return {"severity": "soft", "label": "A transfer hook can be added later",
                    "detail": "No hook today, but the creator can install one that blocks or taxes transfers."}
    if etype in ("pausableConfig", "pausable") and st.get("authority"):
        return {"severity": "soft", "label": "Creator can pause all transfers",
                "detail": "The token has a pause switch — trading can be halted at any time."}
    return None


async def get_mint_info(mint: str) -> dict:
    """Return authority + Token-2022 trap info for a mint, or {} on failure."""
    res = _d(await _rpc("getAccountInfo", [mint, {"encoding": "jsonParsed"}]))
    if not _d(res.get("value")):
        return {}
    data = res["value"].get("data", {})
    # Wallets, programs and other non-token accounts come back as raw [bytes, encoding], not parsed JSON.
    # Token *accounts* (holdings) parse but have type "account". Neither is a mint, so say so plainly:
    # reading authority fields off them would wrongly look like "no mint authority".
    if (not isinstance(data, dict) or data.get("program") not in ("spl-token", "spl-token-2022")
            or (data.get("parsed") or {}).get("type") != "mint"):
        return {"not_a_mint": True}
    program = data.get("program")
    is_2022 = program == "spl-token-2022"
    parsed = _d(_d(data.get("parsed")).get("info"))
    # A missing field is "unknown", not "renounced": never report a power as gone when we couldn't read it
    if "mintAuthority" not in parsed or "freezeAuthority" not in parsed:
        return {}
    traps = []
    if is_2022:
        for ext in parsed.get("extensions") or []:
            t = _parse_trap(ext)
            if t:
                traps.append(t)
    return {
        "is_token_2022": is_2022,
        "mint_authority_live": parsed.get("mintAuthority") is not None,
        "freeze_authority_live": parsed.get("freezeAuthority") is not None,
        "token2022_traps": traps,
    }


async def get_token_accounts(wallet: str) -> list[dict]:
    """Wallet X-Ray: every SPL / Token-2022 holding for a wallet address.
    Raises TooLarge for wallets with thousands of token accounts (exchanges, programs, airdrop farms)."""
    out = []
    for program in (TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
        res = _d(await _rpc("getTokenAccountsByOwner", [
            wallet, {"programId": program}, {"encoding": "jsonParsed"}], max_bytes=8_000_000, raise_large=True))
        for acc in res.get("value") or []:
            info = _d(_d(_d(_d(_d(acc).get("account")).get("data")).get("parsed")).get("info"))
            mint = info.get("mint")
            amount = _ui(info.get("tokenAmount"))
            if mint and amount > 0:
                out.append({"mint": mint, "amount": amount, "is_2022": program == TOKEN_2022_PROGRAM})
    return out


# ---------- PDA detection (pure Python, no extra deps) ----------
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_P = 2 ** 255 - 19
_D = (-121665 * pow(121666, _P - 2, _P)) % _P
_SQRT_M1 = pow(2, (_P - 1) // 4, _P)


def _b58decode(s: str) -> bytes:
    n = 0
    for ch in s:
        n = n * 58 + _B58.index(ch)
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    return b"\x00" * (len(s) - len(s.lstrip("1"))) + raw


def is_on_curve(address: str) -> bool:
    """True for normal keypair wallets; False for PDAs (program-derived addresses).
    Pools, bonding curves, vaults and lockers are all owned by PDAs."""
    try:
        b = _b58decode(address)
    except ValueError:
        return True
    if len(b) != 32:
        return True
    y = int.from_bytes(b, "little") & ((1 << 255) - 1)
    sign = b[31] >> 7
    if y >= _P:
        return False
    x2 = (y * y - 1) * pow(_D * y * y + 1, _P - 2, _P) % _P
    if x2 == 0:
        return sign == 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P != 0:
        x = x * _SQRT_M1 % _P
    return (x * x - x2) % _P == 0


async def get_largest_holders(mint: str) -> dict:
    """Fallback concentration source for brand-new tokens CoinGecko hasn't
    indexed yet: top-20 token accounts + supply + who owns each account.
    Accounts owned by a PDA (pool / bonding curve / vault / locker) are flagged
    program_owned so they're excluded from 'top 10 wallets'."""
    import asyncio as _a
    largest, supply = await _a.gather(
        _rpc("getTokenLargestAccounts", [mint]),
        _rpc("getTokenSupply", [mint]),
    )
    try:
        total = _ui(_d(supply).get("value"))
        accts = [{"address": a["address"], "amount": _ui(a)}
                 for a in _d(largest).get("value") or [] if _d(a).get("address")]
    except Exception:
        return {}
    if total <= 0 or not accts:
        return {}
    infos = await _rpc("getMultipleAccounts", [[a["address"] for a in accts], {"encoding": "jsonParsed"}])
    vals = _d(infos).get("value") or []
    vals = list(vals) + [None] * (len(accts) - len(vals))   # zip() would silently drop unmatched holders
    for a, v in zip(accts, vals):
        owner = _d(_d(_d(_d(v).get("data")).get("parsed")).get("info")).get("owner")
        a["owner"] = owner
        a["program_owned"] = bool(owner) and not is_on_curve(owner)
    return {"supply": total, "accounts": accts}
