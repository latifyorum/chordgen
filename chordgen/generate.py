"""Progression engine: pick a weighted template, mutate it, resolve it to real chords.

Everything is generated in roman numerals and only turned into chords for the key at the end, so
the same seed gives the same progression in every key (just transposed).
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace

from musiccore.chords import ChordSpec, format_chord
from musiccore.pitch import Key, pc_name

from .presets import Preset
from .roman import MODE_STEPS, RomanChord, key_for, parse_roman, resolve, semitone_offset

_MAX_TRIES_PER_CANDIDATE = 40
_FLAT_SECOND = ("phrygian", "phrygian_dominant")


@dataclass(frozen=True)
class Candidate:
    preset: str
    key: Key
    roman: tuple  # roman tokens after mutation, e.g. ("i7", "VI", "III", "VII:2")
    chords: tuple  # ChordSpec per roman token
    flats: tuple  # spelling per chord: True prints Bb, False prints A#
    mode: str = ""  # the preset's mode ("dorian", ...); empty means the key's own major/minor

    @property
    def scale_mode(self) -> str:
        return self.mode or self.key.mode

    @property
    def key_name(self) -> str:
        return f"{pc_name(self.key.tonic, self.key.flats)} {self.scale_mode.replace('_', ' ')}"

    @property
    def bars(self) -> float:
        return sum(c.bars for c in self.chords)

    @property
    def text(self) -> str:
        """Standard chord text, readable by musiccore, riffgen and bassgen: ``Am | F | C | G/B:2``."""
        return " | ".join(format_chord(c, flats=f) for c, f in zip(self.chords, self.flats))


def _seventh_suffix(rc: RomanChord, mode: str) -> str:
    if not rc.upper:
        return "7"  # minor-type -> m7
    # a major chord gets the seventh its mode has: a flat 7th -> 7 (A7 in A mixolydian), a major 7th -> maj7
    off, scale = semitone_offset(rc, mode), set(MODE_STEPS[mode])
    flat7, major7 = (off + 10) % 12 in scale, (off + 11) % 12 in scale
    if flat7 != major7:
        return "7" if flat7 else "maj7"
    return "7" if off in (7, 10) else "maj7"  # outside the scale: the 5th and flat 7th are dominant-type


def _mutate(chords: list, preset: Preset, rng: random.Random, fixed=frozenset()) -> list:
    out = list(chords)
    for i, rc in enumerate(out):
        if rc.suffix or i in fixed:  # only plain, unlocked triads are extended
            continue
        if rng.random() < preset.seventh:
            out[i] = replace(rc, suffix=_seventh_suffix(rc, preset.mode))
        elif rng.random() < preset.add9:
            out[i] = replace(rc, suffix="add9")
    free = [i for i in range(1, len(out)) if i not in fixed]  # the first chord and locked chords stay
    if preset.borrow and free and rng.random() < preset.borrow:
        i = rng.choice(free)
        options = []
        for token in preset.borrow_pool:
            option = replace(parse_roman(token), bars=out[i].bars)  # the slot keeps its length
            if str(option) != str(out[i]):
                options.append(option)
        if options:
            out[i] = rng.choice(options)
    return out


def _length(rc: RomanChord) -> float:
    return float(rc.bars) if rc.bars else 1.0


def _starts(romans: list) -> list:
    pos, out = 0.0, []
    for rc in romans:
        out.append(pos)
        pos += _length(rc)
    return out


def _place_locks(romans: list, locks: dict, *, allow_join: bool = False):
    """Apply locks at template boundaries and mark the resulting locked slots."""
    if not locks:
        return list(romans), set()

    starts = _starts(romans)
    boundaries = {start: i for i, start in enumerate(starts)}
    boundaries[starts[-1] + _length(romans[-1])] = len(romans)

    result, fixed = [], set()
    cursor = 0
    for start, lock in sorted(locks.items()):
        first = boundaries.get(start)
        end = boundaries.get(start + _length(lock))
        if first is None or end is None or first < cursor or end <= first:
            return None
        if not allow_join and end != first + 1:
            return None
        result.extend(romans[cursor:first])
        fixed.add(len(result))
        result.append(lock)
        cursor = end
    result.extend(romans[cursor:])
    return result, fixed


def _templates_for_locks(templates, locks):
    # Preserve exact slot matches when available. A chord displayed as one slot
    # after merging repeats can also cover several adjacent template slots.
    for allow_join in (False, True):
        matches = []
        for template, romans in templates:
            placed = _place_locks(romans, locks, allow_join=allow_join)
            if placed is not None:
                matches.append((template, placed))
        if matches:
            return matches
    return []


def _check_locks(locked, key: Key, mode: str) -> dict:
    locks = {}
    for start, token in (locked or {}).items():
        start = float(start)
        if not (math.isfinite(start) and start >= 0):
            raise ValueError(f"A locked bar must be 0 or more, got {start}")
        rc = parse_roman(str(token))
        resolve(rc, key.tonic, mode)  # must be a real chord
        locks[start] = rc
    return locks


def _merge_repeats(romans: list, fixed: set) -> list:
    """Two identical chords in a row (an A section ending where the B section starts) become one longer chord:
    MIDI cannot tell them apart. Locked chords are left alone."""
    out, locked = [], []
    for i, rc in enumerate(romans):
        if out and i not in fixed and not locked[-1] and replace(out[-1], bars="") == replace(rc, bars=""):
            out[-1] = replace(out[-1], bars=f"{_length(out[-1]) + _length(rc):g}")
        else:
            out.append(rc)
            locked.append(i in fixed)
    return out


def generate(preset: Preset, tonic: int, n: int = 8, seed=None, locked=None) -> list:
    """Up to ``n`` different progressions in the key ``tonic`` (pitch class) + the preset's mode.

    The same seed gives the same result. Fewer than ``n`` come back when the preset cannot make that
    many different progressions.

    ``locked`` maps a start bar (0 = the first bar) to a roman chord that every candidate must keep there,
    e.g. ``{0: "i", 2: "III"}``. Exact slot matches take precedence. If none exist, a lock may span adjacent
    template slots as long as both edges land on template boundaries.
    """
    if n < 1:
        raise ValueError("n must be at least 1")
    key = key_for(tonic, preset.mode)
    rng = random.Random(seed)
    locks = _check_locks(locked, key, preset.mode)
    templates = [(t, [parse_roman(c) for c in t.chords]) for t in preset.templates]
    usable = _templates_for_locks(templates, locks)
    if not usable:
        raise ValueError("No template in this preset fits the locked chords. Locks must start and end "
                         "at template boundaries without overlapping. Unlock a chord or pick another preset.")
    weights = [t.weight for t, _ in usable]
    out, seen = [], set()
    for _ in range(n * _MAX_TRIES_PER_CANDIDATE):
        if len(out) >= n:
            break
        _, (romans, fixed) = rng.choices(usable, weights=weights)[0]
        romans = _merge_repeats(_mutate(romans, preset, rng, fixed), fixed)
        chords = tuple(resolve(rc, key.tonic, preset.mode) for rc in romans)
        flat2 = preset.mode in _FLAT_SECOND  # the flat 2nd of the Phrygian modes is Bb in A, not A#
        flats = tuple(rc.accidental == "b" or (rc.accidental == "" and (key.flats or (flat2 and rc.degree == 2)))
                      for rc in romans)
        cand = Candidate(preset.name, key, tuple(str(rc) for rc in romans), chords, flats, preset.mode)
        if cand.text in seen:
            continue
        seen.add(cand.text)
        out.append(cand)
    return out
