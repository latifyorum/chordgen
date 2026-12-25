import pytest
from musiccore.chords import parse_chords

from chordgen.generate import generate
from chordgen.presets import list_presets, load_preset
from chordgen.voicing import HIGH, LOW, _move, root_position, voice


def total_movement(v):  # loop closing included: v[-1] -> v[0]
    return sum(_move(v[i - 1], x) for i, x in enumerate(v))


def test_root_style_is_root_position():
    chords = parse_chords("Am Cmaj7 G/B")
    assert voice(chords, "root") == [root_position(c) for c in chords]
    assert root_position(chords[0]) == (57, 60, 64)


def test_smooth_keeps_every_chord_tone_and_stays_in_the_window():
    for name in list_presets():
        for tonic in range(12):
            for cand in generate(load_preset(name), tonic, 6, seed=tonic):
                for spec, v in zip(cand.chords, voice(cand.chords)):
                    assert {p % 12 for p in v} == {(spec.root + i) % 12 for i in spec.intervals}
                    assert list(v) == sorted(v) and LOW <= v[0] and v[-1] <= HIGH


def test_smooth_moves_less_than_root_position():
    smooth = root = 0.0
    for tonic in range(12):
        for cand in generate(load_preset("dark_minor"), tonic, 8, seed=tonic):
            smooth += total_movement(voice(cand.chords))
            root += total_movement(voice(cand.chords, "root"))
    assert smooth < 0.8 * root


def test_edge_cases():
    assert voice([]) == []
    (v,) = voice(parse_chords("Am"))
    assert abs(sum(v) / len(v) - 60) < 6  # a lone chord sits near the middle
    a, b = voice(parse_chords("Am Am"))
    assert a == b
    assert voice(parse_chords("C/E")) == voice(parse_chords("C"))  # the bass lives on its own track
    with pytest.raises(ValueError):
        voice(parse_chords("Am"), "wide")


def test_deterministic():
    chords = parse_chords("Am7 | Bbmaj7 | Am7 | G")
    assert voice(chords) == voice(chords)
