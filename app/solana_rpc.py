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
    etype = ext.get("extension", "")
    info = ext.get("state", ext)
    if etype == "permanentDelegate":
        return {"label": "Permanent delegate — creator can take tokens from your wallet",
                "detail": "A permanent delegate can move or burn tokens from ANY holder, including you."}
    if etype == "transferFeeConfig":
        bps = info.get("transferFeeBasisPoints", 0) or 0
        pct = bps / 100.0
        if pct > 5:
            return {"label": f"Hidden transfer fee: {pct:.1f}% per move",
                    "detail": f"Every time this token moves, {pct:.1f}% is skimmed. That's a tax trap."}
        return {"label": f"Transfer fee: {pct:.1f}% per move",
                "detail": f"Moving this token costs a {pct:.1f}% fee."}
    if etype == "defaultAccountState" and str(info.get("defaultAccountState")) == "frozen":
        return {"label": "Frozen-by-default accounts",
                "detail": "New wallets start frozen — the creator controls who can actually use the token."}
    if etype == "transferHook":
        return {"label": "Transfer hook installed",
                "detail": "A program runs on every transfer — it can block or tax your moves."}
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
