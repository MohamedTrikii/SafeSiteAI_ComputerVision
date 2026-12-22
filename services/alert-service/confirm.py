"""k-of-n confirmation and cooldown, per camera (in memory, no I/O).

* A violation becomes an alert only when it is seen on at least ``k`` of the last ``n`` analyses of its camera
  (default 3 of 5): one missed or wrong frame of the model raises nothing.
* Cooldown: once an alert is raised for a camera / rule / kind / person, the same violation raises no new alert for
  ``cooldown_s`` seconds; while it lasts, the open alert's ``last_seen`` is updated instead. After the cooldown, a
  violation still confirmed raises a new alert (reminder).

The state lives in memory: after a restart, confirmation starts again from the next analyses.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime

from rules import Violation


@dataclass
class Raise:
    """Create an alert for this violation."""
    camera_id: str
    violation: Violation
    first_seen: datetime        # first frame of the current window that showed it
    confirmed_at: datetime      # the frame that reached k of n


@dataclass
class Update:
    """The violation is still seen: extend the open alert."""
    alert_id: str
    last_seen: datetime


class Confirmer:
    def __init__(self, k: int = 3, n: int = 5, cooldown_s: float = 600.0):
        if not 1 <= k <= n:
            raise ValueError(f"need 1 <= k <= n, got k={k} n={n}")
        self.k, self.n, self.cooldown_s = k, n, cooldown_s
        self._windows: dict[str, dict[tuple, deque]] = {}       # camera -> key -> last n (time, seen)
        self._last: dict[tuple, tuple[str, datetime]] = {}      # (camera, key) -> (alert id, raised at)

    def observe(self, camera_id: str, at: datetime, found: list[Violation]) -> list[Raise | Update]:
        windows = self._windows.setdefault(camera_id, {})
        now = {v.key: v for v in found}
        for key in set(windows) | set(now):
            windows.setdefault(key, deque(maxlen=self.n)).append((at, key in now))
        events: list[Raise | Update] = []
        for key in list(windows):
            win = windows[key]
            if not any(seen for _, seen in win):
                del windows[key]                                # nothing left to follow
                continue
            if key not in now or sum(seen for _, seen in win) < self.k:
                continue
            last = self._last.get((camera_id, key))
            if last is not None and (at - last[1]).total_seconds() < self.cooldown_s:
                events.append(Update(alert_id=last[0], last_seen=at))
            else:
                first = next(t for t, seen in win if seen)
                events.append(Raise(camera_id=camera_id, violation=now[key], first_seen=first, confirmed_at=at))
        return events

    def raised(self, camera_id: str, key: tuple, alert_id: str, at: datetime) -> None:
        """Record the alert created for a Raise: starts its cooldown."""
        self._last[(camera_id, key)] = (alert_id, at)

    def forget_camera(self, camera_id: str) -> None:
        self._windows.pop(camera_id, None)
        for ck in [ck for ck in self._last if ck[0] == camera_id]:
            del self._last[ck]
