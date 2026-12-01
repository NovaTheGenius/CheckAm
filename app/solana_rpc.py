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


async def _rpc(method: str, params: list) -> dict | None:
    try:
        async with httpx.AsyncClient(timeout=12) as c:
            r = await c.post(settings.solana_rpc_url, json={
                "jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            r.raise_for_status()
            return r.json().get("result")
    except Exception:
        return None


def _parse_trap(ext: dict) -> dict | None:
    """Token-2022 extension -> trap dict {label, detail, severity: hard|soft} or None.
    hard = forces Avoid. soft = shown as a warning (creator *could* turn it on later)."""
    etype = ext.get("extension", "")
    st = ext.get("state", {}) or {}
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
    res = await _rpc("getAccountInfo", [mint, {"encoding": "jsonParsed"}])
    if not res or not res.get("value"):
        return {}
    data = res["value"].get("data", {})
    program = data.get("program")
    is_2022 = program == "spl-token-2022"
    parsed = data.get("parsed", {}).get("info", {})
    traps = []
    if is_2022:
        for ext in parsed.get("extensions", []):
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
    """Wallet X-Ray: every SPL / Token-2022 holding for a wallet address."""
    out = []
    for program in (TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
        res = await _rpc("getTokenAccountsByOwner", [
            wallet, {"programId": program}, {"encoding": "jsonParsed"}])
        if not res or not res.get("value"):
            continue
        for acc in res["value"]:
            info = acc.get("account", {}).get("data", {}).get("parsed", {}).get("info", {})
            mint = info.get("mint")
            amount = float(info.get("tokenAmount", {}).get("uiAmount") or 0)
            if mint and amount > 0:
                out.append({"mint": mint, "amount": amount, "is_2022": program == TOKEN_2022_PROGRAM})
    return out


async def get_largest_holders(mint: str) -> dict:
    """Fallback concentration source for brand-new tokens CoinGecko hasn't
    indexed yet: top-20 token accounts + total supply, straight from chain."""
    import asyncio as _a
    largest, supply = await _a.gather(
        _rpc("getTokenLargestAccounts", [mint]),
        _rpc("getTokenSupply", [mint]),
    )
    try:
        total = float(supply["value"]["uiAmount"] or 0)
        accts = [{"address": a["address"], "amount": float(a.get("uiAmount") or 0)}
                 for a in (largest or {}).get("value", [])]
    except Exception:
        return {}
    if total <= 0 or not accts:
        return {}
    return {"supply": total, "accounts": accts}
