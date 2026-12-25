"""Write candidates as MIDI (chord track + bass track), plain text and JSON.

Chords are voiced by chordgen.voicing (smooth voice leading by default, or root position). The bass
track plays the root (or the slash bass) between C2 and B2.
"""
from __future__ import annotations

import io
import json
from pathlib import Path

import mido
from musiccore.chords import format_chord
from musiccore.pitch import Key, pc_name

from .generate import Candidate
from .rhythm import STEPS_PER_BEAT, hits
from .scoring import analyze
from .voicing import root_position as chord_pitches
from .voicing import voice

TICKS_PER_BEAT = 480
TICKS_PER_BAR = TICKS_PER_BEAT * 4  # 4/4
BASS_LOW = 36  # bass notes land in C2..B2


def bass_pitch(spec) -> int:
    pc = spec.root if spec.bass is None else spec.bass
    return BASS_LOW + (pc - BASS_LOW) % 12


def _spans(candidate: Candidate) -> list:
    """(start_tick, end_tick, chord) for every chord."""
    spans, bars = [], 0.0
    for chord in candidate.chords:
        start = round(bars * TICKS_PER_BAR)
        bars += chord.bars
        spans.append((start, round(bars * TICKS_PER_BAR), chord))
    return spans


def _chord_notes(spans: list, voiced: list, rhythm: str) -> list:
    """(start_tick, end_tick, pitches, velocity) for the chord track."""
    step = TICKS_PER_BEAT // STEPS_PER_BEAT
    return [(s + st * step, s + (st + ln) * step, notes, vel)
            for (s, _, c), v in zip(spans, voiced) for st, ln, notes, vel in hits(v, c.bars, rhythm)]


def hits_json(pitches, bars: float, rhythm: str = "sustain") -> list:
    """[[start_beat, length_in_beats, [pitches], velocity], ...] for the UI's player."""
    return [[st / STEPS_PER_BEAT, ln / STEPS_PER_BEAT, list(notes), vel] for st, ln, notes, vel in hits(pitches, bars, rhythm)]


def _note_track(name: str, notes: list, channel: int, velocity: int) -> mido.MidiTrack:
    """notes: (start_tick, end_tick, pitches). A note ends before the next one starts on the same tick."""
    events = []
    for start, end, pitches, *accent in notes:
        for p in pitches:
            events.append((start, 1, p, mido.Message("note_on", channel=channel, note=p, velocity=accent[0] if accent else velocity)))
            events.append((end, 0, p, mido.Message("note_off", channel=channel, note=p, velocity=0)))
    events.sort(key=lambda e: e[:3])
    track = mido.MidiTrack([mido.MetaMessage("track_name", name=name, time=0)])
    last = 0
    for tick, _, _, msg in events:
        track.append(msg.copy(time=tick - last))
        last = tick
    track.append(mido.MetaMessage("end_of_track", time=0))
    return track


def _midi_key(key: Key) -> str:
    return pc_name(key.tonic, key.flats) + ("m" if key.mode == "minor" else "")


def build_midi(candidate: Candidate, bpm: int = 140, voicing: str = "smooth", rhythm: str = "sustain") -> mido.MidiFile:
    if not 20 <= bpm <= 400:
        raise ValueError(f"bpm must be between 20 and 400, got {bpm}")
    voiced = voice(candidate.chords, voicing)
    spans = _spans(candidate)
    meta = mido.MidiTrack([
        mido.MetaMessage("track_name", name=f"chordgen {candidate.preset} {candidate.key_name}", time=0),
        mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0),
        mido.MetaMessage("time_signature", numerator=4, denominator=4, time=0),
    ])
    try:
        meta.append(mido.MetaMessage("key_signature", key=_midi_key(candidate.key), time=0))
    except ValueError:  # a key mido has no signature for; the file is fine without it
        pass
    meta.append(mido.MetaMessage("end_of_track", time=0))

    mid = mido.MidiFile(type=1, ticks_per_beat=TICKS_PER_BEAT)
    mid.tracks.append(meta)
    mid.tracks.append(_note_track("Chords", _chord_notes(spans, voiced, rhythm), 0, 90))
    mid.tracks.append(_note_track("Bass", [(s, e, (bass_pitch(c),)) for s, e, c in spans], 1, 100))
    return mid


def midi_bytes(candidate: Candidate, bpm: int = 140, voicing: str = "smooth", rhythm: str = "sustain") -> bytes:
    buf = io.BytesIO()
    build_midi(candidate, bpm, voicing, rhythm).save(file=buf)
    return buf.getvalue()


def write_midi(candidate: Candidate, path, bpm: int = 140, voicing: str = "smooth", rhythm: str = "sustain") -> Path:
    path = Path(path)
    build_midi(candidate, bpm, voicing, rhythm).save(str(path))
    return path


def write_text(candidates: list, path) -> Path:
    """One progression per line; paste a line into riffgen or bassgen's chord-text input."""
    path = Path(path)
    path.write_text("\n".join(c.text for c in candidates) + "\n", encoding="utf-8")
    return path


def to_dict(candidate: Candidate, index: int = 1, bpm: int = 140, voicing: str = "smooth", rhythm: str = "sustain") -> dict:
    voiced = voice(candidate.chords, voicing)
    a = analyze(candidate)
    return {
        "index": index,
        "preset": candidate.preset,
        "key": candidate.key_name,
        "tonic": candidate.key.tonic,
        "mode": candidate.scale_mode,
        "tempo": bpm,
        "voicing": voicing,
        "rhythm": rhythm,
        "tension": a.tension,
        "bars": candidate.bars,
        "text": candidate.text,
        "chords": [
            {
                "symbol": format_chord(c, flats=f, default_bars=c.bars),  # no :N here, bars is its own field
                "roman": r,
                "function": fn,
                "tension": t,
                "quality": c.quality,
                "root": c.root,
                "bass": c.bass,
                "bars": c.bars,
                "notes": list(v),
                "hits": hits_json(v, c.bars, rhythm),
                "bass_note": bass_pitch(c),
            }
            for c, r, f, v, fn, t in zip(candidate.chords, candidate.roman, candidate.flats, voiced, a.functions, a.chord_tension)
        ],
    }


def write_json(candidates: list, path, bpm: int = 140, voicing: str = "smooth", rhythm: str = "sustain") -> Path:
    path = Path(path)
    data = [to_dict(c, i, bpm, voicing, rhythm) for i, c in enumerate(candidates, 1)]
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
