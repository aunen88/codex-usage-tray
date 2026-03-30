import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from popup import _fmt_tokens, _fmt_resets, _threshold_color

def test_fmt_tokens_millions():
    assert _fmt_tokens(6_734_871) == "6.7M"

def test_fmt_tokens_thousands():
    assert _fmt_tokens(26_073) == "26.1K"

def test_fmt_tokens_small():
    assert _fmt_tokens(500) == "500"

def test_fmt_resets_hours():
    assert _fmt_resets(15072) == "4h 11m"

def test_fmt_resets_minutes():
    assert _fmt_resets(720) == "12m"

def test_fmt_resets_under_minute():
    assert _fmt_resets(30) == "< 1m"

def test_threshold_color_green():
    p = {"GREEN": "#4ade80", "ORANGE": "#fb923c", "RED": "#f87171"}
    assert _threshold_color(5.0, p) == "#4ade80"

def test_threshold_color_orange():
    p = {"GREEN": "#4ade80", "ORANGE": "#fb923c", "RED": "#f87171"}
    assert _threshold_color(75.0, p) == "#fb923c"

def test_threshold_color_red():
    p = {"GREEN": "#4ade80", "ORANGE": "#fb923c", "RED": "#f87171"}
    assert _threshold_color(91.0, p) == "#f87171"
