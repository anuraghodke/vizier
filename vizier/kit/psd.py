"""Write frames as a layered PSD, one layer per frame, that Procreate opens as an animation."""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms


def _profile_transform(icc: bytes | None):
    """sRGB -> the given profile, or None when there is nothing to convert to."""
    if not icc:
        return None
    target = ImageCms.ImageCmsProfile(io.BytesIO(icc))
    return ImageCms.buildTransform(ImageCms.createProfile("sRGB"), target, "RGB", "RGB", renderingIntent=1)


def _convert(image: Image.Image, transform) -> Image.Image:
    if transform is None:
        return image
    out = ImageCms.applyTransform(image.convert("RGB"), transform)
    out.putalpha(image.getchannel("A"))
    return out


def write_psd(frames, out: str | Path, background=None, match: str | Path | None = None, name: str = "Frame") -> str:
    """One layer per frame, first frame lowest, above an optional flat `background` (sRGB color) layer.

    `match` is the artist's own PSD: its color profile and resolution are copied, and the frames, which are
    sRGB, are converted to that profile. Copying the profile without converting would shift every color.
    """
    from psd_tools import PSDImage
    from psd_tools.constants import Resource

    images = []
    for path in frames:
        if not Path(path).is_file():
            raise FileNotFoundError(f"no such file: {path}")
    with Image.open(frames[0]) as first:
        size = first.size
    for path in frames:
        with Image.open(path) as im:
            if im.size != size:
                raise ValueError(f"{path} is {im.size[0]}x{im.size[1]}, but the first frame is {size[0]}x{size[1]}")

    # RGBA, not RGB: in an RGB document psd-tools stores transparency as a layer mask instead of real alpha.
    psd = PSDImage.new("RGBA", size)
    icc = None
    if match is not None:
        if not Path(match).is_file():
            raise FileNotFoundError(f"no such file: {match}")
        source = PSDImage.open(match)
        for key in (Resource.ICC_PROFILE, Resource.RESOLUTION_INFO):
            if key in source.image_resources:
                psd.image_resources[key] = source.image_resources[key]
        icc = source.image_resources.get_data(Resource.ICC_PROFILE)
    transform = _profile_transform(icc)

    if background is not None:
        psd.create_pixel_layer(_convert(Image.new("RGBA", size, (*background, 255)), transform), name="Background")
    digits = max(2, len(str(len(frames))))
    for i, path in enumerate(frames, 1):
        with Image.open(path) as im:
            image = _convert(im.convert("RGBA"), transform)
        box = image.getbbox() or (0, 0, 1, 1)  # an empty frame still needs a layer to hold its place
        images.append((np.array(image.crop(box)), box))
        psd.create_pixel_layer(image.crop(box), name=f"{name} {i:0{digits}d}", top=box[1], left=box[0])
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    psd.save(out)

    _verify(out, images, skip=background is not None)
    profile = "sRGB, untagged" if transform is None else ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(icc))).strip()
    return (
        f"{out}\n  {len(frames)} frame layers{' above a Background layer' if background is not None else ''}, "
        f"{size[0]}x{size[1]}, color profile: {profile}\n  read back and compared: every layer matches\n"
        "  Procreate: Import, then Actions > Canvas > Animation Assist; every layer becomes a frame"
        + (", and the first one can be set as Background" if background is not None else "")
    )


def _verify(path, images, skip: bool) -> None:
    """Read the file back and compare raw pixels."""
    from psd_tools import PSDImage

    layers = list(PSDImage.open(path))[1 if skip else 0 :]
    for (want, box), layer in zip(images, layers, strict=True):
        got = np.array(layer.topil(apply_icc=False).convert("RGBA"))
        drawn = want[..., 3] > 0
        if layer.bbox != box or layer.has_mask() or (got[..., 3] != want[..., 3]).any() or (got[drawn] != want[drawn]).any():
            raise ValueError(f"{path}: layer {layer.name!r} did not survive the round trip")
