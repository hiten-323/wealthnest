"""TradingAgents is not a Setu signal.

The project is Apache-2.0. A run needs a paid model key, a paid ChatGPT plan,
or a local model server that is not on this machine. Its news and social
reads are not a point-in-time NSE feed. Nothing here calls it or stores a key.
"""

from __future__ import annotations

ASSESSMENT = {
    "name": "TauricResearch/TradingAgents",
    "url": "https://github.com/TauricResearch/TradingAgents",
    "licence": "Apache-2.0",
    "orders_sent": False,
    "paid_key_added": False,
    "gated": False,
    "enabled": False,
    "nse": (
        "The README says India is reached through Yahoo Finance tickers such as RELIANCE.NS and the BSE suffix .BO. "
        "That is not the NSE bhavcopy, and it is not a point-in-time corporate-announcement tape."
    ),
    "keys": (
        "Cloud runs need a provider key such as OPENAI_API_KEY, or a ChatGPT Plus or Pro sign-in. "
        "A local Ollama or OpenAI-compatible server needs no key, and none is running here. No key was added."
    ),
    "point_in_time": (
        "The README says a past run can hold the price window fixed, and that news, StockTwits, and Reddit still reflect the moment of the run. "
        "Yahoo statements for companies outside SEC EDGAR are withheld for a past date because Yahoo dates them by the period, not by publication. "
        "That news and sentiment output is not point-in-time-safe for the event engine."
    ),
    "plain": (
        "TradingAgents was not run and was not added to the event engine. "
        "It cannot run here without a paid key or a local model, and its news path is not safe to treat as known on the analysis date."
    ),
}


def write_note() -> None:
    from setu.paths import artifact_dir

    root = artifact_dir()
    lines = [
        "# TradingAgents",
        "",
        ASSESSMENT["plain"],
        "",
        f"Licence: {ASSESSMENT['licence']}.",
        "",
        ASSESSMENT["nse"],
        "",
        ASSESSMENT["keys"],
        "",
        ASSESSMENT["point_in_time"],
        "",
        "No order was sent. No key was added. It was not gate-tested.",
        "",
    ]
    (root / "strategy_gate_tradingagents.md").write_text("\n".join(lines), encoding="utf-8")
