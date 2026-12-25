"""Chord rhythm: how a voiced chord is played inside its bars.

A pattern is one bar on a sixteenth-note grid (16 steps; a step is a quarter of a beat). It repeats for every bar
of the chord and is cut off at the end of the chord, so a half-bar chord plays the first half of the bar.

    sustain     one long chord for the whole chord length (the default, and what riffgen/bassgen read as MIDI)
    quarters    chord on every beat, short
    eighths     chord on every eighth note
    offbeat     chord on the "and" of each beat
    tresillo    3+3+2 trap-style stabs: steps 0, 3, 6, 8, 11, 14
    arp_up      one note at a time, up through the chord, every eighth
    arp_updown  the same, up and back down
    arp_16th    one note at a time, up, every sixteenth
"""
from __future__ import annotations

from math import ceil

STEPS_PER_BAR = 16
STEPS_PER_BEAT = 4


def _hits(starts, length, accent_every=None, strong=94, soft=78) -> list:
    return [(s, length, strong if (s == 0 or (accent_every and s % accent_every == 0)) else soft) for s in starts]


PATTERNS = {  # name: (how notes are picked, [(start_step, length_in_steps, velocity)])
    "sustain": ("chord", [(0, STEPS_PER_BAR, 90)]),
    "quarters": ("chord", _hits((0, 4, 8, 12), 3)),
    "eighths": ("chord", _hits(range(0, 16, 2), 2)),
    "offbeat": ("chord", [(s, 2, 88) for s in (2, 6, 10, 14)]),
    "tresillo": ("chord", [(0, 2, 98), (3, 2, 80), (6, 2, 86), (8, 2, 92), (11, 2, 78), (14, 2, 84)]),
    "arp_up": ("up", _hits(range(0, 16, 2), 2, accent_every=8)),
    "arp_updown": ("updown", _hits(range(0, 16, 2), 2, accent_every=8)),
    "arp_16th": ("up", _hits(range(16), 1, accent_every=4, strong=92, soft=70)),
}


def _order(n: int, kind: str) -> list:
    if kind == "updown" and n > 2:
        return list(range(n)) + list(range(n - 2, 0, -1))
    return list(range(n))


def hits(pitches, bars: float, rhythm: str = "sustain") -> list:
    """[(start_step, length_in_steps, pitches, velocity)] for one chord that lasts ``bars`` bars."""
    if rhythm not in PATTERNS:
        raise ValueError(f"rhythm must be one of: {', '.join(PATTERNS)}")
    kind, events = PATTERNS[rhythm]
    total = round(bars * STEPS_PER_BAR)
    pitches = tuple(pitches)
    if rhythm == "sustain":
        return [(0, total, pitches, events[0][2])]
    order, k, out = _order(len(pitches), kind), 0, []
    for bar in range(ceil(bars)):
        for start, length, velocity in events:
            s = bar * STEPS_PER_BAR + start
            if s >= total:
                continue
            if kind == "chord":
                notes = pitches
            else:
                notes = (pitches[order[k % len(order)]],)
                k += 1
            out.append((s, min(s + length, total) - s, notes, velocity))
    return out
