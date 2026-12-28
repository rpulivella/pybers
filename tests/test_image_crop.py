# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
An image's crop, read as `object-view-box`, and changed as Numbers changes it.

In `35-image`, `#933602` is the 600 by 400 image at the sheet's corner with no mask,
`#939464` is cropped at its own corner and `#938794` from inside its edges. Each
measurement beside it is one of those changed in Numbers.
"""

import shutil
from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath, runCommand
from pybers import DrawableStyle, DrawableViewBox
from pybers._generated import TSDArchives_pb2 as tsd
from pybers._persistence import readPackage
from pybers._persistence.index import ArchiveIndex

images = "35-image"
uncropped, cornerCrop, insideCrop = "#933602", "#939464", "#938794"


def readImage(path: Path, identifier: str) -> pybers.DrawableImage:
    found = pybers.open(path).sheet().drawable(identifier)
    assert isinstance(found, pybers.DrawableImage)
    return found


def readStored(path: Path, identifier: str, mask: bool = True) -> list[float]:
    """Return every number of an image's frame and original size, and its mask's."""
    index = ArchiveIndex(readPackage(path))
    image = index.identifierResolve(int(identifier[1:]), tsd.ImageArchive)
    geometry = image.super.geometry
    stored = [
        geometry.position.x, geometry.position.y, geometry.size.width,
        geometry.size.height, geometry.angle, image.originalSize.width,
        image.originalSize.height,
    ]
    if mask and image.HasField("mask"):
        held = index.resolve(image.mask, tsd.MaskArchive)
        frame, source = held.super.geometry, held.pathsource.bezier_path_source
        stored += [
            frame.position.x, frame.position.y, frame.size.width, frame.size.height,
            source.naturalSize.width, source.naturalSize.height,
            *(each for element in source.path.elements for point in element.points
              for each in (point.x, point.y)),
        ]
    return stored


def testACroppedImageReadsItsCropInItsOwnPoints() -> None:
    style = readImage(findDocumentPath(images), insideCrop).drawableStyle
    assert pybers.formatDrawableStyle(style).startswith(
        "left: 141.61719pt; top: 1085.7384pt; width: 293.34375pt; height: 294.7578pt; "
        "object-view-box: xywh(94.61719pt 96.88281pt 293.34375pt 294.7578pt); "
        "natural-width: 800pt; natural-height: 500pt"
    )


@pytest.mark.parametrize("identifier", [uncropped, "#933694"])
def testAnImageShowingItsWholeFrameReadsAsUncropped(identifier: str) -> None:
    style = readImage(findDocumentPath(images), identifier).drawableStyle
    assert style.objectViewBox is pybers.INITIAL


def testAShapeMaskReadsTheBoxAroundItsShape() -> None:
    oval = readImage(findDocumentPath("35h-image-masked-oval"), uncropped)
    third = Decimal(1) / 3
    assert oval.drawableStyle.objectViewBox == DrawableViewBox(
        333 + third, 183 + third, 133 + third, 133 + third
    )


def buildCrop(measurement: str) -> DrawableStyle:
    """Return the crop Numbers gave `#933602` in a measurement."""
    style = readImage(findDocumentPath(measurement), uncropped).drawableStyle
    return DrawableStyle(objectViewBox=style.objectViewBox)


@pytest.mark.parametrize(("measurement", "identifier", "style"), [
    ("35e-cropped-image-resized", cornerCrop,
     DrawableStyle(width=400)),
    ("35i-offset-crop-resized", insideCrop,
     DrawableStyle(width=400)),
    ("35f-image-cropped", uncropped, buildCrop("35f-image-cropped")),
    ("35g-image-uncropped", cornerCrop, DrawableStyle(objectViewBox=pybers.INITIAL)),
])
def testAnImageCroppedUncroppedOrResizedStoresWhatNumbersStores(
    measurement: str, identifier: str, style: DrawableStyle, tmp_path: Path
) -> None:
    document = pybers.open(findDocumentPath(images))
    document.drawableStyleUpdate(f"Sheet 1::{identifier}", style)
    document.save(tmp_path / "cropped.numbers")
    # Numbers' reset makes a new mask, so its path is compared and its identity is not.
    ours = readStored(tmp_path / "cropped.numbers", identifier)
    numbers = readStored(findDocumentPath(measurement), identifier)
    # A float32 step of a place near 1000pt, until PYB-348 computes from stored values.
    assert ours == pytest.approx(numbers, abs=2**-13)


def testANewCropKeepsTheWholeImageWhereItIs(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath(images))
    before = document.sheet().drawable(uncropped).drawableStyle
    document.drawableStyleUpdate(
        f"Sheet 1::{uncropped}", DrawableStyle(objectViewBox=DrawableViewBox(
            Decimal(100), Decimal(50), Decimal(400), Decimal(200),
        ))
    )
    after = document.sheet().drawable(uncropped).drawableStyle
    assert (after.left, after.top, after.width, after.height) == (
        Decimal(75), Decimal("37.5"), Decimal(300), Decimal(150)
    )
    assert before.left == 0


def testANaturalSizeGivenAsItStandsChangesNothing() -> None:
    document = pybers.open(findDocumentPath(images))
    changes = document.drawableStyleUpdate(
        f"Sheet 1::{uncropped}", DrawableStyle(naturalWidth=800, naturalHeight=500)
    )
    assert not changes.changed


def testANewNaturalSizeIsRejected() -> None:
    document = pybers.open(findDocumentPath(images))
    with pytest.raises(pybers.WriteError) as caught:
        document.drawableStyleUpdate(
            f"Sheet 1::{uncropped}", DrawableStyle(naturalWidth=400)
        )
    assert str(caught.value) == "`natural-width` is read-only. Nothing was written."


def testAViewBoxOfNoWidthIsRejected() -> None:
    document = pybers.open(findDocumentPath(images))
    with pytest.raises(pybers.WriteError) as caught:
        document.drawableStyleUpdate(
            f"Sheet 1::{uncropped}", DrawableStyle(objectViewBox=DrawableViewBox(
                Decimal(0), Decimal(0), Decimal(0), Decimal(10),
            ))
        )
    assert str(caught.value) == (
        "A view box's width must be greater than 0. Provide a width greater than 0pt. "
        "Nothing was written."
    )


def testIncompleteCropTextIsRejected() -> None:
    with pytest.raises(pybers.DrawableStyleError) as caught:
        pybers.parseDrawableStyle("object-view-box: xywh(1pt 2pt)")
    assert str(caught.value) == (
        "The object-view-box 'xywh(1pt 2pt)' is incomplete. Write it as "
        "`xywh(10pt 20pt 300pt 200pt)`, or `none` to uncrop."
    )


def testTheCommandUncropsAnImage(tmp_path: Path) -> None:
    path = Path(shutil.copyfile(findDocumentPath(images), tmp_path / "i.numbers"))
    result = runCommand(
        "update", path, f"Sheet 1::{cornerCrop}", "--drawable-style",
        "object-view-box: none",
    )
    assert result.exit_code == 0, result.output
    assert readStored(path, cornerCrop) == readStored(
        findDocumentPath("35g-image-uncropped"), cornerCrop
    )
