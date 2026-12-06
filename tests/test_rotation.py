"""Tests for multi-rotation reading (fake backend, no OCR engine)."""

import pytest

from ocracy.base import BBox, OcrResult, TextBlock
from ocracy.rotation import (
    iou,
    map_bbox_to_original,
    merge_duplicates,
    read_rotated,
)

PIL = pytest.importorskip("PIL.Image")

W, H = 100, 40  # deliberately non-square
MARK = (10, 5, 30, 15)  # the marked region in the original image's pixels


def _marked_image():
    from PIL import Image

    img = Image.new("RGB", (W, H), "white")
    img.paste((255, 0, 0), MARK)
    return img


def _fake_read(image, **kwargs):
    """A 'backend' that reports the red region wherever it is in the image it gets."""
    red = image.convert("RGB").point(lambda v: 255 if v < 128 else 0).split()[1]
    box = red.getbbox()  # non-white in the green channel = the red patch
    block = TextBlock("mark", bbox=BBox(*box), confidence=0.9, level="word")
    return OcrResult.from_blocks([block], backend="fake", raw={"seen": image.size})


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
def test_every_rotation_maps_the_box_back_to_the_original(angle):
    res = read_rotated(_fake_read, _marked_image(), rotations=(angle,))
    (block,) = res.blocks
    assert block.bbox.as_tuple == MARK
    assert block.meta.get("rotation", 0) == angle


def test_90_and_270_see_the_rotated_frame_but_map_back():
    res = read_rotated(_fake_read, _marked_image(), rotations=(0, 90, 270))
    assert res.raw[0] == {"seen": (W, H)}
    assert res.raw[90] == {"seen": (H, W)}  # width and height swapped
    assert res.raw[270] == {"seen": (H, W)}
    assert res.meta["rotations"] == [0, 90, 270]
    # the same region read three times merges into one block in original pixels
    assert [b.bbox.as_tuple for b in res.blocks] == [MARK]


def test_polygon_is_mapped_too():
    box = BBox.from_polygon([(0, 0), (4, 0), (4, 2), (0, 2)])
    mapped = map_bbox_to_original(box, 90, width=W, height=H)
    assert mapped.polygon[0] == (W - 0, 0)  # (x, y) -> (W - y, x)
    assert mapped.as_tuple == (W - 2, 0, W, 4)


def test_no_merge_keeps_every_rotation():
    res = read_rotated(
        _fake_read, _marked_image(), rotations=(0, 90, 270), merge_iou=None
    )
    assert len(res.blocks) == 3


def test_merge_keeps_the_more_confident_and_distinct_boxes():
    a = TextBlock("a", BBox(0, 0, 10, 10), 0.4, "word")
    b = TextBlock("a", BBox(1, 1, 10, 10), 0.8, "word")
    far = TextBlock("z", BBox(50, 50, 60, 60), 0.1, "word")
    nobox = TextBlock("n", None, None, "word")
    other_level = TextBlock("a", BBox(0, 0, 10, 10), 0.1, "line")
    kept = merge_duplicates([a, b, far, nobox, other_level], merge_iou=0.5)
    assert kept == [b, far, nobox, other_level]
    assert iou(BBox(0, 0, 10, 10), BBox(20, 20, 30, 30)) == 0.0


def test_merge_threshold_is_a_keyword():
    a = TextBlock("a", BBox(0, 0, 10, 10), 0.4, "word")
    b = TextBlock("a", BBox(5, 0, 15, 10), 0.8, "word")  # iou 1/3
    assert len(merge_duplicates([a, b], merge_iou=0.5)) == 2
    assert len(merge_duplicates([a, b], merge_iou=0.3)) == 1


def test_unsupported_angle_is_an_informative_error():
    with pytest.raises(ValueError, match="multiples of 90"):
        read_rotated(_fake_read, _marked_image(), rotations=(45,))
    with pytest.raises(ValueError, match="at least one"):
        read_rotated(_fake_read, _marked_image(), rotations=())


def test_facade_default_is_unchanged_and_rotations_goes_through(monkeypatch):
    import ocracy
    from ocracy import services

    calls = []

    class _Handle:
        def read(self, image, **kw):
            calls.append((image, kw))
            return _fake_read(image)

    monkeypatch.setattr(type(services), "__getitem__", lambda s, k: _Handle())
    img = _marked_image()

    plain = ocracy.ocr(img, backend="fake", languages=["en"])
    assert calls == [(img, {"languages": ["en"]})]  # same call as before
    assert plain.raw == {"seen": (W, H)}

    calls.clear()
    assert ocracy.ocr(img, backend="fake", rotations=(0,)).raw == {"seen": (W, H)}
    assert len(calls) == 1

    calls.clear()
    res = ocracy.ocr(img, backend="fake", rotations=(0, 90, 270), languages=["en"])
    assert len(calls) == 3 and all(kw == {"languages": ["en"]} for _, kw in calls)
    assert [b.bbox.as_tuple for b in res.blocks] == [MARK]


def test_text_only_backend_keeps_its_text_and_meta():
    def text_only(image, **kw):
        return OcrResult.from_text("hello", backend="vlm", markdown="# hi")

    res = read_rotated(text_only, _marked_image(), rotations=(0, 90))
    assert res.text == "hello\nhello"
    assert res.meta["runs"][0]["meta"] == {"markdown": "# hi"}
    assert res.meta["runs"][90]["text"] == "hello"


def test_single_effective_rotation_returns_the_result_untouched():
    sentinel = OcrResult.from_text("laid\nout", backend="x")
    for rot in ((0, 0), [360], 0, (0,)):
        assert read_rotated(lambda im, **k: sentinel, _marked_image(), rotations=rot) is sentinel


def test_bare_int_rotation_is_accepted():
    res = read_rotated(_fake_read, _marked_image(), rotations=90)
    assert res.blocks[0].bbox.as_tuple == MARK


def test_merge_iou_must_be_in_unit_interval():
    for bad in (0, -0.1, 1.5):
        with pytest.raises(ValueError, match="merge_iou"):
            read_rotated(_fake_read, _marked_image(), rotations=(0, 90), merge_iou=bad)
        with pytest.raises(ValueError, match="merge_iou"):
            merge_duplicates([], merge_iou=bad)


def test_zero_confidence_is_not_treated_as_missing():
    zero = TextBlock("a", BBox(0, 0, 10, 10), 0.0, "word")
    none = TextBlock("a", BBox(0, 0, 10, 10), None, "word")
    assert merge_duplicates([none, zero]) == [zero]
    assert merge_duplicates([zero, none]) == [zero]


def test_exif_orientation_is_applied_once_for_every_run():
    img = _marked_image()
    exif = img.getexif()
    exif[0x0112] = 6  # stored sideways: displays rotated 90 degrees clockwise
    sideways = img.copy()
    sideways.info["exif"] = exif.tobytes()
    seen = []

    def spy(image, **kw):
        seen.append(image.size)
        return _fake_read(image)

    read_rotated(spy, sideways, rotations=(0, 90))
    assert seen == [(H, W), (W, H)]  # upright frame is H x W; the 90 copy swaps it
