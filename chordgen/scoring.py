"""Function labels and a tension score for a candidate. Rule-based and explainable, no listening involved.

Every chord gets a function (tonic / subdominant / dominant / color) from where its root sits in the key,
and a tension number = function + quality + notes outside the key's own scale:

    function    tonic 0, subdominant 1, dominant 2, color (anything else) 2
    quality     triads 0, 6th/7th/sus 0.5, add9 0.75, dominant 7 and 9ths 1, 11/13 1.25,
                mMaj7/aug/dim/m7b5 1.5, dim7 1.75, altered dominants (7b9, 7#9, 7b5, 7#5) 2
    outside     0.75 for every chord tone that is not in the natural minor / major scale

The progression's tension is the average chord tension weighted by bars (+0.5 when it ends on a
dominant, because that wants to resolve), scaled to 0-10.
"""
from __future__ import annotations

from dataclasses import dataclass

from .generate import Candidate
from .roman import MODE_STEPS

_MINOR_LIKE = {"tonic": {1, 3}, "subdominant": {4, 6, 2}, "dominant": {5, 7}}
_MAJOR_LIKE = {"tonic": {1, 6, 3}, "subdominant": {4, 2}, "dominant": {5, 7}}
FUNCTION_DEGREES = {  # scale degrees (1-7) of each function; a chord not on a degree of the mode is "color"
    "major": _MAJOR_LIKE, "minor": _MINOR_LIKE, "dorian": _MINOR_LIKE, "phrygian": _MINOR_LIKE,
    "harmonic_minor": _MINOR_LIKE, "phrygian_dominant": _MINOR_LIKE,
    "mixolydian": {"tonic": {1, 6, 3}, "subdominant": {4, 2, 7}, "dominant": {5}},
}
NO_LEADING_TONE = {"minor", "dorian", "phrygian", "mixolydian"}  # a chord on the major 7th still counts as dominant
_BASE = {"tonic": 0.0, "subdominant": 1.0, "dominant": 2.0, "color": 2.0}
_QUALITY = {
    "": 0, "m": 0, "5": 0,
    "6": 0.5, "m6": 0.5, "69": 0.5, "sus2": 0.5, "sus4": 0.5, "maj7": 0.5, "m7": 0.5,
    "add9": 0.75, "madd9": 0.75,
    "7": 1, "9": 1, "maj9": 1, "m9": 1, "7sus4": 1, "maj7#11": 1,
    "11": 1.25, "m11": 1.25, "13": 1.25,
    "mmaj7": 1.5, "aug": 1.5, "dim": 1.5, "m7b5": 1.5, "dim7": 1.75,
    "7b5": 2, "7#5": 2, "7b9": 2, "7#9": 2,
}
_OUTSIDE = 0.75
_UNRESOLVED = 0.5
_SCALE = 2.5
SORTS = ("none", "calm", "tense")


@dataclass(frozen=True)
class Analysis:
    functions: tuple  # per chord
    chord_tension: tuple  # per chord
    tension: float  # whole progression, 0-10


def _function(offset: int, mode: str) -> str:
    steps = MODE_STEPS[mode]
    if offset not in steps:
        return "dominant" if offset == 11 and mode in NO_LEADING_TONE else "color"
    degree = steps.index(offset) + 1
    for name, degrees in FUNCTION_DEGREES[mode].items():
        if degree in degrees:
            return name
    return "color"


def analyze(cand: Candidate) -> Analysis:
    mode = cand.scale_mode
    scale = set(MODE_STEPS[mode])
    functions, tensions = [], []
    for chord in cand.chords:
        offset = (chord.root - cand.key.tonic) % 12
        fn = _function(offset, mode)
        outside = sum(1 for i in chord.intervals if (offset + i) % 12 not in scale)
        functions.append(fn)
        tensions.append(round(_BASE[fn] + _QUALITY.get(chord.quality, 1.0) + _OUTSIDE * outside, 2))
    raw = sum(t * c.bars for t, c in zip(tensions, cand.chords)) / sum(c.bars for c in cand.chords)
    if functions[-1] == "dominant":
        raw += _UNRESOLVED
    return Analysis(tuple(functions), tuple(tensions), round(min(10.0, raw * _SCALE), 1))


def sort_by_tension(cands, mode: str = "calm") -> list:
    """'calm' = lowest tension first, 'tense' = highest first, 'none' = unchanged. Ties keep their order."""
    if mode not in SORTS:
        raise ValueError(f"sort must be one of: {', '.join(SORTS)}")
    if mode == "none":
        return list(cands)
    return sorted(cands, key=lambda c: analyze(c).tension, reverse=(mode == "tense"))
