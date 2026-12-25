import pytest
from musiccore.chords import parse_chords
from musiccore.pitch import Key

from chordgen.generate import Candidate, generate
from chordgen.roman import key_for
from chordgen.presets import list_presets, load_preset
from chordgen.scoring import analyze, sort_by_tension


def cand(text, tonic=9, mode="minor"):
    chords = tuple(parse_chords(text))
    return Candidate("t", key_for(tonic, mode), tuple("x" for _ in chords), chords, tuple(False for _ in chords), mode)


def test_functions():
    assert analyze(cand("Am | F | C | G")).functions == ("tonic", "subdominant", "tonic", "dominant")
    assert analyze(cand("C | G | Am | F", 0, "major")).functions == ("tonic", "dominant", "tonic", "subdominant")
    assert analyze(cand("Am | Bb | Am | G")).functions[1] == "color"  # the Phrygian bII
    assert analyze(cand("C | Bb | F | G", 0, "major")).functions[1] == "color"  # borrowed bVII


def test_chord_tension_numbers():
    # tonic triad 0 | subdominant triad 1 | + maj7 0.5 | dominant 2 + 7th 1 + the G# outside A minor 0.75
    assert analyze(cand("Am | F | Fmaj7 | E7")).chord_tension == (0.0, 1.0, 1.5, 3.75)


def test_more_colour_means_more_tension():
    plain = analyze(cand("Am | F | C | G")).tension
    sevenths = analyze(cand("Am7 | Fmaj7 | Cmaj7 | G7")).tension
    colour = analyze(cand("Am7 | Bbmaj7 | E7b9 | G7")).tension
    assert plain < sevenths < colour


def test_longer_chords_weigh_more_and_a_dominant_ending_adds_tension():
    assert analyze(cand("Am:3 | G")).tension < analyze(cand("Am | G:3")).tension
    assert analyze(cand("Am | G | F | Am")).tension < analyze(cand("Am | F | Am | G")).tension


def test_range_for_every_preset_and_key():
    for name in list_presets():
        for tonic in range(12):
            for c in generate(load_preset(name), tonic, 8, seed=tonic):
                a = analyze(c)
                assert 0 <= a.tension <= 10 and len(a.functions) == len(a.chord_tension) == len(c.chords)


def test_tension_does_not_depend_on_the_key():
    p = load_preset("dark_minor")
    base = [analyze(c).tension for c in generate(p, 0, 10, seed=5)]
    assert [analyze(c).tension for c in generate(p, 7, 10, seed=5)] == base


def test_sorting():
    cs = [cand("Am | G"), cand("Am | F"), cand("Am7 | Bbmaj7 | E7b9 | G7")]
    t = [analyze(c).tension for c in cs]
    assert [analyze(c).tension for c in sort_by_tension(cs, "calm")] == sorted(t)
    assert [analyze(c).tension for c in sort_by_tension(cs, "tense")] == sorted(t, reverse=True)
    assert sort_by_tension(cs, "none") == cs
    with pytest.raises(ValueError):
        sort_by_tension(cs, "loud")


def test_modal_functions_and_scale():
    assert analyze(cand("Am | Bb | Am | Gm", 9, "phrygian")).functions == ("tonic", "subdominant", "tonic", "dominant")
    assert analyze(cand("A | G | D | A", 9, "mixolydian")).functions == ("tonic", "subdominant", "subdominant", "tonic")
    # the G# of a major V is outside natural minor (+0.75) but inside harmonic minor
    assert analyze(cand("Am | E", 9, "harmonic_minor")).chord_tension == (0.0, 2.0)
    assert analyze(cand("Am | E", 9, "minor")).chord_tension == (0.0, 2.75)
