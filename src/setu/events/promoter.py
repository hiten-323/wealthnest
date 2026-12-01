"""Promoter and insider buy disclosures. This is not the filing classifier.

The first-match classifier is left unchanged so the original seven candidates see
the same event types as the previous run.
"""

from __future__ import annotations

import re

_NOT_A_TRADE = re.compile(
    r"trading window|code of conduct|regulation\s*31\s*\(\s*4\s*\)|regulation\s*30\s*\(\s*[12]\s*\)",
    re.I,
)
_ACTOR = re.compile(r"promoter|insider|designated person|\bacquirer\b", re.I)
_BUY = re.compile(r"\b(?:acquired|acquisition|purchase|purchased|bought)\b", re.I)
_SELL = re.compile(r"\b(?:sale|sold|sell|disposal|disposed|pledge|pledged|encumbrance|encumbered)\b", re.I)


def is_promoter_or_insider_buy(title: str, body: str) -> bool:
    """True only when the blurb itself says a promoter, insider, or acquirer bought.

    Annual shareholding disclosures and trading-window notices are not buys.
    A blurb that also says sale, pledge, or disposal is ambiguous and does not count.
    """
    text = f"{title or ''}\n{body or ''}"
    if _NOT_A_TRADE.search(text):
        return False
    if not _ACTOR.search(text) or not _BUY.search(text):
        return False
    if _SELL.search(text):
        return False
    return True
