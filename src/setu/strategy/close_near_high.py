"""Prior close near that day's high. Fixed before the 17 Nov 2026 post-mortem test.

The ratio uses that bar's own high. A later bar is not an input. The fill is the next open.
"""

from __future__ import annotations

import numpy as np

CLOSE_NEAR_HIGH = 0.95


def close_near_high(close: np.ndarray, high: np.ndarray, threshold: float = CLOSE_NEAR_HIGH) -> np.ndarray:
    """True when the close is at least 95% of the same bar's high."""
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = close / high
    return np.isfinite(ratio) & (high > 0) & (close > 0) & (ratio >= threshold)
