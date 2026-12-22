"""k-of-n confirmation and cooldown (acceptance criterion of #26)."""

from datetime import datetime, timedelta, timezone

import pytest

from confirm import Confirmer, Raise, Update
from rules import Violation

T0 = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)
V = Violation(rule_id="r1", kind="missing_ppe", subject="track:7", detail="helmet missing", missing=("helmet",))
OTHER = Violation(rule_id="r1", kind="missing_ppe", subject="track:8", detail="helmet missing", missing=("helmet",))


def run(c, frames, start=T0, step=1.0):
    """frames: list of violation lists, one per analysis; returns the events per frame."""
    return [c.observe("cam", start + timedelta(seconds=i * step), f) for i, f in enumerate(frames)]


def test_needs_k_of_n():
    c = Confirmer(k=3, n=5)
    ev = run(c, [[V], [], [V], [], [V]])
    assert [len(e) for e in ev] == [0, 0, 0, 0, 1]
    r = ev[-1][0]
    assert isinstance(r, Raise) and r.first_seen == T0 and r.confirmed_at == T0 + timedelta(seconds=4)


def test_two_of_five_is_not_enough():
    c = Confirmer(k=3, n=5)
    assert all(not e for e in run(c, [[V], [], [], [V], [], [], [V], [], []]))   # never 3 within 5 frames


def test_isolated_false_detection_raises_nothing():
    c = Confirmer(k=3, n=5)
    assert all(not e for e in run(c, [[V], [], [], [], [], [V], [], [], [], []]))


def test_cooldown_updates_instead_of_raising():
    c = Confirmer(k=3, n=5, cooldown_s=60)
    ev = run(c, [[V], [V], [V]])
    raise_ = ev[2][0]
    c.raised("cam", V.key, "al-1", raise_.confirmed_at)
    more = run(c, [[V], [V]], start=T0 + timedelta(seconds=3))
    assert all(isinstance(e[0], Update) and e[0].alert_id == "al-1" for e in more)


def test_new_alert_after_cooldown():
    c = Confirmer(k=3, n=5, cooldown_s=60)
    run(c, [[V], [V], [V]])
    c.raised("cam", V.key, "al-1", T0 + timedelta(seconds=2))
    later = run(c, [[V]], start=T0 + timedelta(seconds=70))
    assert isinstance(later[0][0], Raise)


def test_cooldown_survives_a_short_gap():
    c = Confirmer(k=3, n=5, cooldown_s=600)
    run(c, [[V], [V], [V]])
    c.raised("cam", V.key, "al-1", T0 + timedelta(seconds=2))
    ev = run(c, [[], [], [], [], [], [V], [V], [V]], start=T0 + timedelta(seconds=3))
    assert [type(e[0]).__name__ for e in ev if e] == ["Update"]     # back after the gap: same alert, no new one


def test_persons_and_cameras_are_independent():
    c = Confirmer(k=2, n=3)
    ev = run(c, [[V, OTHER], [V]])
    assert [r.violation.subject for r in ev[1]] == ["track:7"]
    assert c.observe("cam-2", T0, [V]) == []                        # other camera: its own window


def test_k_n_checked():
    with pytest.raises(ValueError):
        Confirmer(k=6, n=5)
