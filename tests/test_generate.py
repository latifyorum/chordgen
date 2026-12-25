from dataclasses import replace

import pytest
from musiccore.chords import parse_chords

from chordgen.generate import generate
from chordgen.presets import Template, list_presets, load_preset
from chordgen.roman import parse_roman

ALL = [load_preset(n) for n in list_presets()]
A = 9


def plain(romans, **mutations):
    return replace(load_preset("dark_minor"), templates=(Template(tuple(romans)),),
                   seventh=0.0, add9=0.0, borrow=0.0, borrow_pool=(), **mutations)


def test_same_seed_same_result():
    p = load_preset("dark_minor")
    assert [c.text for c in generate(p, A, 8, seed=1)] == [c.text for c in generate(p, A, 8, seed=1)]
    assert [c.text for c in generate(p, A, 8, seed=1)] != [c.text for c in generate(p, A, 8, seed=2)]


@pytest.mark.parametrize("preset", ALL, ids=lambda p: p.name)
def test_every_key_every_preset(preset):
    starts = {(r.accidental, r.degree, r.upper) for t in preset.templates for r in [parse_roman(t.chords[0])]}
    for tonic in range(12):
        cands = generate(preset, tonic, 20, seed=tonic)
        assert cands and len({c.text for c in cands}) == len(cands)
        for c in cands:
            assert c.bars == preset.bars
            first = parse_roman(c.roman[0])  # mutations never swap the first chord's numeral
            assert (first.accidental, first.degree, first.upper) in starts
            assert parse_chords(c.text) == list(c.chords)  # the text reads back to the same chords


def test_same_seed_is_transposed_in_every_key():
    p = load_preset("dark_minor")
    shape = lambda c, t: [((x.root - t) % 12, x.quality, x.bars) for x in c.chords]
    base = [shape(c, 0) for c in generate(p, 0, 10, seed=5)]
    for tonic in (1, 6, 9, 11):
        assert [shape(c, tonic) for c in generate(p, tonic, 10, seed=5)] == base


def test_never_more_than_exist():
    p = plain(["i", "VI", "III", "VII"])
    assert [c.text for c in generate(p, A, 5, seed=0)] == ["Am | F | C | G"]


def test_seventh_chords():
    p = replace(plain(["i", "VII", "VI", "III"]), seventh=1.0)
    assert generate(p, A, 1, seed=0)[0].text == "Am7 | G7 | Fmaj7 | Cmaj7"


def test_add9_and_extended_chords_are_left_alone():
    p = replace(plain(["i", "VI", "iv7", "V7"]), add9=1.0)
    assert generate(p, A, 1, seed=0)[0].text == "Amadd9 | Fadd9 | Dm7 | E7"


def test_borrow_swaps_one_chord_and_keeps_length():
    p = replace(plain(["i:2", "VI", "VII"]), borrow=1.0, borrow_pool=("bII",))
    for c in generate(p, A, 3, seed=0):
        assert c.chords[0].root == A and c.chords[0].bars == 2
        assert c.bars == 4 and "Bb" in c.text


def test_flat_degrees_are_spelled_with_flats():
    p = plain(["i", "bII", "i", "VII"])
    assert generate(p, A, 1, seed=0)[0].text == "Am | Bb | Am | G"
    assert generate(p, 4, 1, seed=0)[0].text == "Em | F | Em | D"


def test_slot_lengths_survive():
    c = generate(plain(["i:2", "VI:1", "VII:1"]), A, 1, seed=0)[0]
    assert c.text == "Am:2 | F | G" and c.roman == ("i:2", "VI:1", "VII:1")


def test_n_must_be_positive():
    with pytest.raises(ValueError):
        generate(load_preset("dark_minor"), A, 0)


A_MINOR = load_preset("dark_minor")


def test_no_locks_changes_nothing():
    assert [c.text for c in generate(A_MINOR, A, 8, seed=1)] == [c.text for c in generate(A_MINOR, A, 8, seed=1, locked={})]


def test_locked_chords_stay_in_every_candidate_and_every_key():
    for tonic in (0, 5, 9, 10):
        cands = generate(A_MINOR, tonic, 8, seed=1, locked={0: "i", 2: "III"})
        assert cands
        for c in cands:
            assert c.roman[0] == "i" and c.roman[2] == "III"
            assert c.chords[0].root == tonic and c.chords[2].root == (tonic + 3) % 12


