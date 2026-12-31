# chordgen

Key + preset -> chord progression candidates, as text, MIDI and JSON. Python 3.9+.
Sibling of **riffgen** and **bassgen**; the chord text and MIDI it writes are what those two read.

```bash
pip install -e .
python -m chordgen --key A --preset dark_minor --n 6 --out out
python -m pytest
```

```
A minor | dark_minor | 4 bars | 140 BPM
  01  i7 bIImaj7 i7 VII          Am7 | Bbmaj7 | Am7 | G
  02  iadd9 VImaj7 IIIadd9 VII7  Amadd9 | Fmaj7 | Cadd9 | G7
  03  i7 bII i7 VII              Am7 | Bb | Am7 | G
  04  i VImaj7 IIImaj7 VII       Am | Fmaj7 | Cmaj7 | G
  05  i III VII VI               Am | C | G | F
  06  i7 VImaj7 V VII7           Am7 | Fmaj7 | E | G7
```

Web UI: `chordgen-web` (or `python -m chordgen.web`) opens http://127.0.0.1:8767 : pick key and preset, audition each
progression in the browser, pin the ones you like (they stay when you generate again or roll a new seed), lock single chords
(click a chord, then Generate keeps it at that bar), copy the text or download the MIDI. It only listens on localhost.

The preview uses Salamander Grand Piano. Press **Space** or **Play** to start or stop the selected progression. Hover over **ⓘ** or focus it with the keyboard for a setting explanation. To export several variations, mark each with **☆** in the transport and click **Starred MIDI** to download a ZIP of separate MIDI files. The **Pin** button keeps a progression available when generating again.

Each progression has an editable piano roll for its chord and bass notes. Click or tap an empty cell to add a note. Drag a note to change its pitch or timing. Right-click a note to remove it, or select it and press **Delete**. Playback and MIDI downloads include your edits.

![ChordGen web UI](docs/screenshots/chordgen.png)

Options: `--key` (tonic only, e.g. `A`, `F#`, `Bb`; major/minor comes from the preset), `--preset` (name or path to a `.json`),
`--n` (default 8), `--seed` (default 42, same seed = same result), `--bpm` (default 140), `--voicing` (`smooth` or `root`, default `smooth`), `--lock BAR=ROMAN` (repeatable), `--sort calm|tense`, `--rhythm`, `--out` (default `out`), `--list-presets`.

Writes `chords_01.mid` ... (a chord track and a bass track, 4/4), `candidates.txt` (one progression per line) and `candidates.json`.

## Using it with riffgen and bassgen

Install all three applications in the same environment and run `musiccore-workspace` to open them together.
See the [Musiccore setup instructions](https://github.com/latifyorum/musiccore#musiccore-workspace).
There, **→ riffgen** and **→ bassgen** switch to the corresponding app and fill in its chord text and tempo.
From standalone ChordGen, those buttons open or reuse a browser tab.
In the workspace, select a variation in each app and check **Play together** next to **Play** to hear the three parts start together.
When starting the apps individually on custom ports, pass `--riffgen-port` and `--bassgen-port` to `chordgen-web`.

By hand:

* Paste a line of `candidates.txt` into the chord-text input of either tool (`Am7 | Bbmaj7 | Am7 | G`), or
* load a `chords_NN.mid` as the chord-progression MIDI.

## How it works

Templates are written in roman numerals and turned into chords for the key at the very end, so a seed gives the same
progression, transposed, in every key. Degrees count in the key's own scale (natural minor in a minor key), so in A minor
`i VI III VII` is Am F C G, and `bII` is Bb. A lower-case numeral is minor, an upper-case one is major, a suffix is any
[musiccore](https://github.com/latifyorum/musiccore) quality (`i7`, `IVmaj7`, `V7b9`, `iv5`, `VII:2` for two bars).

A preset is one JSON file (`chordgen/presets/`): mode, weighted templates, and mutation chances.

```json
{
  "mode": "minor", "bars": 4,
  "templates": [ { "chords": ["i", "VI", "III", "VII"], "weight": 3 }, { "chords": ["i:2", "VI", "VII"] } ],
  "mutations": { "seventh": 0.3, "add9": 0.1, "borrow": 0.15, "borrow_pool": ["bII", "V", "IV"] }
}
```

`seventh` / `add9` extend plain triads, `borrow` swaps one chord (never the first) for one from `borrow_pool`. Every template
must add up to `bars`.

## Modes and presets

Seven modes: major, minor, dorian, phrygian, harmonic_minor, phrygian_dominant, mixolydian. Roman numerals count in the mode's
own scale (in A dorian `IV` is D major, in A phrygian `II` is Bb), and sevenths follow the mode (`A7` in mixolydian,
`D7` for the dorian IV). Eleven presets: `dark_minor`, `power_minor`, `bright_major` (4 bars), `dark_minor_2` (2 bars, with
half-bar pushes like `Am:1.5 | G:0.5`), `dark_minor_8` and `bright_major_8` (8 bars, an A part answered by a B part),
`dorian_groove`, `phrygian_dark`, `harmonic_minor_drama`, `phrygian_dominant`, `mixolydian_drive`.

A preset can list `templates`, or `sections` plus a `form` such as `["A", "B"]`: every combination of one template per
section becomes a template. Two identical chords in a row (the end of A meeting the start of B) are merged into one longer
chord (`G:2`), because MIDI cannot tell them apart.

## Tension

Every chord gets a function (tonic, subdominant, dominant, color) from where its root sits in the key, and a tension number:
function + quality (a plain triad 0, a 7th 0.5-1, an altered dominant 2) + 0.75 for each chord tone outside the key's own
scale. A progression's tension is the bars-weighted average (+0.5 if it ends on a dominant), scaled to 0-10. Candidates show it
as `T 3.1`; `--sort calm|tense` and the Sort selector order by it. It is a rule of thumb, not a measurement: it knows nothing
about melody, rhythm or how the chords sound together, so use it to sort, not to judge. The numbers are in `scoring.py`.

## Locking chords

`--lock 0=i --lock 2=III` keeps a chord at a start bar (0 = the first bar); everything else is generated around it. Roman
numerals are used, so the same lock works in every key. The engine first looks for templates with slots that match each lock.
If none fit, a locked chord can span adjacent slots when both edges align with template boundaries. Locks cannot overlap.
In the web UI, click a chord to lock it, then press Generate or Roll.

## Rhythm

`--rhythm` (and the Rhythm selector) decides how each chord is played: `sustain` (default), `quarters`, `eighths`, `offbeat`,
`tresillo` (3+3+2 trap-style stabs), `arp_up`, `arp_updown`, `arp_16th`. A pattern is one bar and repeats for every bar of
the chord (a half-bar chord plays the first half of it). The bass track stays sustained. riffgen and bassgen read chords from
MIDI as held blocks, so with a rhythm other than `sustain` the CLI also writes `chords_NN_blocks.mid`; the text and the
-> riffgen / -> bassgen buttons are not affected.

## Voicing

`smooth` (default) tries every inversion and octave of each chord inside C3-C5 and picks the voicing for the whole
progression that moves the least from chord to chord, including from the last chord back to the first, so a loop does not
jump. `root` is a plain root-position block chord. The bass is its own track (C2-B2), so inversions never change the bass.

## Limits

Tension is rule-based (see above), a lock holds a chord only at its start bar and length, voicing is one close-position block (no spread or
drop voicings), error messages in English only.
