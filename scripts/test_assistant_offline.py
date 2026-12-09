"""Offline checks for Ask CheckAm: hype-tactic rules and built-in replies. No network, no DB.
Run from the repo root:  PYTHONPATH=. python3 scripts/test_assistant_offline.py
"""
from app.assistant import builtin_reply, hype_tactics

SHILL = ("$LAURA is SENDING TONIGHT 1M mc before morning!! Whales are loading, dev is doxxed, NOT A RUG. "
         "Remake your losses here, don't miss it")


def keys(text):
    return {t["key"] for t in hype_tactics(text)}


def test_shill_tactics():
    k = keys(SHILL)
    for want in ("promise", "rush", "losses", "borrowed_trust"):
        assert want in k, (want, k)


def test_drainer_and_guarantee():
    assert "drainer" in keys("Claim your airdrop now, connect your wallet at the link")
    assert "guarantee" in keys("This is a guaranteed 10x, risk-free, can't lose")


def test_plain_text_is_clean():
    assert keys("Can someone explain how liquidity pools work on Solana? I am trying to learn.") == set()
    assert keys("We have 1M holders") == set() or "promise" not in keys("We have 1M holders")


def test_pidgin_labels():
    t = hype_tactics(SHILL, "pcm")
    assert any("Dem" in x["label"] or "Nobody fit" in x["why"] for x in t)


def test_builtin_faq_and_greeting():
    assert "honeypot" in builtin_reply("what is a honeypot?", "en", None, [], None).lower()
    assert "Honeypot na" in builtin_reply("wetin be honeypot", "pcm", None, [], None)
    assert builtin_reply("hello", "en", None, [], None).startswith("Paste a token")


def test_builtin_never_says_safe_verdict():
    card = {"symbol": "TEST", "score": 72, "verdict": "Lower risk", "honeypot": False, "sim_amount": 50, "currency": "USD",
            "exit_recovered": 49.5, "exit_pct": 99.0, "flags": []}
    r = builtin_reply("check TEST", "en", card, [], None)
    assert "72/95, Lower risk" in r and "Not financial advice" in r
    assert " safe" not in r.lower().replace("unsafe", "")


if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); n += 1; print("ok", name)
    print(f"{n} passed")
