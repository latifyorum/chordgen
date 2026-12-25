import pytest
from musiccore.chords import format_chord
from musiccore.pitch import pitch_class

from chordgen.roman import RomanParseError, parse_roman, resolve, semitone_offset

A, C = pitch_class("A"), pitch_class("C")


def chord(token, tonic, mode, flats=False):
    return format_chord(resolve(parse_roman(token), tonic, mode), flats=flats)


@pytest.mark.parametrize("tokens, expected", [
    ("i VI III VII", "Am F C G"),
    ("i iv v i", "Am Dm Em Am"),
    ("i VI iv V", "Am F Dm E"),  # V is a major chord: harmonic-minor dominant
    ("i7 iv7 VII7 IIImaj7", "Am7 Dm7 G7 Cmaj7"),
    ("i5 VI5 VII5", "A5 F5 G5"),
    ("iiø vii° VII", "Bm7b5 Gdim G"),  # vii° counts from the natural-minor 7th, so it sits on G
])
def test_a_minor(tokens, expected):
    assert " ".join(chord(t, A, "minor") for t in tokens.split()) == expected


def test_c_major():
    assert " ".join(chord(t, C, "major") for t in "I V vi IV".split()) == "C G Am F"
    assert chord("bVII", C, "major", flats=True) == "Bb"
    assert chord("iv", C, "major") == "Fm"  # borrowed from the parallel minor
    assert chord("V7", C, "major") == "G7"


def test_flat_degree_in_minor_is_neapolitan():
    assert chord("bII", A, "minor", flats=True) == "Bb"


def test_lowercase_adds_minor_and_fixed_third_suffixes_are_left_alone():
    assert resolve(parse_roman("ii7"), C, "major").quality == "m7"
    assert resolve(parse_roman("iadd9"), A, "minor").quality == "madd9"
    assert resolve(parse_roman("imaj7"), A, "minor").quality == "mmaj7"
    assert resolve(parse_roman("ivsus4"), A, "minor").quality == "sus4"
    assert resolve(parse_roman("vii°7"), A, "minor").quality == "dim7"
    assert resolve(parse_roman("iv5"), A, "minor").quality == "5"
    assert resolve(parse_roman("V7b9"), A, "minor").quality == "7b9"


def test_bars():
    assert resolve(parse_roman("i:2"), A, "minor").bars == 2.0
    assert resolve(parse_roman("VI:0.5"), A, "minor").bars == 0.5
    assert str(parse_roman("i7:2")) == "i7:2"


def test_str_roundtrip():
    for token in ["i", "bII", "V7b9", "iv7", "VII:2", "i5", "#iv°"]:
        assert str(parse_roman(token)) == token


@pytest.mark.parametrize("bad", ["", "VIII", "x", "i/V", "i/G", "i:", "i:0.3", "i:0", "Ixyz", "ii13x"])
def test_bad_tokens(bad):
    with pytest.raises(RomanParseError):
        resolve(parse_roman(bad), A, "minor")


def test_offsets_use_the_keys_own_scale():
    assert semitone_offset(parse_roman("VI"), "minor") == 8
    assert semitone_offset(parse_roman("vi"), "major") == 9
    assert semitone_offset(parse_roman("bII"), "minor") == 1


def test_unknown_mode():
    with pytest.raises(ValueError):
        resolve(parse_roman("i"), A, "wide")


@pytest.mark.parametrize("mode, tokens, expected", [
    ("dorian", "i IV VII ii", "Am D G Bm"),  # the raised 6th: IV is a major chord
    ("phrygian", "i II vii", "Am A# Gm"),  # spelling (Bb) is decided later, per key
    ("harmonic_minor", "i iv V vii° III+", "Am Dm E G#dim Caug"),
    ("phrygian_dominant", "I II iv vii", "A A# Dm Gm"),
    ("mixolydian", "I VII IV v", "A G D Em"),
])
def test_modes(mode, tokens, expected):
    assert " ".join(chord(t, A, mode) for t in tokens.split()) == expected


def test_mode_offsets():
    assert semitone_offset(parse_roman("II"), "phrygian") == 1
    assert semitone_offset(parse_roman("VII"), "mixolydian") == 10
    assert semitone_offset(parse_roman("V"), "harmonic_minor") == 7
