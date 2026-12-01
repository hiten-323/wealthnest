"""EMA 7/21 cross. The cross is known at the close. The fill is the next open.

A later close does not change an earlier average when the average is the
recursive kind (adjust is false). The 5-minute cross is not in this module.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

FAST = 7
SLOW = 21


def ema_cross_signals(close: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Cross up and cross down at this close. Today's close is inside today's average only."""
    single = close.ndim == 1
    values = close[:, None] if single else close
    frame = pd.DataFrame(values)
    fast = frame.ewm(span=FAST, adjust=False).mean()
    slow = frame.ewm(span=SLOW, adjust=False).mean()
    up = (fast > slow) & (fast.shift(1) <= slow.shift(1))
    down = (fast < slow) & (fast.shift(1) >= slow.shift(1))
    up_values = up.fillna(False).to_numpy()
    down_values = down.fillna(False).to_numpy()
    if single:
        return up_values[:, 0], down_values[:, 0]
    return up_values, down_values