def test_a_longer_lock_picks_the_templates_that_fit():
    cands = generate(A_MINOR, A, 4, seed=1, locked={0: "i:2"})
    assert cands and all(c.roman[0] == "i:2" and c.bars == 4 for c in cands)


def test_locked_chords_are_never_extended_or_swapped():
    p = replace(plain(["i", "VI", "III", "VII"]), seventh=1.0)
    assert generate(p, A, 1, seed=0, locked={0: "i", 1: "VI"})[0].text == "Am | F | Cmaj7 | G7"
    p = replace(plain(["i", "VI", "III", "VII"]), borrow=1.0, borrow_pool=("bII",))
    for seed in range(20):
        c = generate(p, A, 1, seed=seed, locked={1: "VI"})[0]
        assert c.roman[0] == "i" and c.roman[1] == "VI"


def test_a_lock_may_be_any_chord_the_slot_can_hold():
    cands = generate(A_MINOR, A, 4, seed=1, locked={0: "iv"})
    assert cands and all(c.roman[0] == "iv" and c.text.startswith("Dm") for c in cands)


@pytest.mark.parametrize("locked", [{0.5: "i"}, {1.5: "i"}, {0: "i:5"}, {0: "Q"}, {-1: "i"}, {float("nan"): "i"}])
def test_impossible_locks_are_errors(locked):
    with pytest.raises(ValueError):
        generate(A_MINOR, A, 4, seed=1, locked=locked)


def chord_at(c, bar):
    pos = 0.0
    for r, ch in zip(c.roman, c.chords):
        if pos == bar:
            return r
        pos += ch.bars


def test_every_mode_has_a_preset_and_names_its_key():
    assert {load_preset(n).mode for n in list_presets()} == {
        "major", "minor", "dorian", "phrygian", "harmonic_minor", "phrygian_dominant", "mixolydian"}
    c = generate(load_preset("dorian_groove"), A, 1, seed=0)[0]
    assert c.key_name == "A dorian" and c.text.startswith("Am")


def test_phrygian_second_is_spelled_with_a_flat():
    texts = [c.text for c in generate(load_preset("phrygian_dark"), A, 20, seed=1)]
    assert any("Bb" in t for t in texts) and not any("A#" in t for t in texts)


def test_mode_aware_sevenths():
    p = replace(load_preset("mixolydian_drive"), templates=(Template(("I", "VII", "IV", "I")),), seventh=1.0, add9=0.0,
                borrow=0.0, borrow_pool=())
    assert generate(p, A, 1, seed=0)[0].text == "A7 | Gmaj7 | Dmaj7 | A7"
    p = replace(load_preset("dorian_groove"), templates=(Template(("i", "IV", "VII", "ii")),), seventh=1.0, add9=0.0,
                borrow=0.0, borrow_pool=())
    assert generate(p, A, 1, seed=0)[0].text == "Am7 | D7 | Gmaj7 | Bm7"


def test_eight_bar_presets_lock_in_the_second_half():
    cands = generate(load_preset("dark_minor_8"), A, 6, seed=2, locked={4: "iv"})
    assert len(cands) >= 3
    for c in cands:
        assert c.bars == 8 and chord_at(c, 4) == "iv"
    assert len({c.text for c in generate(load_preset("dark_minor_8"), A, 24, seed=1)}) == 24


def test_two_bar_preset_has_a_push():
    cands = generate(load_preset("dark_minor_2"), A, 30, seed=1)
    assert all(c.bars == 2 for c in cands) and any(ch.bars == 0.5 for c in cands for ch in c.chords)


def test_adjacent_identical_chords_are_merged():
    p = plain(["i", "VI", "VI", "VII"])
    c = generate(p, A, 1, seed=0)[0]
    assert c.text == "Am | F:2 | G" and c.bars == 4 and c.roman == ("i", "VI:2", "VII")
    for preset in ALL:
        for tonic in (0, 4, 9):
            for c in generate(preset, tonic, 30, seed=tonic):
                assert all((a.root, a.quality, a.bass) != (b.root, b.quality, b.bass) for a, b in zip(c.chords, c.chords[1:]))


def test_a_locked_chord_is_not_merged_away():
    p = plain(["i", "III", "VII", "VI"])
    c = generate(p, A, 1, seed=0, locked={2: "III"})[0]
    assert c.roman == ("i", "III", "III", "VI")
