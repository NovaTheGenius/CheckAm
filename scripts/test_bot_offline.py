"""Offline Telegram bot test: real scoring + real DB, fake Telegram API (nothing is sent).
Run: python -m scripts.test_bot_offline   (from the project root)"""
import asyncio, io, contextlib
from app import telegram_bot as tb
from app.db import connect

SENT = []
async def fake_tg(method, **p):
    SENT.append((method, p))
    if method == "getChatMember": return {"ok": True, "result": {"status": "member"}}
    return {"ok": True, "result": {}}
tb.tg = fake_tg

CHAT = -100999000111
def msg(text, chat=CHAT, kind="supergroup", uid=42):
    return {"update_id": 1, "message": {"message_id": 1, "chat": {"id": chat, "type": kind, "title": "QA group"},
            "from": {"id": uid, "first_name": "QA"}, "text": text}}
CASES = [
    ("group: BONK pump-style link", msg("ape this https://dexscreener.com/solana/DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"), "reply"),
    ("group: same token again (dedup)", msg("DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"), "silent"),
    ("group: a WALLET address", msg("send to 9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM pls"), "silent"),
    ("group: system program address", msg("11111111111111111111111111111111"), "silent"),
    ("group: plain chat", msg("gm everyone, who's watching the match"), "silent"),
    ("group: FG honeypot (pump.fun link)", msg("pump.fun/coin/69BybHTt8gdHKxes3xfrX4XByPS1uvbRkTsg3m9Vpump 100x"), "reply"),
    ("DM: wallet address", msg("9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM", chat=4242, kind="private"), "reply"),
    ("DM: /check wif ngn", msg("/check wif ngn", chat=4242, kind="private"), "reply"),
]
async def main():
    tb._init()
    with connect() as c:
        c.execute("DELETE FROM tg_seen WHERE chat_id IN (?, ?)", (str(CHAT), "4242"))
    ok = True
    for name, upd, expect in CASES:
        SENT.clear(); log = io.StringIO()
        with contextlib.redirect_stdout(log):
            await tb.handle_update(upd)
        msgs = [p.get("text", "") for m, p in SENT if m == "sendMessage"]
        got = "reply" if msgs else "silent"
        crash = "[live_check]" in log.getvalue()
        good = got == expect and not crash
        ok &= good
        first = msgs[0].splitlines()[0][:70] if msgs else ""
        print(f"{'PASS' if good else 'FAIL'}  {name:36s} expected {expect:6s} got {got:6s} {'CRASH LOGGED' if crash else ''} {first}")
    with connect() as c:
        c.execute("DELETE FROM tg_seen WHERE chat_id IN (?, ?)", (str(CHAT), "4242"))
    print("ALL PASS" if ok else "SOME FAILED")
asyncio.run(main())
