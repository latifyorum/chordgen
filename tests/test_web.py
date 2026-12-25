import json
import threading
import urllib.error
import urllib.request

import mido
import pytest

from chordgen.web import Handler, ThreadingHTTPServer


@pytest.fixture(scope="module")
def base():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def call(base, path, body=None):
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_page_and_meta(base):
    code, html = call(base, "/")
    assert code == 200 and b"chordgen" in html
    meta = json.loads(call(base, "/api/meta")[1])
    assert "dark_minor" in [p["name"] for p in meta["presets"]] and len(meta["keys"]) == 12


def test_generate_and_exclude_pinned(base):
    first = json.loads(call(base, "/api/generate", {"key": "A", "preset": "dark_minor", "n": 4, "seed": 1})[1])["candidates"]
    assert len(first) == 4 and first[0]["key"] == "A minor"
    pinned = first[0]["text"]
    again = json.loads(call(base, "/api/generate", {"key": "A", "preset": "dark_minor", "n": 4, "seed": 1,
                                                     "exclude": [pinned]})[1])["candidates"]
    assert len(again) == 4 and pinned not in [c["text"] for c in again]


def test_midi_download(base):
    code, data = call(base, "/api/midi", {"text": "Am7 | G/B:2 | F", "tonic": 9, "mode": "minor", "bpm": 100})
    assert code == 200
    import io
    mid = mido.MidiFile(file=io.BytesIO(data))
    assert mid.ticks_per_beat == 480 and len(mid.tracks) == 3


@pytest.mark.parametrize("path, body", [
    ("/api/generate", {"key": "Am"}), ("/api/generate", {"preset": "nope"}), ("/api/generate", {"n": 0}),
    ("/api/generate", {"bpm": "fast"}), ("/api/midi", {"text": "Cxyz", "tonic": 0, "mode": "minor"}),
    ("/api/midi", {"text": "C", "tonic": 0, "mode": "wide"}), ("/api/midi", {"text": "C", "tonic": 12, "mode": "minor"}),
])
def test_bad_requests_are_400_with_a_message(base, path, body):
    code, data = call(base, path, body)
    assert code == 400 and json.loads(data)["error"]


def test_unknown_path(base):
    assert call(base, "/api/nope")[0] == 404


def test_voice_endpoint_and_voicing_option(base):
    code, data = call(base, "/api/voice", {"texts": ["Am | F | C | G", "Dm7"], "voicing": "root"})
    v = json.loads(data)["voicings"]
    assert code == 200 and v[0][0] == [57, 60, 64] and len(v[0]) == 4 and len(v[1]) == 1
    cand = json.loads(call(base, "/api/generate", {"n": 1, "seed": 1, "voicing": "root"})[1])["candidates"][0]
    assert cand["voicing"] == "root" and 48 <= cand["chords"][0]["notes"][0] <= 59
    for path, body in [("/api/voice", {"texts": "Am"}), ("/api/voice", {"texts": ["Cxyz"]}),
                       ("/api/voice", {"texts": ["Am"], "voicing": "wide"}), ("/api/generate", {"voicing": "wide"}),
                       ("/api/midi", {"text": "C", "tonic": 0, "mode": "minor", "voicing": "wide"})]:
        assert call(base, path, body)[0] == 400


def test_locked_chords(base):
    cands = json.loads(call(base, "/api/generate", {"key": "A", "n": 4, "seed": 1,
                                                    "locked": {"0": "i", "2": "III"}})[1])["candidates"]
    assert cands and all(c["chords"][0]["roman"] == "i" and c["chords"][2]["roman"] == "III" for c in cands)
    for locked in ([], {"x": "i"}, {"0": "i:5"}, {"0": "Q"}, {str(i): "i" for i in range(17)}):
        assert call(base, "/api/generate", {"locked": locked})[0] == 400


def test_meta_tells_the_ui_where_riffgen_and_bassgen_listen(base):
    assert json.loads(call(base, "/api/meta")[1])["targets"] == {"riffgen": 8766, "bassgen": 8765}


def test_modal_candidates_and_midi(base):
    cands = json.loads(call(base, "/api/generate", {"key": "A", "preset": "phrygian_dark", "n": 3})[1])["candidates"]
    assert cands and cands[0]["key"] == "A phrygian" and cands[0]["mode"] == "phrygian"
    assert call(base, "/api/midi", {"text": "Am | Bb", "tonic": 9, "mode": "phrygian"})[0] == 200


def test_rhythm_in_the_api(base):
    code, data = call(base, "/api/voice", {"texts": ["Am:2 | F"], "voicing": "root", "rhythm": "quarters"})
    h = json.loads(data)["hits"][0]
    assert code == 200 and len(h[0]) == 8 and len(h[1]) == 4 and h[1][0][2] == [53, 57, 60]
    cand = json.loads(call(base, "/api/generate", {"n": 1, "seed": 1, "rhythm": "arp_up"})[1])["candidates"][0]
    assert cand["rhythm"] == "arp_up" and all(len(x["hits"][0][2]) == 1 for x in cand["chords"])
    sus = call(base, "/api/midi", {"text": "Am | F", "tonic": 9, "mode": "minor"})[1]
    arp = call(base, "/api/midi", {"text": "Am | F", "tonic": 9, "mode": "minor", "rhythm": "arp_16th"})[1]
    assert len(arp) > len(sus)
    for path, body in [("/api/generate", {"rhythm": "waltz"}), ("/api/voice", {"texts": ["Am"], "rhythm": "waltz"}),
                       ("/api/midi", {"text": "C", "tonic": 0, "mode": "minor", "rhythm": "waltz"})]:
        assert call(base, path, body)[0] == 400
