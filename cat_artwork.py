"""Pose editable cat vectors and render them for the existing image surfaces."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image
import resvg_py

from cat_accessories import ACCESSORY_BY_ID, ACCESSORY_SLOTS, normalize_accessory
from cat_animation import SQUASH, FrameState
from cat_settings import CAT_VARIANTS


POSE_NAMES = ("idle", "tap-left", "tap-right", "excited")
BASE_SIZE = 120
ET.register_namespace("", "http://www.w3.org/2000/svg")
SVG = "{http://www.w3.org/2000/svg}"
EYE_SHAPES = {
    "blink": ("M37.8 62.5 Q42 65.5 46.2 62.5", "M73.8 62.5 Q78 65.5 82.2 62.5"),
    "oops": ("M38 58.5 L45 62 L38 65.5", "M82 58.5 L75 62 L82 65.5"),
}
SWEAT_DROP = "M97 38 Q101.5 45 97 48.5 Q92.5 45 97 38 Z"
# Overlay room around the cat, in artwork units: left, top, right, bottom.
MARGIN_UNITS = (36, 30, 36, 0)


@dataclass(frozen=True)
class OverlayGeometry:
    width: int
    height: int
    left: int
    top: int
    view_box: tuple[float, float, float, float]


def overlay_geometry(size: int, scale: int = 1) -> OverlayGeometry:
    """Whole-pixel margins, so the cat's own pixels match the plain frame.

    ``size`` is the cat in points; the result is in pixels at ``scale``
    (2 on Retina), always exactly ``scale`` times the point geometry so a
    backing-resolution picture fills the window without resampling.
    """
    if size < 1 or scale < 1:
        raise ValueError("Cat render size must be positive")
    left = round(size * MARGIN_UNITS[0] / BASE_SIZE) * scale
    top = round(size * MARGIN_UNITS[1] / BASE_SIZE) * scale
    cat = size * scale
    width = cat + 2 * left
    height = cat + top
    unit = BASE_SIZE / cat
    return OverlayGeometry(
        width, height, left, top,
        (-left * unit, -top * unit, width * unit, height * unit),
    )


def _accessory_id(value: object, slot: str) -> str:
    if value is None or value == "none":
        return "none"
    normalized = normalize_accessory(value, slot)
    if normalized == "none":
        raise ValueError(f"Unknown {slot} accessory: {value!r}")
    return normalized


def _add_accessory(root: ET.Element, source: Path, accessory_id: str, slot: str) -> None:
    if accessory_id == "none":
        return
    accessory_path = source.parent.parent / "accessories" / f"{accessory_id}.svg"
    accessory = ET.fromstring(accessory_path.read_text(encoding="utf-8"))
    layer = ET.Element("{http://www.w3.org/2000/svg}g", {"id": f"accessory-{slot}"})
    for child in accessory:
        if child.tag.rsplit("}", 1)[-1] not in {"title", "desc"}:
            layer.append(child)
    fitted_parts = [part for part in layer.iter() if part.get("data-clip-to-body") == "true"]
    front_layer = None
    front_groups = [
        (parent, child)
        for parent in layer.iter()
        for child in list(parent)
        if child.get("data-render-layer") == "front"
    ]
    if front_groups:
        front_layer = ET.Element("{http://www.w3.org/2000/svg}g", {"id": f"accessory-{slot}-front"})
        for parent, child in front_groups:
            parent.remove(child)
            front_layer.append(child)
    if fitted_parts:
        outline = root.find(".//*[@id='outline']")
        if outline is None or not outline.get("d"):
            raise ValueError("Cat artwork has no body outline for fitted accessories")
        # Clip only the marked band, so pendants can still hang below the body.
        # The cat's outer stroke remains visible around the fitted material.
        clip_id = f"accessory-{slot}-body-clip"
        definitions = ET.SubElement(layer, "{http://www.w3.org/2000/svg}defs")
        clip = ET.SubElement(definitions, "{http://www.w3.org/2000/svg}clipPath", {
            "id": clip_id, "clipPathUnits": "userSpaceOnUse",
        })
        ET.SubElement(clip, "{http://www.w3.org/2000/svg}path", {
            "d": outline.get("d"), "fill": "black", "stroke": "none",
        })
        for part in fitted_parts:
            part.set("clip-path", f"url(#{clip_id})")
    if slot == "back":
        root.insert(0, layer)
    elif slot in ("body", "neck"):
        # The cats share a body/head/paw structure; outfits and neckwear must
        # sit behind the animated paws without being hidden by the continuous
        # body. Outfits go in first, so neckwear lands on top of them.
        for parent in root.iter():
            for index, child in enumerate(parent):
                if child.get("id") == "paw-left":
                    parent.insert(index, layer)
                    return
        raise ValueError(f"Cat artwork has no paw layer for {slot} accessories")
    else:
        root.append(layer)
    if front_layer is not None:
        for parent in root.iter():
            for index, child in enumerate(parent):
                if child.get("id") == "paw-left":
                    parent.insert(index, front_layer)
                    return
        raise ValueError("Cat artwork has no paw layer for foreground accessories")


@lru_cache(maxsize=32)
def _effect_frames(path: Path) -> dict[str, ET.Element]:
    root = ET.fromstring(path.read_text(encoding="utf-8"))
    return {
        element.get("id"): element
        for element in root.iter()
        if (element.get("id") or "").startswith("frame-")
    }


def _burst_svg(source: Path, state: FrameState, geometry: OverlayGeometry) -> str:
    """One burst frame on the margin canvas, above the cat.

    Effects are drawn for the right-hand side; the left side mirrors them
    about the cat's centre line. Below the caret, nothing may rise above the
    cat's own box, so the frame is clipped to it.
    """
    path = source.parent.parent / "effects" / f"{state.burst}.svg"
    frame = _effect_frames(path).get(f"frame-{state.burst_frame}")
    if frame is None:
        raise ValueError(f"{path.name} has no frame-{state.burst_frame}")
    root = ET.Element(f"{SVG}svg", {
        "viewBox": " ".join(f"{value:.6f}" for value in geometry.view_box),
        "width": str(geometry.width),
        "height": str(geometry.height),
    })
    layer = ET.SubElement(root, f"{SVG}g", {"id": "burst"})
    if state.below:
        definitions = ET.SubElement(root, f"{SVG}defs")
        clip = ET.SubElement(definitions, f"{SVG}clipPath", {
            "id": "burst-below", "clipPathUnits": "userSpaceOnUse",
        })
        ET.SubElement(clip, f"{SVG}rect", {"x": "-60", "y": "0", "width": "240", "height": "200"})
        layer.set("clip-path", "url(#burst-below)")
    target = layer
    if state.side == "left":
        target = ET.SubElement(layer, f"{SVG}g", {"transform": "translate(120 0) scale(-1 1)"})
    target.append(frame)
    return ET.tostring(root, encoding="unicode")


def _with_headroom(svg: str, size: int, top: int) -> str:
    """Extend the canvas upward by ``top`` pixels at an intrinsic pixel size."""
    root = ET.fromstring(svg)
    unit = BASE_SIZE / size
    root.set("viewBox", f"0 {-top * unit:.6f} {BASE_SIZE} {(size + top) * unit:.6f}")
    # Intrinsic size: resvg would otherwise re-derive one side from the aspect
    # ratio and could round it a pixel away.
    root.set("width", str(size))
    root.set("height", str(size + top))
    return ET.tostring(root, encoding="unicode")


def frame_source_path(assets_root: Path, variant: str, name: str) -> Path:
    if variant not in CAT_VARIANTS:
        raise ValueError(f"Unknown cat: {variant}")
    return assets_root / "vector-cats" / f"{variant}.svg"


def posed_svg(
    source: Path,
    name: str,
    *,
    hat: object = "none",
    glasses: object = "none",
    neck: object = "none",
    body: object = "none",
    back: object = "none",
    ears: object = "none",
    state: FrameState | None = None,
) -> str:
    """Derive a pose from the master without changing the editable source."""
    if name not in POSE_NAMES:
        raise ValueError(f"Unknown cat pose: {name}")
    if state is not None and state.pose != name:
        raise ValueError(f"Frame state pose {state.pose!r} does not match {name!r}")
    hat_id = _accessory_id(hat, "hat")
    glasses_id = _accessory_id(glasses, "glasses")
    neck_id = _accessory_id(neck, "neck")
    body_id = _accessory_id(body, "body")
    back_id = _accessory_id(back, "back")
    ears_id = _accessory_id(ears, "ears")
    root = ET.fromstring(source.read_text(encoding="utf-8"))
    parts = {element.get("id"): element for element in root.iter()}
    for side in ("left", "right"):
        tapping = name in (f"tap-{side}", "excited")
        parts[f"pads-{side}"].set("display", "none" if tapping else "inline")
        if tapping:
            # Compress toward the baseline: the paw drops while the head stays put.
            parts[f"paw-{side}"].set(
                "transform", "translate(0 102) scale(1 0.66) translate(0 -102)"
            )
    mouth_open = name == "excited" or (state is not None and state.mouth_open)
    parts["mouth-idle"].set("display", "none" if mouth_open else "inline")
    parts["mouth-excited"].set("display", "inline" if mouth_open else "none")
    if state is not None and state.eyes in EYE_SHAPES:
        eyes = parts["eyes"]
        for child in list(eyes):
            eyes.remove(child)
        for shape in EYE_SHAPES[state.eyes]:
            ET.SubElement(eyes, f"{SVG}path", {
                "d": shape, "fill": "none", "stroke": "#111111",
                "stroke-width": "2.2", "stroke-linecap": "round", "stroke-linejoin": "round",
            })
    _add_accessory(root, source, back_id, "back")
    _add_accessory(root, source, body_id, "body")
    _add_accessory(root, source, neck_id, "neck")
    _add_accessory(root, source, glasses_id, "glasses")
    _add_accessory(root, source, hat_id, "hat")
    _add_accessory(root, source, ears_id, "ears")
    motion = dict(state.motion) if state is not None else {}
    for slot in ACCESSORY_SLOTS:
        _apply_item_motion(root, slot, motion.get(slot, 0))
    if state is not None:
        _apply_cat_state(root, state)
    return ET.tostring(root, encoding="unicode")


def _apply_item_motion(root: ET.Element, slot: str, frame: int) -> None:
    """Pose an item's moving parts for one motion frame.

    ``data-motion-frames`` lists one SVG transform per frame (the first is
    rest); ``data-motion-visible`` lists the frames an element shows on.
    Frame 0 applies too, so parts shown only mid-motion stay hidden at rest.
    """
    layers = [
        element for element in root.iter()
        if element.get("id") in (f"accessory-{slot}", f"accessory-{slot}-front")
    ]
    for layer in layers:
        for element in layer.iter():
            frames = element.get("data-motion-frames")
            if frames is not None:
                transforms = frames.split(";")
                transform = transforms[frame % len(transforms)].strip()
                if transform:
                    element.set("transform", transform)
            visible = element.get("data-motion-visible")
            if visible is not None:
                shown = {int(value) for value in visible.split()}
                element.set("display", "inline" if frame in shown else "none")


def _apply_cat_state(root: ET.Element, state: FrameState) -> None:
    if state.eyes == "oops":
        ET.SubElement(root, f"{SVG}path", {
            "id": "sweat", "d": SWEAT_DROP, "fill": "#8fd3f4",
            "stroke": "#171717", "stroke-width": "1.4", "stroke-linejoin": "round",
        })
    if state.squash:
        sx, sy = SQUASH[state.squash]
        squash = ET.Element(f"{SVG}g", {
            "id": "cat-squash",
            "transform": f"translate(60 102) scale({sx} {sy}) translate(-60 -102)",
        })
        for child in list(root):
            if child.tag != f"{SVG}defs":
                root.remove(child)
                squash.append(child)
        root.append(squash)


def vector_png(
    source: Path,
    name: str,
    size: int,
    *,
    hat: object = "none",
    glasses: object = "none",
    neck: object = "none",
    body: object = "none",
    back: object = "none",
    ears: object = "none",
    margin: bool = False,
    state: FrameState | None = None,
    scale: int = 1,
) -> bytes:
    """Cache rendered bytes, never mutable Pillow or interpreter-owned Tk images.

    ``scale`` sizes a margin frame's canvas for a backing scale (2 on
    Retina); ``size`` is then the cat in pixels, a multiple of ``scale``.
    """
    if size < 1:
        raise ValueError("Cat render size must be positive")
    if scale < 1 or size % scale:
        raise ValueError("Cat render size must be a whole multiple of the scale")
    worn = {"hat": hat, "glasses": glasses, "neck": neck, "body": body, "back": back, "ears": ears}
    outfit = tuple(_accessory_id(worn[slot], slot) for slot in ACCESSORY_SLOTS)
    if state is not None and state.still:
        if state.pose != name:
            raise ValueError(f"Frame state pose {state.pose!r} does not match {name!r}")
        state = None
    return _cached_vector_png(source, name, size, outfit, margin, state, scale)


# Rendering costs ~10-50 ms; decoding these bytes ~1 ms. Animation needs a
# few hundred pictures, so keep plenty: about 36 MB at most at the largest size.
@lru_cache(maxsize=1024)
def _cached_vector_png(
    source: Path, name: str, size: int, outfit: tuple[str, ...], margin: bool = False,
    state: FrameState | None = None, scale: int = 1,
) -> bytes:
    svg = posed_svg(source, name, **dict(zip(ACCESSORY_SLOTS, outfit)), state=state)
    if not margin:
        return resvg_py.svg_to_bytes(
            svg_string=svg, width=size, height=size, skip_system_fonts=True,
        )
    # The cat gets headroom (squash, flapping wings) by extending its drawing
    # upward only, then is pasted into the margin canvas. Shifting the drawing
    # sideways would make resvg anti-alias clipped markings differently, and
    # the cat must stay pixel-identical to the plain frame.
    geometry = overlay_geometry(size // scale, scale)
    cat = resvg_py.svg_to_bytes(
        svg_string=_with_headroom(svg, size, geometry.top),
        skip_system_fonts=True,
    )
    canvas = Image.new("RGBA", (geometry.width, geometry.height))
    with Image.open(BytesIO(cat)) as image:
        canvas.paste(image.convert("RGBA"), (geometry.left, 0))
    if state is not None and state.burst is not None:
        effect = resvg_py.svg_to_bytes(
            svg_string=_burst_svg(source, state, geometry),
            skip_system_fonts=True,
        )
        with Image.open(BytesIO(effect)) as image:
            canvas.alpha_composite(image.convert("RGBA"))
    output = BytesIO()
    canvas.save(output, format="PNG")
    return output.getvalue()


def load_frame(
    assets_root: Path,
    variant: str,
    name: str,
    size: int,
    *,
    color_key_safe: bool = False,
    hat: object = "none",
    glasses: object = "none",
    neck: object = "none",
    body: object = "none",
    back: object = "none",
    ears: object = "none",
    margin: bool = False,
    state: FrameState | None = None,
) -> Image.Image:
    """Return an independent RGBA frame for a preview or platform surface."""
    source = frame_source_path(assets_root, variant, name)
    with Image.open(
        BytesIO(vector_png(source, name, size, hat=hat, glasses=glasses,
                           neck=neck, body=body, back=back, ears=ears,
                           margin=margin, state=state))
    ) as image:
        frame = image.convert("RGBA")
    if color_key_safe:
        # Windows' transparent-color surface cannot composite partial alpha.
        frame.putalpha(frame.getchannel("A").point(lambda alpha: 255 if alpha >= 128 else 0))
    return frame


_ITEM_MARGIN = 60  # units added on every side so art outside 0-120 isn't clipped
_ITEM_OVERSAMPLE = 4
_ITEM_PADDING = 4


# An outfit alone is a wide band (it is cut to each cat's body when worn),
# so its tile shows it cut to a little shirt instead, with an ink edge.
GARMENT_SHAPE = (
    "M36 79 L46 79 Q60 86 74 79 L84 79 L104 88 L98 101 L88 98 "
    "L88 119 L32 119 L32 98 L22 101 L16 88 Z"
)


def _garment_thumbnail(root: ET.Element) -> None:
    """Cut an outfit's shapes to ``GARMENT_SHAPE`` and outline it."""
    clip_id = "garment-thumbnail-clip"
    garment = ET.Element(f"{SVG}g", {"clip-path": f"url(#{clip_id})"})
    for child in list(root):
        if child.tag.rsplit("}", 1)[-1] not in {"title", "desc", "defs"}:
            root.remove(child)
            garment.append(child)
    definitions = ET.SubElement(root, f"{SVG}defs")
    clip = ET.SubElement(definitions, f"{SVG}clipPath", {"id": clip_id})
    ET.SubElement(clip, f"{SVG}path", {"d": GARMENT_SHAPE})
    root.append(garment)
    ET.SubElement(root, f"{SVG}path", {
        "d": GARMENT_SHAPE, "fill": "none", "stroke": "#1f2433",
        "stroke-width": "2.2", "stroke-linejoin": "round",
    })


