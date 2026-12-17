"""Closed exposures of one deployment, for reads of the past (stage 3 "Reading the past").

Days have no upper bound (ruling R8), so rows do not hold days: they hold positions
in `Days`, the ascending list of distinct days on which an exposure could open or
close (every scan and advisory day). There are at most as many such days as
accepted requests, so a position fits in int32 while the day itself is any Python
int. Comparing positions is exact: for days a <= b of the list, a <= b exactly when
pos(a) <= pos(b).

Rows (closed position, opened position, advisory index, package index) are kept as
int32 in the order they closed, which is by day (accepted requests never go back in
time). An exposure closed on day c was open at the end of day x when
opened <= x < c. 16 bytes a row: a quarter of hot rescans closes millions of them.
"""
from array import array
from bisect import bisect_left, bisect_right

import numpy as np

_FIX_DAYS = ((90, 7), (70, 30), (40, 90))   # severity at least -> days to fix (§9); else 180


class Days:
    """Distinct days that opened or closed exposures, ascending, with their positions."""
    __slots__ = ("days",)

    def __init__(self):
        self.days = []

    def note(self, day):
        """Record a request day (days never go down) and return its position."""
        days = self.days
        if not days or days[-1] != day:
            days.append(day)
        return len(days) - 1

    def pos(self, day):
        """Position of a recorded day (every opened day was noted when it opened)."""
        i = bisect_left(self.days, day)
        if i == len(self.days) or self.days[i] != day:
            raise RuntimeError(f"day {day} was never noted: memory no longer matches the log")
        return i

    def last_at_most(self, x):
        """Position of the last recorded day <= x (-1 when none)."""
        return bisect_right(self.days, x) - 1

    def first_at_least(self, x):
        """Position of the first recorded day >= x (len when none)."""
        return bisect_left(self.days, x)


class Closed:
    __slots__ = ("rows", "days", "starts")

    def __init__(self):
        self.rows = array("i")
        self.days = []     # distinct closed positions, ascending
        self.starts = []   # row index of each one's first row

    def add_many(self, closed, pairs, pkg):
        """Rows for [(opened position, adv)] of one package closed at position `closed`."""
        if not pairs:
            return
        if not self.days or self.days[-1] != closed:
            self.days.append(closed)
            self.starts.append(len(self.rows) // 4)
        flat = []
        for opened, adv in pairs:
            flat += (closed, opened, adv, pkg)
        self.rows.extend(flat)

    def open_at(self, xi):
        """int32 array of rows (closed, opened, adv, pkg), in positions, open at the end
        of the day at position xi (or of any later day before the next position)."""
        i = bisect_right(self.days, xi)
        if i == len(self.days):
            return None
        view = np.frombuffer(self.rows, dtype=np.int32, offset=self.starts[i] * 16)
        view = view.reshape(-1, 4)
        got = view[view[:, 1] <= xi]      # a copy: the buffer of `rows` is released below
        del view
        return got


def fix_days_of(severity):
    """Days to fix (§9) for each severity in a numpy array."""
    out = np.full(severity.shape, 180, dtype=np.int64)
    for floor, days in reversed(_FIX_DAYS):
        out[severity >= floor] = days
    return out


FIX_CHOICES = (7, 30, 90, 180)
