import argparse
import os
import re

from musiccore.pitch import pitch_class

from .export import write_json, write_midi, write_text
from .generate import generate
from .presets import list_presets, load_preset
from .rhythm import PATTERNS
from .scoring import SORTS, analyze, sort_by_tension
from .voicing import STYLES

_KEY_RE = re.compile(r"^([A-Ga-g])([#b♯♭]?)$")


def parse_tonic(text: str) -> int:
    m = _KEY_RE.match(text.strip())
    if not m:
        raise ValueError(f"Invalid key {text!r}: give only the tonic, e.g. A, F#, Bb (the mode comes from the preset)")
    return pitch_class(*m.groups())


def parse_locks(items: list) -> dict:
    locks = {}
    for item in items:
        bar, sep, token = item.partition("=")
        try:
            if not sep or not token.strip():
                raise ValueError
            locks[float(bar)] = token.strip()
        except ValueError:
            raise ValueError(f"Invalid --lock {item!r}: use BAR=ROMAN, e.g. 2=III (bar 0 is the first bar)") from None
    return locks


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="chordgen", description="Key + preset -> chord progression candidates")
    ap.add_argument("--key", default="A", help="tonic, e.g. A, F#, Bb (major/minor comes from the preset)")
    ap.add_argument("--preset", default="dark_minor", help="built-in preset name or path to a .json preset")
    ap.add_argument("--n", type=int, default=8, help="number of candidates")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--bpm", type=int, default=140)
    ap.add_argument("--voicing", default="smooth", choices=STYLES, help="smooth = voice leading, root = root-position blocks")
    ap.add_argument("--lock", action="append", default=[], metavar="BAR=ROMAN",
                    help="keep a chord at a start bar, e.g. --lock 0=i --lock 2=III (repeatable)")
    ap.add_argument("--sort", default="none", choices=SORTS, help="order the candidates by tension: calm first or tense first")
    ap.add_argument("--rhythm", default="sustain", choices=tuple(PATTERNS), help="how each chord is played: sustained, stabs or arpeggios")
    ap.add_argument("--out", default="out")
    ap.add_argument("--list-presets", action="store_true", help="show the built-in presets and exit")
    a = ap.parse_args(argv)

    if a.list_presets:
        for name in list_presets():
            p = load_preset(name)
            print(f"{name:20} {p.mode:17} {p.bars:g} bars  {p.description}")
        return 0

    try:
        tonic = parse_tonic(a.key)
        preset = load_preset(a.preset)
        candidates = sort_by_tension(generate(preset, tonic, a.n, a.seed, parse_locks(a.lock)), a.sort)
        os.makedirs(a.out, exist_ok=True)
        paths = [write_midi(c, os.path.join(a.out, f"chords_{i:02d}.mid"), a.bpm, a.voicing, a.rhythm) for i, c in enumerate(candidates, 1)]
        if a.rhythm != "sustain":  # riffgen and bassgen read chords from sustained blocks, so keep those files too
            for i, c in enumerate(candidates, 1):
                write_midi(c, os.path.join(a.out, f"chords_{i:02d}_blocks.mid"), a.bpm, a.voicing)
    except ValueError as e:  # PresetError, RomanParseError and bad arguments are all ValueErrors
        ap.error(str(e))

    write_text(candidates, os.path.join(a.out, "candidates.txt"))
    write_json(candidates, os.path.join(a.out, "candidates.json"), a.bpm, a.voicing, a.rhythm)

    print(f"{candidates[0].key_name} | {preset.name} | {preset.bars:g} bars | {a.bpm} BPM | {a.voicing} voicing | {a.rhythm}")
    for i, (c, path) in enumerate(zip(candidates, paths), 1):
        print(f"  {i:02d}  {' '.join(c.roman):<26} {c.text:<42} T {analyze(c).tension:.1f}")
    print(f"-> {a.out}/ ({len(paths)} MIDI files, candidates.txt, candidates.json)")
    if len(candidates) < a.n:
        print(f"note: this preset only produced {len(candidates)} different progressions")
    return 0
