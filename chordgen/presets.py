"""Presets are data: a JSON file per style (mode, progression templates, mutation chances).

    {
      "description": "...",
      "mode": "minor",                       # "major" | "minor"
      "bars": 4,                             # every template must add up to this many bars
      "templates": [ {"chords": ["i", "VI", "III", "VII"], "weight": 3}, ... ],
      "mutations": {                         # all optional, chances 0..1
        "seventh": 0.3,                      # a plain triad becomes a seventh chord
        "add9": 0.1,                         # a plain triad becomes add9 / madd9
        "borrow": 0.15,                      # one chord (never the first) is swapped for one from borrow_pool
        "borrow_pool": ["bII", "V", "IV"]
      }
    }

Instead of ``templates`` a preset can use ``sections`` + ``form`` (see the 8-bar presets): each section is a list of
alternative templates, ``form`` (e.g. ["A", "B"]) says which sections follow each other, and every combination becomes a
template (weights multiply). ``mode`` is one of: major, minor, dorian, phrygian, harmonic_minor, phrygian_dominant, mixolydian.

Built-in presets live in ``chordgen/presets/``; ``--preset path/to/my.json`` loads your own.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .roman import MODE_STEPS, RomanParseError, parse_roman, resolve

PRESET_DIR = Path(__file__).parent / "presets"

_TOP_KEYS = {"description", "mode", "bars", "templates", "sections", "form", "mutations"}
_MUTATION_KEYS = {"seventh", "add9", "borrow", "borrow_pool"}


class PresetError(ValueError):
    """A preset that is missing, malformed or inconsistent."""


@dataclass(frozen=True)
class Template:
    chords: tuple  # roman tokens, each with an optional :bars
    weight: float = 1.0


@dataclass(frozen=True)
class Preset:
    name: str
    description: str
    mode: str
    bars: float
    templates: tuple
    seventh: float = 0.0
    add9: float = 0.0
    borrow: float = 0.0
    borrow_pool: tuple = ()


def list_presets() -> list:
    return sorted(p.stem for p in PRESET_DIR.glob("*.json"))


def load_preset(name_or_path: str) -> Preset:
    p = Path(name_or_path)
    if p.suffix.lower() == ".json":
        path = p
    elif p.name == name_or_path:  # a plain name, no directories
        path = PRESET_DIR / f"{name_or_path}.json"
    else:
        path = PRESET_DIR / "_missing_.json"
    if not path.is_file():
        raise PresetError(f"Unknown preset {name_or_path!r}. Built-in presets: {', '.join(list_presets())}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise PresetError(f"{path.name}: invalid JSON ({e})") from None
    return _build(path.stem, data)


def _number(name, label, value, low, high=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PresetError(f"{name}: {label} must be a number")
    if value < low or (high is not None and value > high):
        raise PresetError(f"{name}: {label} must be between {low} and {high}" if high is not None
                          else f"{name}: {label} must be greater than {low}")
    return float(value)


def _expand_sections(name: str, data: dict) -> list:
    sections, form = data.get("sections"), data.get("form")
    if not isinstance(sections, dict) or not sections:
        raise PresetError(f"{name}: sections must be a non-empty object")
    if not isinstance(form, list) or not form or not all(isinstance(f, str) for f in form):
        raise PresetError(f'{name}: form must be a list of section names, e.g. ["A", "B"]')
    options = {}
    for sec, items in sections.items():
        if not isinstance(items, list) or not items:
            raise PresetError(f"{name}: section {sec} needs a non-empty list of templates")
        parsed = []
        for i, t in enumerate(items, 1):
            chords = t.get("chords") if isinstance(t, dict) else None
            if not isinstance(chords, list) or not chords or not all(isinstance(c, str) for c in chords):
                raise PresetError(f"{name}: section {sec} template {i} needs a non-empty list of chord strings")
            parsed.append((chords, _number(name, f"section {sec} template {i} weight", t.get("weight", 1), 0)))
        options[sec] = parsed
    unknown = sorted({f for f in form if f not in options})
    if unknown:
        raise PresetError(f"{name}: form uses unknown section(s): {', '.join(unknown)}")
    combos = [([], 1.0)]
    for sec in form:  # every occurrence picks its own template
        combos = [(c + chords, w * weight) for c, w in combos for chords, weight in options[sec]]
        if len(combos) > 5000:
            raise PresetError(f"{name}: the form expands to more than 5000 templates")
    return [{"chords": c, "weight": w} for c, w in combos]


def _build(name: str, data) -> Preset:
    if not isinstance(data, dict):
        raise PresetError(f"{name}: the preset must be a JSON object")
    unknown = set(data) - _TOP_KEYS
    if unknown:
        raise PresetError(f"{name}: unknown key(s): {', '.join(sorted(unknown))}")
    mode = data.get("mode")
    if mode not in MODE_STEPS:
        raise PresetError(f"{name}: mode must be one of: {', '.join(MODE_STEPS)}")
    bars = _number(name, "bars", data.get("bars"), 0)
    if bars <= 0:
        raise PresetError(f"{name}: bars must be greater than 0")

    if "sections" in data or "form" in data:
        if "templates" in data:
            raise PresetError(f"{name}: use either templates or sections + form, not both")
        raw_templates = _expand_sections(name, data)
    else:
        raw_templates = data.get("templates")
    if not isinstance(raw_templates, list) or not raw_templates:
        raise PresetError(f"{name}: templates must be a non-empty list")
    templates = []
    for i, t in enumerate(raw_templates, 1):
        chords = t.get("chords") if isinstance(t, dict) else None
        if not isinstance(chords, list) or not chords or not all(isinstance(c, str) for c in chords):
            raise PresetError(f"{name}: template {i} needs a non-empty list of chord strings")
        weight = _number(name, f"template {i} weight", t.get("weight", 1), 0)
        if weight <= 0:
            raise PresetError(f"{name}: template {i} weight must be greater than 0")
        total = 0.0
        for token in chords:
            try:
                rc = parse_roman(token)
                resolve(rc, 0, mode)  # must be a real chord
            except RomanParseError as e:
                raise PresetError(f"{name}: template {i}: {e}") from None
            total += float(rc.bars) if rc.bars else 1.0
        if total != bars:
            raise PresetError(f"{name}: template {i} is {total:g} bars long, the preset says {bars:g}")
        templates.append(Template(tuple(chords), weight))

    mutations = data.get("mutations", {})
    if not isinstance(mutations, dict):
        raise PresetError(f"{name}: mutations must be an object")
    unknown = set(mutations) - _MUTATION_KEYS
    if unknown:
        raise PresetError(f"{name}: unknown mutation(s): {', '.join(sorted(unknown))}")
    chances = {k: _number(name, f"mutations.{k}", mutations.get(k, 0), 0, 1) for k in ("seventh", "add9", "borrow")}
    pool = mutations.get("borrow_pool", [])
    if not isinstance(pool, list) or not all(isinstance(c, str) for c in pool):
        raise PresetError(f"{name}: mutations.borrow_pool must be a list of chord strings")
    for token in pool:
        try:
            resolve(parse_roman(token), 0, mode)
        except RomanParseError as e:
            raise PresetError(f"{name}: borrow_pool: {e}") from None
    if chances["borrow"] > 0 and not pool:
        raise PresetError(f"{name}: borrow is above 0 but borrow_pool is empty")

    return Preset(
        name=name,
        description=str(data.get("description", "")),
        mode=mode,
        bars=bars,
        templates=tuple(templates),
        seventh=chances["seventh"],
        add9=chances["add9"],
        borrow=chances["borrow"],
        borrow_pool=tuple(pool),
    )
