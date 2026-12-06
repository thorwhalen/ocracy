# ocracy.rotation

Multi-rotation reading: run any backend on rotated copies, return one result.

Engines such as Apple Vision read text in its upright orientation, so book
spines, labels on the side of a box and rotated scans are mostly missed.
[`read_rotated()`](#ocracy.rotation.read_rotated) runs a backend on each requested rotation of the image,
maps every box back into the *original* image’s pixel frame, and merges
duplicates (the same word read at two rotations) by box overlap. It wraps a
plain `read(image, **kwargs) -> OcrResult` callable, so it works for every
backend; [`ocracy.ocr()`](ocracy.html.md#ocracy.ocr) uses it when called with `rotations=`.

Rotation angles are counter-clockwise degrees, as in PIL’s
`Image.rotate(angle, expand=True)`; only multiples of 90 are supported
(for those, the mapping is exact).

### Module Attributes

| [`SUPPORTED_ROTATIONS`](#ocracy.rotation.SUPPORTED_ROTATIONS)   | Rotations (CCW degrees) with an exact box mapping.                          |
|------------------------------------------------------------------------|-----------------------------------------------------------------------------|
| [`DEFAULT_MERGE_IOU`](#ocracy.rotation.DEFAULT_MERGE_IOU)     | Default box-overlap (IoU) at or above which two blocks count as duplicates. |

### Functions

| [`iou`](#ocracy.rotation.iou)(a, b)                                          | Intersection-over-union of two boxes (0 when disjoint or empty).                |
|-----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`map_bbox_to_original`](#ocracy.rotation.map_bbox_to_original)(bbox, angle, \*, width, ...)  | Map a box of the rotated image back to the original image's pixels.             |
| [`map_point_to_original`](#ocracy.rotation.map_point_to_original)(x, y, angle, \*, width, ...) | Map a pixel point of the image rotated by `angle` back to the original.         |
| [`merge_duplicates`](#ocracy.rotation.merge_duplicates)(blocks, \*[, merge_iou])          | Drop blocks that overlap an already-kept block of the same level.               |
| [`normalize_rotations`](#ocracy.rotation.normalize_rotations)(rotations)                     | Validate `rotations` (an angle or a sequence) as unique ints mod 360, in order. |
| [`read_rotated`](#ocracy.rotation.read_rotated)(read, image, \*, rotations[, ...])    | Read `image` at each rotation with `read` and return one merged result.         |

### ocracy.rotation.DEFAULT_MERGE_IOU *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 0.5*

Default box-overlap (IoU) at or above which two blocks count as duplicates.

### ocracy.rotation.SUPPORTED_ROTATIONS *: [Tuple](https://docs.python.org/3/library/typing.html#typing.Tuple)[[int](https://docs.python.org/3/builtins/functions.html#int), ...]* *= (0, 90, 180, 270)*

Rotations (CCW degrees) with an exact box mapping.

### ocracy.rotation.iou(a, b)

Intersection-over-union of two boxes (0 when disjoint or empty).

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### ocracy.rotation.map_bbox_to_original(bbox, angle, , width, height)

Map a box of the rotated image back to the original image’s pixels.

* **Return type:**
  [`BBox`](ocracy.base.html.md#ocracy.base.BBox)

### ocracy.rotation.map_point_to_original(x, y, angle, , width, height)

Map a pixel point of the image rotated by `angle` back to the original.

`width` and `height` are the *original* image’s size. `angle` is the
CCW rotation applied with `expand=True` (0, 90, 180 or 270).

* **Return type:**
  [`Tuple`](https://docs.python.org/3/library/typing.html#typing.Tuple)[[`float`](https://docs.python.org/3/builtins/functions.html#float), [`float`](https://docs.python.org/3/builtins/functions.html#float)]

### ocracy.rotation.merge_duplicates(blocks, , merge_iou=0.5)

Drop blocks that overlap an already-kept block of the same level.

Of two overlapping blocks the more confident one wins (a missing
confidence loses to a present one; ties keep the earlier block). Blocks
without a box are always kept. Matching is greedy (against the first kept block
that overlaps enough) and by IoU, so a line split differently at two rotations
is not recognised as one detection. `merge_iou` must be in `(0, 1]`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### ocracy.rotation.normalize_rotations(rotations)

Validate `rotations` (an angle or a sequence) as unique ints mod 360, in order.

```pycon
>>> normalize_rotations((0, 360, 90))
(0, 90)
>>> normalize_rotations(270)
(270,)
```

* **Return type:**
  [`Tuple`](https://docs.python.org/3/library/typing.html#typing.Tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### ocracy.rotation.read_rotated(read, image, , rotations, merge_iou=0.5, \*\*kwargs)

Read `image` at each rotation with `read` and return one merged result.

* **Parameters:**
  * **read** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`OcrResult`](ocracy.base.html.md#ocracy.base.OcrResult)]) – `read(image, **kwargs) -> OcrResult` (e.g. a service handle’s
    `read`).
  * **image** – Any `ImageInput`.
  * **rotations** ([`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[`int`](https://docs.python.org/3/builtins/functions.html#int)]) – CCW angles, multiples of 90, e.g. `(0, 90, 270)`.
  * **merge_iou** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]) – Boxes of the same level overlapping at least this much
    (IoU) are one detection across rotations; `None` keeps all.
  * **\*\*kwargs** – Passed to `read` unchanged.
* **Return type:**
  [`OcrResult`](ocracy.base.html.md#ocracy.base.OcrResult)
* **Returns:**
  An `OcrResult` whose block boxes are in the original image’s
  pixels (after applying the image’s EXIF orientation). Each block’s
  `meta["rotation"]` is the angle it was read at. `text` is the
  surviving blocks’ text joined by newlines (plus the text of any run
  whose backend reports no blocks); a run’s own text layout and meta are
  under `meta["runs"][angle]`, and `raw` maps each angle to its raw
  output. Rotations that reduce to `(0,)` return the backend’s result
  as it came.
