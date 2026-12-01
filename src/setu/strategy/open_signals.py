"""Open-time signals. A fill has to come after the window that created the signal.

The free archive here is the daily cash bhavcopy. It has the opening print and
the close, and nothing between them. A rule that needs the first 5 or 15
minutes, the pre-open book, or a price after 09:15 is not scored. Blocked
signals are not trials.
"""

from __future__ import annotations

GAP_UP = 0.01
ORB_MINUTES = (5, 15)
VOLUME_MULTIPLE = 2.0

BLOCKED = (
    {
        "id": "gap_up",
        "plain": (
            "Not scored. The gap is known when the opening print appears. "
            "The free tape has no later price at which to enter, and buying that same open is not an entry after the window."
        ),
    },
    {
        "id": "opening_range_5",
        "plain": "Not scored. No free 5-minute bars for 2016–2021, so the opening range and the volume in that window are not on this machine.",
    },
    {
        "id": "opening_range_15",
        "plain": "Not scored. No free 15-minute bars for 2016–2021.",
    },
    {
        "id": "opening_volume_20d",
        "plain": "Not scored. A 20-day average of the first 5 to 15 minutes' volume needs those minute bars.",
    },
    {
        "id": "preopen_auction",
        "plain": "Not scored. No free historical pre-open indicative price and quantity archive is on this machine.",
    },
    {
        "id": "morning_announcements",
        "plain": "Not scored. Corporate announcement files are not on this machine, and a same-morning filing has no 09:15 clock here.",
    },
    {
        "id": "morning_results",
        "plain": "Not scored. No results calendar with a morning timestamp is on this machine.",
    },
    {
        "id": "morning_deals",
        "plain": "Not scored. The bulk and block files have a date and no clock, so a same-morning deal is not known at 09:15. Prior-day deals were already tested.",
    },
    {
        "id": "sector_at_open",
        "plain": "Not scored. No point-in-time sector membership file is on this machine.",
    },
    {
        "id": "nifty_at_open",
        "plain": "Not scored. The index gap can be read from a daily open, and there is still no price after that print at which to enter.",
    },
    {
        "id": "relative_strength_open",
        "plain": "Not scored. Relative strength in the opening window needs minute bars for the stock and the index.",
    },
)


def opening_gap(open_price: float | None, previous_close: float | None) -> float | None:
    """Gap known at the opening print. The later close is not an input."""
    if open_price is None or previous_close is None or open_price <= 0 or previous_close <= 0:
        return None
    return open_price / previous_close - 1.0


def gap_flag(open_price: float | None, previous_close: float | None, minimum: float = GAP_UP) -> bool:
    gap = opening_gap(open_price, previous_close)
    return gap is not None and gap >= minimum


def fill_after_window(price_after_window: float | None) -> dict:
    """No order unless a price printed after the signal window. The close is not that price."""
    if price_after_window is None or price_after_window <= 0:
        return {"fill": None, "auto_trade": False, "reason": "no_price_after_the_opening_window"}
    return {"fill": float(price_after_window), "auto_trade": False, "reason": "signal_not_enabled"}


def illustrate_session(rows: list[dict], symbols: tuple[str, ...] = ("POONAWALLA", "MONEYVIEW", "BSOFT")) -> dict:
    """What the opening print showed. This is not a gate result and not an order."""
    wanted = {symbol.upper() for symbol in symbols}
    named = []
    flagged = []
    for row in rows:
        symbol = str(row.get("symbol") or "").upper()
        if row.get("exchange") != "NSE" or symbol not in wanted:
            continue
        gap = opening_gap(row.get("open"), row.get("prev_close"))
        close = row.get("close")
        open_price = row.get("open")
        move = None
        if close and open_price and open_price > 0:
            move = close / open_price - 1.0
        item = {
            "symbol": symbol,
            "exchange": "NSE",
            "previous_close": row.get("prev_close"),
            "open": open_price,
            "close": close,
            "gap": gap,
            "gap_flag": gap_flag(open_price, row.get("prev_close")),
            "open_to_close": move,
            "fill": None,
            "auto_trade": False,
        }
        named.append(item)
        if item["gap_flag"]:
            flagged.append(symbol)
    return {
        "label": "ILLUSTRATION_NOT_EVIDENCE",
        "auto_trade": False,
        "enabled": [],
        "gap_minimum": GAP_UP,
        "names": named,
        "gap_flagged": flagged,
        "would_have_ordered": [],
        "plain": (
            "A gap of at least 1% is visible at the opening print. "
            "No price after that print is in the free tape, so nothing was filled and nothing is enabled. "
            "The later close is what happened. It is not the entry."
        ),
    }
