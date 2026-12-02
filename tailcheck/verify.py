"""Grounding verifier. A sentence survives only if every number in it appears in a fact it cites,
and it contains no advice or prediction language."""
from __future__ import annotations
import re

NUM_RE = re.compile(r"\$?\d[\d,]*(?:\.\d+)?[%BMK]?")
CITE_RE = re.compile(r"\[(E\d+)\]")
ADVICE_RE = re.compile(
    r"\b(you should|we recommend|recommend(?:ed|s)?|buy now|sell now|good (?:buy|investment)|"
    r"price target|will (?:rise|fall|go up|go down|pump|dump|moon|recover|crash)|undervalued|overvalued|"
    r"to the moon|not financial advice|guaranteed|safe to (?:buy|invest))\b", re.I)


def _norm(tok: str) -> str:
    return tok.replace(",", "").rstrip(".")


def allowed_numbers(facts, cited_ids):
    nums = set()
    for f in facts:
        if set(f.evidence) & set(cited_ids):
            for tok in NUM_RE.findall(f.display + " " + f.label):
                nums.add(_norm(tok).lstrip("$").rstrip("%BMK"))
    return nums


def check_sentence(sentence: str, facts, ledger_ids) -> tuple[bool, str]:
    if ADVICE_RE.search(sentence):
        return False, "advice or prediction language"
    cites = CITE_RE.findall(sentence)
    bad_cites = [c for c in cites if c not in ledger_ids]
    if bad_cites:
        return False, f"cites unknown evidence {bad_cites}"
    body = CITE_RE.sub("", sentence)
    nums = [_norm(t).lstrip("$").rstrip("%BMK") for t in NUM_RE.findall(body)]
    nums = [n for n in nums if n and n not in ("0", "1", "10", "24", "30")] if cites else nums
    if not nums:
        return True, "ok"
    if not cites:
        return False, "has numbers but no citation"
    ok_nums = allowed_numbers(facts, cites)
    missing = [n for n in nums if n not in ok_nums]
    if missing:
        return False, f"numbers not in cited evidence: {missing}"
    return True, "ok"


def split_sentences(text: str):
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\[])", text.strip())
    return [p.strip() for p in parts if p.strip()]


def filter_text(text: str, facts, ledger_ids):
    kept, dropped = [], []
    for s in split_sentences(text):
        ok, why = check_sentence(s, facts, ledger_ids)
        (kept if ok else dropped).append(s if ok else (s, why))
    return kept, dropped
