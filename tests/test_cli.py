import json

import pytest

from chordgen.cli import main, parse_tonic


def test_parse_tonic():
    assert [parse_tonic(x) for x in ("A", "f#", "Bb", "C♯")] == [9, 6, 10, 1]
    for bad in ("Am", "H", "", "A##"):
        with pytest.raises(ValueError):
            parse_tonic(bad)


def test_run(tmp_path, capsys):
    out = tmp_path / "o"
    assert main(["--key", "F#", "--preset", "dark_minor", "--n", "3", "--bpm", "100", "--out", str(out)]) == 0
    assert sorted(p.name for p in out.iterdir()) == [
        "candidates.json", "candidates.txt", "chords_01.mid", "chords_02.mid", "chords_03.mid"]
    assert len((out / "candidates.txt").read_text(encoding="utf-8").splitlines()) == 3
    assert json.loads((out / "candidates.json").read_text(encoding="utf-8"))[0]["key"] == "F# minor"
    assert "F# minor | dark_minor | 4 bars | 100 BPM" in capsys.readouterr().out


def test_list_presets(capsys):
    assert main(["--list-presets"]) == 0
    assert "dark_minor" in capsys.readouterr().out


@pytest.mark.parametrize("args", [["--key", "Am"], ["--preset", "nope"], ["--bpm", "5"], ["--n", "0"]])
def test_bad_arguments_exit_with_an_error(tmp_path, args):
    with pytest.raises(SystemExit) as e:
        main(args + ["--out", str(tmp_path / "o")])
    assert e.value.code == 2


def test_lock_option(tmp_path):
    out = tmp_path / "o"
    assert main(["--n", "3", "--lock", "0=i", "--lock", "2=III", "--out", str(out)]) == 0
    for line in (out / "candidates.txt").read_text(encoding="utf-8").splitlines():
        chords = line.split(" | ")
        assert chords[0].startswith("Am") and chords[2].startswith("C")


@pytest.mark.parametrize("lock", ["x", "0=", "=i", "a=i", "0=i:5", "0=Q"])
def test_bad_lock_exits_with_an_error(tmp_path, lock):
    with pytest.raises(SystemExit) as e:
        main(["--lock", lock, "--out", str(tmp_path / "o")])
    assert e.value.code == 2


def test_sort_option(tmp_path, capsys):
    assert main(["--n", "8", "--sort", "tense", "--out", str(tmp_path / "o")]) == 0
    ts = [float(line.rsplit(" T ", 1)[1]) for line in capsys.readouterr().out.splitlines() if " T " in line]
    assert len(ts) == 8 and ts == sorted(ts, reverse=True)


def test_rhythm_option_keeps_a_blocks_file_for_riffgen_and_bassgen(tmp_path):
    out = tmp_path / "o"
    assert main(["--n", "2", "--rhythm", "tresillo", "--out", str(out)]) == 0
    assert {p.name for p in out.iterdir()} == {"candidates.json", "candidates.txt", "chords_01.mid", "chords_02.mid",
                                               "chords_01_blocks.mid", "chords_02_blocks.mid"}
    assert json.loads((out / "candidates.json").read_text(encoding="utf-8"))[0]["rhythm"] == "tresillo"
    with pytest.raises(SystemExit):
        main(["--rhythm", "waltz", "--out", str(tmp_path / "x")])
