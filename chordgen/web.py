"""Local web UI for chordgen:  python -m chordgen.web   (or the chordgen-web command)."""
from __future__ import annotations

import argparse
import json
import os
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from musiccore.studio import serve_asset, serve_midi_archive

from musiccore.chords import parse_chords
from musiccore.pitch import Key

from .cli import parse_tonic
from .export import hits_json, midi_bytes, to_dict
from .generate import Candidate, generate
from .presets import list_presets, load_preset
from .roman import MODE_STEPS, key_for
from .voicing import voice

HERE = os.path.dirname(os.path.abspath(__file__))
KEYS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
MAX_BODY = 100_000
TARGETS = {"riffgen": 8766, "bassgen": 8765}  # where the sibling UIs listen; set by --riffgen-port / --bassgen-port


def _int(req: dict, name: str, default: int, low: int, high: int) -> int:
    v = req.get(name, default)
    if isinstance(v, bool) or not isinstance(v, int) or not low <= v <= high:
        raise ValueError(f"{name} must be a whole number between {low} and {high}")
    return v


def api_meta() -> dict:
    presets = [load_preset(n) for n in list_presets()]
    return {"keys": KEYS, "targets": TARGETS, "presets": [
        {"name": p.name, "mode": p.mode, "bars": p.bars, "description": p.description} for p in presets]}


def _locks(raw) -> dict:
    if not isinstance(raw, dict) or len(raw) > 16:
        raise ValueError("locked must be an object with at most 16 entries: start bar -> roman chord")
    try:
        return {float(k): str(v) for k, v in raw.items()}
    except ValueError:
        raise ValueError('locked keys must be bar numbers, e.g. {"0": "i"}') from None


def api_generate(req: dict) -> dict:
    tonic = parse_tonic(str(req.get("key", "A")))
    preset = load_preset(str(req.get("preset", "dark_minor")))
    n = _int(req, "n", 8, 1, 24)
    seed = _int(req, "seed", 42, 0, 2**31 - 1)
    bpm = _int(req, "bpm", 140, 20, 400)
    skip = {str(t) for t in req.get("exclude", [])[:64]}  # pinned progressions are not offered again
    voicing, rhythm = str(req.get("voicing", "smooth")), str(req.get("rhythm", "sustain"))
    found = [c for c in generate(preset, tonic, n + len(skip), seed, _locks(req.get("locked", {}))) if c.text not in skip][:n]
    return {"candidates": [to_dict(c, i, bpm, voicing, rhythm) for i, c in enumerate(found, 1)]}


def _parse(text) -> tuple:
    text = str(text)
    if len(text) > 2000:
        raise ValueError("chord text is too long")
    chords = tuple(parse_chords(text))
    if len(chords) > 64:
        raise ValueError("at most 64 chords")
    return chords


def api_voice(req: dict) -> dict:
    """Re-voice chord texts (the UI uses this when the voicing selector changes)."""
    texts = req.get("texts")
    if not isinstance(texts, list) or len(texts) > 64:
        raise ValueError("texts must be a list of at most 64 chord texts")
    voicing = str(req.get("voicing", "smooth"))
    rhythm = str(req.get("rhythm", "sustain"))
    voicings, played = [], []
    for t in texts:
        chords = _parse(t)
        voiced = voice(chords, voicing)
        voicings.append([list(v) for v in voiced])
        played.append([hits_json(v, c.bars, rhythm) for v, c in zip(voiced, chords)])
    return {"voicings": voicings, "hits": played}


def api_midi(req: dict) -> bytes:
    mode = req.get("mode")
    if mode not in MODE_STEPS:
        raise ValueError(f"mode must be one of: {', '.join(MODE_STEPS)}")
    tonic = _int(req, "tonic", 0, 0, 11)
    chords = _parse(req.get("text", ""))
    cand = Candidate("web", key_for(tonic, mode), tuple("" for _ in chords), chords, tuple(False for _ in chords), mode)
    return midi_bytes(cand, _int(req, "bpm", 140, 20, 400), str(req.get("voicing", "smooth")), str(req.get("rhythm", "sustain")))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep the console quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, data):
        self._send(code, json.dumps(data).encode("utf-8"), "application/json")

    def do_GET(self):
        if serve_asset(self):
            return
        if self.path == "/api/meta":
            self._json(200, api_meta())
        elif self.path in ("/", "/index.html", "/workspace", "/workspace/"):
            page = "workspace.html" if self.path.startswith("/workspace") else "web_ui.html"
            with open(os.path.join(HERE, page), "rb") as f:
                self._send(200, f.read(), "text/html; charset=utf-8")
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if serve_midi_archive(self):
            return
        if self.path not in ("/api/generate", "/api/midi", "/api/voice"):
            return self._json(404, {"error": "not found"})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if size > MAX_BODY:
                raise ValueError("request too large")
            req = json.loads(self.rfile.read(size) or b"{}")
            if not isinstance(req, dict):
                raise ValueError("the request must be a JSON object")
            if self.path == "/api/generate":
                self._json(200, api_generate(req))
            elif self.path == "/api/voice":
                self._json(200, api_voice(req))
            else:
                self._send(200, api_midi(req), "audio/midi")
        except (ValueError, TypeError) as e:  # bad input, bad preset, bad chord text, bad JSON
            self._json(400, {"error": str(e)})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="chordgen.web", description="chordgen web UI (local only)")
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--riffgen-port", type=int, default=8766, help="port of the riffgen web UI (default 8766)")
    ap.add_argument("--bassgen-port", type=int, default=8765, help="port of the bassgen web UI (default 8765)")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)
    TARGETS["riffgen"], TARGETS["bassgen"] = a.riffgen_port, a.bassgen_port
    server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)  # localhost only
    url = f"http://127.0.0.1:{a.port}"
    print(f"chordgen web UI: {url}  (Ctrl+C to stop)")
    if not a.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
