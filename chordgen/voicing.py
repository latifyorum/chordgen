"""Voicing: turn chords into MIDI pitches.

root    root-position block chord, root between C3 and B3.
smooth  voice leading: every chord is tried in all its inversions and octaves inside C3..C5 and the
        whole progression is picked to move as little as possible from chord to chord, including from
        the last chord back to the first, so a loop does not jump. The bass is a separate track
        (C2..B2), so inversions never change the bass note.
"""
from __future__ import annotations

STYLES = ("root", "smooth")
LOW, HIGH, CENTER = 48, 72, 60
_PULL = 0.3  # cost per semitone that a voicing's average pitch sits away from CENTER


def root_position(spec) -> tuple:
    root = LOW + (spec.root - LOW) % 12
    return tuple(root + i for i in spec.intervals)


def _candidates(spec) -> list:
    out = set()
    for r in range(len(spec.intervals)):  # inversion r: the lowest r notes move up an octave
        shape = sorted(i + 12 if k < r else i for k, i in enumerate(spec.intervals))
        for root in range(spec.root, 120, 12):
            if root + shape[0] >= LOW and root + shape[-1] <= HIGH:
                out.add(tuple(root + i for i in shape))
    return sorted(out) or [root_position(spec)]


def _move(a, b) -> float:
    """How far a voicing travels from a to b: nearest-note distance both ways, plus the top note's leap."""
    near = sum(min(abs(y - x) for x in a) for y in b) + sum(min(abs(x - y) for y in b) for x in a)
    return near / 2 + 0.5 * abs(b[-1] - a[-1])


def _pull(v) -> float:
    return _PULL * abs(sum(v) / len(v) - CENTER)


def _smooth(chords) -> list:
    layers = [_candidates(c) for c in chords]
    best = None
    for start in layers[0]:  # try every first voicing, keep the cheapest loop
        table = [{start: (_pull(start), None)}]
        for options in layers[1:]:
            prev = table[-1]
            table.append({
                v: min(((cost + _move(p, v) + _pull(v), p) for p, (cost, _) in prev.items()), key=lambda t: t[0])
                for v in options
            })
        end, (cost, _) = min(table[-1].items(), key=lambda kv: kv[1][0] + _move(kv[0], start))
        total = cost + _move(end, start)
        if best is None or total < best[0]:
            path = [end]
            for layer in reversed(table[1:]):
                path.append(layer[path[-1]][1])
            best = (total, path[::-1])
    return best[1]


def voice(chords, style: str = "smooth") -> list:
    """One tuple of MIDI pitches (ascending) per chord."""
    if style not in STYLES:
        raise ValueError(f"voicing must be one of: {', '.join(STYLES)}")
    chords = list(chords)
    if not chords:
        return []
    return [root_position(c) for c in chords] if style == "root" else _smooth(chords)
