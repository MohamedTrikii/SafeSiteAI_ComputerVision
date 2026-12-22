"""Evidence photos: the French detail is readable (font with accents, or the text without accents)."""

from PIL import Image

import evidence


def test_text_without_accents_when_no_font_has_them():
    assert evidence._plain("engin à 1,5 m · zone Aire de levage, gants protégés") == \
        "engin a 1,5 m · zone Aire de levage, gants proteges"


def test_snapshot_with_and_without_a_font(tmp_path, monkeypatch):
    img = Image.new("RGB", (640, 360))
    args = ([[0, 0], [600, 0], [600, 300]], [(100, 50, 160, 250)], (100, 50, 160, 250), "engin à 1,5 m · zone Levage")
    shot, crop = evidence.save(img, tmp_path / "a", *args)
    assert shot.is_file() and crop.is_file()
    monkeypatch.setattr(evidence, "FONTS", [])                  # e.g. a server without fonts
    evidence._font.cache_clear()
    try:
        assert evidence._font(20)[1] is False
        assert evidence.save(img, tmp_path / "b", *args)[0].is_file()
    finally:
        evidence._font.cache_clear()
