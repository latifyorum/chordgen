import pytest

from chordgen.generate import _length, _merge_repeats, _starts, _templates_for_locks
from chordgen.presets import load_preset
from chordgen.roman import parse_roman


@pytest.mark.parametrize("preset_name", ["bright_major_8", "dark_minor_8"])
def test_a_chord_merged_across_sections_can_be_locked(preset_name):
    templates = [(t, [parse_roman(token) for token in t.chords])
                 for t in load_preset(preset_name).templates]
    for _, base in templates:
        merged = _merge_repeats(base, set())
        lock = next((chord for start, chord in zip(_starts(merged), merged)
                     if start == 3 and _length(chord) == 2), None)
        if lock is not None:
            break
    else:
        pytest.fail("The preset has no chord merged across bars 4 and 5")

    later_lock = parse_roman("V")
    matches = _templates_for_locks(templates, {3: lock, 5: later_lock})
    assert matches
    for _, (romans, fixed) in matches:
        starts = _starts(romans)
        assert {starts[i]: romans[i] for i in fixed} == {3: lock, 5: later_lock}
        assert sum(map(_length, romans)) == 8
        assert 4 not in starts
    assert _templates_for_locks(templates, {3: lock, 4: later_lock}) == []
