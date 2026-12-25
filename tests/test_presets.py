import json

import pytest

from chordgen.presets import PresetError, list_presets, load_preset
from chordgen.roman import MODE_STEPS

GOOD = {
    "mode": "minor", "bars": 4,
    "templates": [{"chords": ["i", "VI", "III", "VII"]}],
}


def write(tmp_path, data, name="p.json"):
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def test_builtin_presets_load():
    names = list_presets()
    assert {"dark_minor", "power_minor", "bright_major", "dark_minor_2", "dark_minor_8", "dorian_groove", "phrygian_dominant"} <= set(names)
    for name in names:
        p = load_preset(name)
        assert p.mode in MODE_STEPS and p.templates


def test_custom_preset_from_path(tmp_path):
    p = load_preset(write(tmp_path, GOOD))
    assert p.name == "p" and p.bars == 4 and p.seventh == 0


@pytest.mark.parametrize("change", [
    {"mode": "wide"},
    {"bars": 3},  # template adds up to 4
    {"templates": []},
    {"templates": [{"chords": ["i", "VIII", "III", "VII"]}]},
    {"templates": [{"chords": ["i", "VI", "III", "VII"], "weight": 0}]},
    {"mutations": {"seventh": 1.5}},
    {"mutations": {"borrow": 0.5}},  # no pool
    {"mutations": {"flavour": 1}},
    {"colour": "red"},
])
def test_bad_presets(tmp_path, change):
    with pytest.raises(PresetError):
        load_preset(write(tmp_path, {**GOOD, **change}))


def test_template_length_counts_bars_suffix(tmp_path):
    ok = {**GOOD, "templates": [{"chords": ["i:2", "VI", "VII"]}]}
    assert load_preset(write(tmp_path, ok)).bars == 4


def test_unknown_and_invalid_json(tmp_path):
    with pytest.raises(PresetError):
        load_preset("nope")
    with pytest.raises(PresetError):
        load_preset("../dark_minor")
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    with pytest.raises(PresetError):
        load_preset(str(bad))


SECTIONED = {"mode": "minor", "bars": 4, "form": ["A", "B"], "sections": {
    "A": [{"chords": ["i", "VI"], "weight": 2}, {"chords": ["i", "VII"]}],
    "B": [{"chords": ["iv", "V"]}, {"chords": ["III", "V"], "weight": 3}]}}


def test_sections_expand_to_every_combination(tmp_path):
    p = load_preset(write(tmp_path, SECTIONED))
    assert len(p.templates) == 4 and p.bars == 4
    assert {t.chords for t in p.templates} >= {("i", "VI", "iv", "V"), ("i", "VII", "III", "V")}
    assert max(t.weight for t in p.templates) == 6  # 2 * 3


@pytest.mark.parametrize("change", [
    {"form": ["A", "C"]}, {"form": []}, {"sections": {}}, {"templates": [{"chords": ["i", "VI", "III", "VII"]}]},
    {"bars": 8}, {"sections": {"A": [], "B": [{"chords": ["iv", "V"]}]}},
])
def test_bad_sections(tmp_path, change):
    with pytest.raises(PresetError):
        load_preset(write(tmp_path, {**SECTIONED, **change}))
