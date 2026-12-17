"""Closed exposures of one deployment, for reads of the past (stage 3 "Reading the past").

Rows (closed day, opened day, advisory index, package index) are kept as int32 in
the order they closed, which is by day (accepted requests never go back in time).
An exposure closed on day c was open at the end of day x when opened <= x < c.
16 bytes a row: a quarter of hot rescans closes millions of exposures.
"""
from array import array
from bisect import bisect_right

import numpy as np

_FIX_DAYS = ((90, 7), (70, 30), (40, 90))   # severity at least -> days to fix (§9); else 180


class Closed:
    __slots__ = ("rows", "days", "starts")

    def __init__(self):
        self.rows = array("i")
        self.days = []     # distinct closed days, ascending
        self.starts = []   # row index of each day's first row

    def add(self, day, opened, adv, pkg):
        if not self.days or self.days[-1] != day:
            self.days.append(day)
            self.starts.append(len(self.rows) // 4)
        self.rows.extend((day, opened, adv, pkg))

    def add_many(self, day, pairs, pkg):
        """Rows for [(opened, adv)] of one package closed on `day`."""
        if not pairs:
            return
        if not self.days or self.days[-1] != day:
            self.days.append(day)
            self.starts.append(len(self.rows) // 4)
        flat = []
        for opened, adv in pairs:
            flat += (day, opened, adv, pkg)
        self.rows.extend(flat)

    def open_at(self, x):
        """int32 array of rows (closed, opened, adv, pkg) open at the end of day x."""
        i = bisect_right(self.days, x)
        if i == len(self.days):
            return None
        view = np.frombuffer(self.rows, dtype=np.int32, offset=self.starts[i] * 16)
        view = view.reshape(-1, 4)
        got = view[view[:, 1] <= x]      # a copy: the buffer of `rows` is released below
        del view
        return got


def fix_by_days(severity):
    """numpy version of state.fix_by_for minus the opened day."""
    out = np.full(severity.shape, 180, dtype=np.int64)
    for floor, days in reversed(_FIX_DAYS):
        out[severity >= floor] = days
    return out