@lru_cache(maxsize=128)
def _cached_item_png(source: Path, size: int) -> bytes:
    root = ET.fromstring(source.read_text(encoding="utf-8"))
    item = ACCESSORY_BY_ID.get(source.stem)
    if item is not None and item.slot == "body":
        _garment_thumbnail(root)
    span = BASE_SIZE + 2 * _ITEM_MARGIN
    root.set("viewBox", f"{-_ITEM_MARGIN} {-_ITEM_MARGIN} {span} {span}")
    pixels = size * _ITEM_OVERSAMPLE * span // BASE_SIZE
    root.set("width", str(pixels))
    root.set("height", str(pixels))
    rendered = resvg_py.svg_to_bytes(
        svg_string=ET.tostring(root, encoding="unicode"),
        width=pixels, height=pixels, skip_system_fonts=True,
    )
    with Image.open(BytesIO(rendered)) as image:
        art = image.convert("RGBA")
    box = art.getbbox()
    if box is not None:
        art = art.crop(box)
    inner = max(1, size - _ITEM_PADDING)
    scale = min(inner / art.width, inner / art.height)
    art = art.resize(
        (max(1, round(art.width * scale)), max(1, round(art.height * scale))),
        Image.LANCZOS,
    )
    canvas = Image.new("RGBA", (size, size))
    canvas.paste(art, ((size - art.width) // 2, (size - art.height) // 2))
    output = BytesIO()
    canvas.save(output, format="PNG")
    return output.getvalue()


def item_art(assets_root: Path, item_id: str, size: int) -> Image.Image:
    """Return a size x size RGBA image of one accessory alone: no cat, whole,
    trimmed to its painted bounds, fitted and centred."""
    if item_id not in ACCESSORY_BY_ID:
        raise ValueError(f"unknown accessory: {item_id!r}")
    source = Path(assets_root) / "accessories" / f"{item_id}.svg"
    with Image.open(BytesIO(_cached_item_png(source, size))) as image:
        return image.convert("RGBA")
