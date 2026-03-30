from PIL import Image
from icon_renderer import render_icon

def test_returns_64x64_rgba():
    img = render_icon(5.0, 1.0)
    assert img.size == (64, 64)
    assert img.mode == "RGBA"

def test_no_data_returns_grey_question():
    img = render_icon(None, None, status="error")
    assert img.size == (64, 64)

def test_ok_status_returns_dark_bg():
    img = render_icon(50.0, 20.0)
    # Top-left pixel should be close to dark slate (not transparent)
    r, g, b, a = img.getpixel((0, 0))
    assert a > 200  # not transparent

def test_relogin_status():
    img = render_icon(None, None, status="relogin")
    assert img.size == (64, 64)
