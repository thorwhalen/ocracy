"""Multi-rotation reading: run any backend on rotated copies, return one result.

Engines such as Apple Vision read text in its upright orientation, so book
spines, labels on the side of a box and rotated scans are mostly missed.
:func:`read_rotated` runs a backend on each requested rotation of the image,
maps every box back into the *original* image's pixel frame, and merges
duplicates (the same word read at two rotations) by box overlap. It wraps a
plain ``read(image, **kwargs) -> OcrResult`` callable, so it works for every
backend; :func:`ocracy.ocr` uses it when called with ``rotations=``.

Rotation angles are counter-clockwise degrees, as in PIL's
``Image.rotate(angle, expand=True)``; only multiples of 90 are supported
(for those, the mapping is exact).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Optional, Tuple

from ocracy.base import BBox, OcrResult, TextBlock

#: Rotations (CCW degrees) with an exact box mapping.
SUPPORTED_ROTATIONS: Tuple[int, ...] = (0, 90, 180, 270)

#: Default box-overlap (IoU) at or above which two blocks count as duplicates.
DEFAULT_MERGE_IOU: float = 0.5


def normalize_rotations(rotations) -> Tuple[int, ...]:
    """Validate ``rotations`` (an angle or a sequence) as unique ints mod 360, in order.

    >>> normalize_rotations((0, 360, 90))
    (0, 90)
    >>> normalize_rotations(270)
    (270,)
    """
    if isinstance(rotations, int):
        rotations = (rotations,)
    out: list = []
    for angle in rotations:
        if angle % 90 != 0:
            raise ValueError(
                f"Unsupported rotation {angle!r}: use multiples of 90 "
                f"({SUPPORTED_ROTATIONS})."
            )
        a = int(angle) % 360
        if a not in out:
            out.append(a)
    if not out:
        raise ValueError("rotations must contain at least one angle")
    return tuple(out)


def map_point_to_original(
    x: float, y: float, angle: int, *, width: float, height: float
) -> Tuple[float, float]:
    """Map a pixel point of the image rotated by ``angle`` back to the original.

    ``width`` and ``height`` are the *original* image's size. ``angle`` is the
    CCW rotation applied with ``expand=True`` (0, 90, 180 or 270).
    """
    if angle == 0:
        return x, y
    if angle == 90:
        return width - y, x
    if angle == 180:
        return width - x, height - y
    if angle == 270:
        return y, height - x
    raise ValueError(f"Unsupported rotation {angle!r}")


def map_bbox_to_original(
    bbox: BBox, angle: int, *, width: float, height: float
) -> BBox:
    """Map a box of the rotated image back to the original image's pixels."""
    corners = [
        (bbox.x0, bbox.y0),
        (bbox.x1, bbox.y0),
        (bbox.x1, bbox.y1),
        (bbox.x0, bbox.y1),
    ]
    mapped = [
        map_point_to_original(x, y, angle, width=width, height=height)
        for x, y in corners
    ]
    xs = [p[0] for p in mapped]
    ys = [p[1] for p in mapped]
    polygon = None
    if bbox.polygon:
        polygon = tuple(
            map_point_to_original(x, y, angle, width=width, height=height)
            for x, y in bbox.polygon
        )
    return BBox(min(xs), min(ys), max(xs), max(ys), polygon=polygon)


def iou(a: BBox, b: BBox) -> float:
    """Intersection-over-union of two boxes (0 when disjoint or empty)."""
    iw = min(a.x1, b.x1) - max(a.x0, b.x0)
    ih = min(a.y1, b.y1) - max(a.y0, b.y0)
    if iw <= 0 or ih <= 0:
        return 0.0
    inter = iw * ih
    union = a.area + b.area - inter
    return inter / union if union > 0 else 0.0


def _rank(block: TextBlock) -> float:
    """Confidence for comparing duplicates; a missing one loses to any present one."""
    return -1.0 if block.confidence is None else block.confidence


