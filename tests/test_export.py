import json

import mido
import pytest
from musiccore.chords import parse_chords

from chordgen.export import TICKS_PER_BAR, bass_pitch, chord_pitches, to_dict, write_json, write_midi, write_text
from chordgen.generate import Candidate, generate
from chordgen.presets import load_preset
from chordgen.voicing import voice
from musiccore.pitch import Key


def candidate(text, tonic=9, mode="minor"):
    chords = tuple(parse_chords(text))
    return Candidate("test", Key(tonic, mode), tuple("x" for _ in chords), chords, tuple(False for _ in chords))


def notes(track):
    """[(start, end, pitch)] from a track."""
    out, tick, on = [], 0, {}
    for msg in track:
        tick += msg.time
        if msg.type == "note_on":
            on[msg.note] = tick
        elif msg.type == "note_off":
            out.append((on.pop(msg.note), tick, msg.note))
    return sorted(out)


def test_pitches():
    am = parse_chords("Am")[0]
    assert chord_pitches(am) == (57, 60, 64) and bass_pitch(am) == 45
    assert chord_pitches(parse_chords("Cmaj7")[0]) == (48, 52, 55, 59)
    assert bass_pitch(parse_chords("C/E")[0]) == 40  # slash bass
    assert chord_pitches(parse_chords("C/E")[0]) == (48, 52, 55)
    assert all(48 <= chord_pitches(c)[0] <= 59 and 36 <= bass_pitch(c) <= 47
               for c in parse_chords("C C# D D# E F F# G G# A A# B"))


def test_midi_roundtrip(tmp_path):
    cand = candidate("Am:2 F G/B")
    path = write_midi(cand, tmp_path / "x.mid", bpm=120)
    mid = mido.MidiFile(str(path))
    assert mid.ticks_per_beat == 480 and len(mid.tracks) == 3
    meta, chords, bass = mid.tracks
    assert [m.tempo for m in meta if m.type == "set_tempo"] == [mido.bpm2tempo(120)]
    assert [m.key for m in meta if m.type == "key_signature"] == ["Am"]
    c = notes(chords)
    assert {(s, e) for s, e, p in c if s == 0} == {(0, 2 * TICKS_PER_BAR)}  # Am lasts two bars
    assert sorted({p for s, e, p in c if s == 0}) == list(voice(cand.chords)[0])
    assert max(e for s, e, p in c) == 4 * TICKS_PER_BAR
    b = notes(bass)
    assert [(s, p) for s, e, p in b] == [(0, 45), (2 * TICKS_PER_BAR, 41), (3 * TICKS_PER_BAR, 47)]  # A2, F2, B2 (the slash bass)


def test_same_chord_twice_restarts_the_notes(tmp_path):
    mid = mido.MidiFile(str(write_midi(candidate("Am Am"), tmp_path / "x.mid")))
    assert sorted((s, e) for s, e, p in notes(mid.tracks[1]) if p == 57) == [(0, TICKS_PER_BAR), (TICKS_PER_BAR, 2 * TICKS_PER_BAR)]


def test_bpm_range(tmp_path):
    with pytest.raises(ValueError):
        write_midi(candidate("Am"), tmp_path / "x.mid", bpm=5)


def test_text_and_json(tmp_path):
    cands = generate(load_preset("dark_minor"), 9, 4, seed=3)
    assert write_text(cands, tmp_path / "c.txt").read_text(encoding="utf-8").splitlines() == [c.text for c in cands]
    data = json.loads(write_json(cands, tmp_path / "c.json", bpm=90).read_text(encoding="utf-8"))
    assert [d["text"] for d in data] == [c.text for c in cands]
    first = data[0]
    assert first["key"] == "A minor" and first["tempo"] == 90 and first["mode"] == "minor"
    assert [c["symbol"] for c in first["chords"]] == [s.split(":")[0] for s in cands[0].text.split(" | ")]
    assert first["chords"][0]["notes"] == list(voice(cands[0].chords)[0]) and first["voicing"] == "smooth"


def test_to_dict_slash_chord():
    d = to_dict(candidate("C/E:2", tonic=0, mode="major"))
    assert d["chords"][0]["symbol"] == "C/E" and d["chords"][0]["bars"] == 2 and d["chords"][0]["bass_note"] == 40


def test_root_voicing_option(tmp_path):
    mid = mido.MidiFile(str(write_midi(candidate("Am F"), tmp_path / "x.mid", voicing="root")))
    assert sorted({p for s, e, p in notes(mid.tracks[1]) if s == 0}) == [57, 60, 64]


def test_json_has_function_and_tension(tmp_path):
    cands = generate(load_preset("dark_minor"), 9, 3, seed=2)
    data = json.loads(write_json(cands, tmp_path / "c.json").read_text(encoding="utf-8"))
    for d in data:
        assert 0 <= d["tension"] <= 10
        assert d["chords"][0]["function"] == "tonic" and all(isinstance(c["tension"], float) for c in d["chords"])


def active_counts(track):
    on, peak, tick, timeline = set(), 0, 0, []
    for msg in track:
        tick += msg.time
        if msg.type == "note_on":
            on.add(msg.note)
        elif msg.type == "note_off":
            on.discard(msg.note)
        peak = max(peak, len(on))
    return peak


def test_rhythm_changes_only_the_chord_track(tmp_path):
    cand = candidate("Am:2 F")
    sus = mido.MidiFile(str(write_midi(cand, tmp_path / "a.mid")))
    for rhythm, per_bar in (("quarters", 4), ("tresillo", 6)):
        mid = mido.MidiFile(str(write_midi(cand, tmp_path / "b.mid", rhythm=rhythm)))
        assert notes(mid.tracks[2]) == notes(sus.tracks[2])  # the bass stays sustained
        chord = notes(mid.tracks[1])
        assert len(chord) == len(voice(cand.chords)[0]) * per_bar * 3  # three bars of block chords
        assert max(e for s, e, p in chord) <= 3 * TICKS_PER_BAR


def test_arpeggio_midi_is_monophonic_and_velocities_vary(tmp_path):
    mid = mido.MidiFile(str(write_midi(candidate("Am F"), tmp_path / "a.mid", rhythm="arp_up")))
    assert active_counts(mid.tracks[1]) == 1
    vels = {m.velocity for m in mid.tracks[1] if m.type == "note_on"}
    assert len(vels) > 1


def test_json_carries_the_hits(tmp_path):
    d = to_dict(candidate("Am:2 F"), rhythm="tresillo")
    assert d["rhythm"] == "tresillo"
    first = d["chords"][0]["hits"]
    assert [h[0] for h in first][:6] == [0.0, 0.75, 1.5, 2.0, 2.75, 3.5] and len(first) == 12  # two bars
    assert first[0][1] == 0.5 and first[0][2] == d["chords"][0]["notes"]
    assert to_dict(candidate("Am"))["chords"][0]["hits"][0][:2] == [0.0, 4.0]  # sustain: one 4-beat hit
