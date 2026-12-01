from __future__ import annotations


class LiveTradingDisabled(RuntimeError):
    pass


class LiveBrokerNotWired(RuntimeError):
    pass


def assert_paper_runtime(trading_mode: str, live_trading_enabled: bool) -> None:
    """Paper execution refuses to run if the process is configured as live."""
    if trading_mode != "paper" or live_trading_enabled:
        raise LiveTradingDisabled(
            "Paper execution is available only when trading_mode is paper and live trading is off."
        )


def assert_live_order_path(trading_mode: str, live_trading_enabled: bool, checklist_complete: bool, operator_authorisation: str) -> None:
    """Every live gate must be open, and this build still has no live order path."""
    gates = {
        "trading_mode_live": trading_mode == "live",
        "live_flag": live_trading_enabled is True,
        "compliance_checklist": checklist_complete is True,
        "operator_authorisation": bool(operator_authorisation) and operator_authorisation != "replace-me",
    }
    closed = [name for name, open_ in gates.items() if not open_]
    if closed:
        raise LiveTradingDisabled("Live orders blocked. Closed gates: " + ", ".join(closed))
    raise LiveBrokerNotWired(
        "All configured gates are open, but this build has no live broker path. Orders were not sent."
    )