def merge_duplicates(
    blocks: Sequence[TextBlock], *, merge_iou: float = DEFAULT_MERGE_IOU
) -> list:
    """Drop blocks that overlap an already-kept block of the same level.

    Of two overlapping blocks the more confident one wins (a missing
    confidence loses to a present one; ties keep the earlier block). Blocks
    without a box are always kept. Matching is greedy (against the first kept block
    that overlaps enough) and by IoU, so a line split differently at two rotations
    is not recognised as one detection. ``merge_iou`` must be in ``(0, 1]``.
    """
    if not 0 < merge_iou <= 1:
        raise ValueError(f"merge_iou must be in (0, 1], got {merge_iou!r}")
    kept: list = []
    for block in blocks:
        if block.bbox is None:
            kept.append(block)
            continue
        for i, other in enumerate(kept):
            if (
                other.bbox is not None
                and other.level == block.level
                and iou(other.bbox, block.bbox) >= merge_iou
            ):
                if _rank(block) > _rank(other):
                    kept[i] = block
                break
        else:
            kept.append(block)
    return kept


def read_rotated(
    read: Callable[..., OcrResult],
    image,
    *,
    rotations: Sequence[int],
    merge_iou: Optional[float] = DEFAULT_MERGE_IOU,
    **kwargs,
) -> OcrResult:
    """Read ``image`` at each rotation with ``read`` and return one merged result.

    Args:
        read: ``read(image, **kwargs) -> OcrResult`` (e.g. a service handle's
            ``read``).
        image: Any :data:`~ocracy.base.ImageInput`.
        rotations: CCW angles, multiples of 90, e.g. ``(0, 90, 270)``.
        merge_iou: Boxes of the same level overlapping at least this much
            (IoU) are one detection across rotations; ``None`` keeps all.
        **kwargs: Passed to ``read`` unchanged.

    Returns:
        An :class:`OcrResult` whose block boxes are in the original image's
        pixels (after applying the image's EXIF orientation). Each block's
        ``meta["rotation"]`` is the angle it was read at. ``text`` is the
        surviving blocks' text joined by newlines (plus the text of any run
        whose backend reports no blocks); a run's own text layout and meta are
        under ``meta["runs"][angle]``, and ``raw`` maps each angle to its raw
        output. Rotations that reduce to ``(0,)`` return the backend's result
        as it came.
    """
    angles = normalize_rotations(rotations)
    if merge_iou is not None and not 0 < merge_iou <= 1:
        raise ValueError(f"merge_iou must be in (0, 1] or None, got {merge_iou!r}")
    if angles == (0,):
        return read(image, **kwargs)
    from PIL import ImageOps

    from ocracy.util import to_pil

    # One upright frame for every run (a phone photo's EXIF orientation applied),
    # so the boxes of all runs, and the width/height used to map them, agree.
    original = ImageOps.exif_transpose(to_pil(image))
    width, height = original.size

    blocks: list = []
    runs: dict = {}
    raws: dict = {}
    backend = ""
    loose_text: list = []  # text of runs whose backend reported no blocks
    for angle in angles:
        source = original if angle == 0 else original.rotate(angle, expand=True)
        result = read(source, **kwargs)
        backend = backend or result.backend
        raws[angle] = result.raw
        runs[angle] = {"text": result.text, "meta": result.meta}
        if not result.blocks and result.text.strip():
            loose_text.append(result.text)
        for block in result.blocks:
            meta = {**block.meta, "rotation": angle}
            bbox = block.bbox
            if bbox is not None and angle != 0:
                bbox = map_bbox_to_original(bbox, angle, width=width, height=height)
            blocks.append(replace(block, bbox=bbox, meta=meta))

    if merge_iou is not None:
        blocks = merge_duplicates(blocks, merge_iou=merge_iou)
    text = "\n".join([*(b.text for b in blocks), *loose_text])
    return OcrResult.from_blocks(
        blocks,
        backend=backend,
        raw=raws,
        text=text,
        rotations=list(angles),
        runs=runs,
    )
