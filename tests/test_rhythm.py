import pytest

from chordgen.rhythm import PATTERNS, hits

AM = (57, 60, 64)


def starts(h):
    return [x[0] for x in h]


def test_sustain_is_one_hit_for_the_whole_chord():
    assert hits(AM, 1) == [(0, 16, AM, 90)] and hits(AM, 2)[0][:2] == (0, 32) and len(hits(AM, 2)) == 1


def test_patterns_repeat_per_bar_and_stop_at_the_end_of_the_chord():
    assert starts(hits(AM, 1, "quarters")) == [0, 4, 8, 12]
    assert starts(hits(AM, 0.5, "quarters")) == [0, 4]
    assert starts(hits(AM, 2, "quarters")) == [0, 4, 8, 12, 16, 20, 24, 28]
    assert len(hits(AM, 1.5, "eighths")) == 12
    assert starts(hits(AM, 0.5, "offbeat")) == [2, 6]
    assert starts(hits(AM, 1, "tresillo")) == [0, 3, 6, 8, 11, 14]


def test_a_hit_that_runs_past_the_end_is_cut_short():
    h = hits(AM, 0.25, "tresillo")  # 4 steps: the hit on step 3 would last 2 steps
    assert [(s, ln) for s, ln, _, _ in h] == [(0, 2), (3, 1)]


def test_arpeggios_play_one_note_at_a_time():
    up = [n for _, _, n, _ in hits(AM, 1, "arp_up")]
    assert all(len(n) == 1 for n in up) and [n[0] for n in up] == [57, 60, 64, 57, 60, 64, 57, 60]
    pingpong = [n[0] for _, _, n, _ in hits(AM, 1, "arp_updown")]
    assert pingpong == [57, 60, 64, 60, 57, 60, 64, 60]
    assert len(hits(AM, 1, "arp_16th")) == 16 and all(ln == 1 for _, ln, _, _ in hits(AM, 1, "arp_16th"))
    assert [n[0] for _, _, n, _ in hits((57, 64), 1, "arp_updown")][:4] == [57, 64, 57, 64]
    assert [n[0] for _, _, n, _ in hits((57,), 1, "arp_up")][:3] == [57, 57, 57]


@pytest.mark.parametrize("rhythm", list(PATTERNS))
@pytest.mark.parametrize("bars", [0.25, 0.5, 1, 1.5, 2, 4])
def test_every_hit_stays_inside_the_chord(rhythm, bars):
    for s, ln, notes, vel in hits(AM, bars, rhythm):
        assert s >= 0 and ln >= 1 and s + ln <= round(bars * 16) and notes and 1 <= vel <= 127


def test_unknown_rhythm():
    with pytest.raises(ValueError):
        hits(AM, 1, "waltz")
