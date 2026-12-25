"""Roman-numeral chord symbols (i, VI, bII, V7, iv7, VII:2) -> musiccore ChordSpec.

Grammar:  [b|#] NUMERAL [SUFFIX] [:BARS]
Modes:    major, minor, dorian, phrygian, harmonic_minor, phrygian_dominant, mixolydian (degrees count in the mode's scale)

* NUMERAL  I-VII. Upper case = major-type chord, lower case = minor-type chord.
* Degrees are counted in the key's own scale: natural minor in a minor key, the major scale in a
  major key. So in A minor ``i VI III VII`` is Am F C G. A ``b`` or ``#`` moves the root from that
  degree (``bII`` in A minor is Bb, the Neapolitan / Phrygian chord).
* SUFFIX   any musiccore chord-quality suffix: 7, maj7, add9, sus4, 5 (power chord), dim, ...
  A lower-case numeral adds the minor ``m`` for you (``i7`` -> m7, ``iadd9`` -> madd9), except for
  suffixes that already fix the third (dim, ø, aug, +, sus, 5).
* :BARS    duration in bars, same rule as musiccore (a positive multiple of 0.25).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from musiccore.chords import ChordParseError, ChordSpec, parse_chord
from musiccore.pitch import Key, pc_name

MAJOR_STEPS = (0, 2, 4, 5, 7, 9, 11)
MINOR_STEPS = (0, 2, 3, 5, 7, 8, 10)  # natural minor
MODE_STEPS = {  # semitones above the tonic for scale degrees 1-7
    "major": MAJOR_STEPS,
    "minor": MINOR_STEPS,
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "phrygian": (0, 1, 3, 5, 7, 8, 10),
    "harmonic_minor": (0, 2, 3, 5, 7, 8, 11),
    "phrygian_dominant": (0, 1, 4, 5, 7, 8, 10),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
}
_MAJOR_SPELLED = ("major", "mixolydian")  # every other mode is spelled like a minor key

_NUMERALS = ("I", "II", "III", "IV", "V", "VI", "VII")
_FIXED_THIRD = ("dim", "°", "ø", "aug", "+", "sus", "7sus", "5")
_ACCIDENTALS = {"": "", "b": "b", "♭": "b", "#": "#", "♯": "#"}

_ROMAN_RE = re.compile(
    r"^(?P<acc>[b#♭♯]?)"
    r"(?P<num>VII|VI|IV|V|III|II|I|vii|vi|iv|v|iii|ii|i)"
    r"(?P<suffix>[^:/]*)"
    r"(?::(?P<bars>.*))?$"
)


class RomanParseError(ValueError):
    """A roman-numeral chord that cannot be read or resolved."""


@dataclass(frozen=True)
class RomanChord:
    accidental: str  # "", "b" or "#"
    degree: int  # 1-7
    upper: bool  # True: major-type numeral
    suffix: str = ""
    bars: str = ""  # "" = default, otherwise the text after ":"

    def __str__(self) -> str:
        numeral = _NUMERALS[self.degree - 1]
        if not self.upper:
            numeral = numeral.lower()
        text = f"{self.accidental}{numeral}{self.suffix}"
        return f"{text}:{self.bars}" if self.bars else text


def parse_roman(token: str) -> RomanChord:
    token = token.strip()
    m = _ROMAN_RE.match(token)
    if not m:
        raise RomanParseError(
            f"Could not parse roman-numeral chord: {token!r} (examples: i, VI, bII, V7, iv7, VII:2)"
        )
    bars = m.group("bars")
    if bars is not None:
        try:
            parse_chord("C:" + bars)  # reuse musiccore's duration rule
        except ChordParseError:
            raise RomanParseError(
                f"Invalid duration in {token!r}: use :N where N is a positive multiple of 0.25"
            ) from None
    num = m.group("num")
    return RomanChord(
        accidental=_ACCIDENTALS[m.group("acc")],
        degree=_NUMERALS.index(num.upper()) + 1,
        upper=num.isupper(),
        suffix=m.group("suffix"),
        bars=bars or "",
    )


def _steps(mode: str) -> tuple:
    try:
        return MODE_STEPS[mode]
    except KeyError:
        raise ValueError(f"mode must be one of: {', '.join(MODE_STEPS)} (got {mode!r})") from None


def key_for(tonic: int, mode: str) -> Key:
    """The musiccore Key used for spelling and the key signature (major or minor)."""
    _steps(mode)
    return Key(tonic % 12, "major" if mode in _MAJOR_SPELLED else "minor")


def semitone_offset(rc: RomanChord, mode: str) -> int:
    """Semitones from the tonic to the chord root."""
    shift = {"b": -1, "#": 1}.get(rc.accidental, 0)
    return (_steps(mode)[rc.degree - 1] + shift) % 12


def quality_text(rc: RomanChord) -> str:
    if rc.upper or rc.suffix.startswith(_FIXED_THIRD):
        return rc.suffix
    return "m" + rc.suffix


def resolve(rc: RomanChord, tonic: int, mode: str) -> ChordSpec:
    """Turn a roman chord into a real chord for the given tonic (pitch class 0-11)."""
    root = (tonic + semitone_offset(rc, mode)) % 12
    token = pc_name(root) + quality_text(rc) + (f":{rc.bars}" if rc.bars else "")
    try:
        return parse_chord(token)
    except ChordParseError as e:
        raise RomanParseError(f"{rc} is not a valid chord ({e})") from None
