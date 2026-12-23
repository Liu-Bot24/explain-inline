"""Embed reviewed local images without redrawing or re-encoding their contents."""

import argparse
import base64
import hashlib
import json
import math
import re
from html import escape
from pathlib import Path

MAX_BYTES = 1_000_000  # Host limit for a conversation fragment.


def mime(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    raise ValueError("Expected a PNG, JPEG or WebP image")


def label(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Each view and image needs a non-empty label")
    return escape(value.strip())


def shot(spec, folder, variant=""):
    if not isinstance(spec, dict) or not isinstance(spec.get("file"), str):
        raise TypeError("Expected an image object with a file name")
    path = (folder / spec["file"]).resolve(strict=True)
    if not path.is_relative_to(folder) or not path.is_file():
        raise ValueError("Images must be local files inside the manifest directory")
    if path.stat().st_size * 4 > MAX_BYTES * 3:
        raise ValueError("Choose a smaller screenshot region")
    data = path.read_bytes()
    marker = ""
    if spec.get("rect") is not None:
        x, y, w, h = spec["rect"]
        if not all(type(v) in (float, int) and math.isfinite(v) for v in (x, y, w, h)):
            raise ValueError("Coordinates must be finite numbers")
        if not (0 <= x < x + w <= 1 + 1e-9 and 0 <= y < y + h <= 1 + 1e-9):
            raise ValueError("The target must be inside the screenshot")
        box = f"left:{x:.6%};top:{y:.6%};width:{w:.6%};height:{h:.6%}"
        marker = f'<span class="guide-mark" style="{box}" aria-hidden="true"></span>'
    src = base64.b64encode(data).decode("ascii")
    return (
        f'<div class="guide-shot {variant}"><img alt="" src="data:{mime(data)};base64,{src}">'
        f"{marker}</div>"
    )


def frames(items, folder):
    if not isinstance(items, list) or not items:
        raise ValueError("Provide at least one image per view")
    parts = []
    for spec in items:
        if not isinstance(spec, dict):
            raise TypeError("Each frame must be an object")
        cap = spec.get("width")
        if cap is None:
            cap = 640
        if type(cap) is not int or cap < 1:
            raise ValueError("Width must be a positive integer")
        small = spec.get("narrow")
        markup = shot(spec, folder, "guide-wide" if small is not None else "")
        if small is not None:
            markup += shot(small, folder, "guide-phone")
        parts.append(
            f'<figure style="--share:{cap};--cap:{cap}px">'
            f"<figcaption>{label(spec['label'])}</figcaption>{markup}</figure>"
        )
    return '<div class="guide-frames">' + "".join(parts) + "</div>"


def build(manifest, output):
    manifest = Path(manifest).resolve(strict=True)
    output = Path(output)
    if not re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*[.]html", output.name):
        raise ValueError("Expected a lowercase hyphenated .html name")
    spec = json.loads(manifest.read_text(encoding="utf-8-sig"))
    assets = Path(__file__).resolve().parents[1] / "assets"
    layout = (assets / "guide.html").read_text(encoding="utf-8")
    script = ""
    if isinstance(spec, list):
        content = frames(spec, manifest.parent)
    else:
        views = spec["views"]
        if not isinstance(views, list) or len(views) < 2:
            raise ValueError(
                "Provide at least two distinct views or use an image array"
            )
        names = [label(view["label"]) for view in views]
        if len(set(names)) != len(names):
            raise ValueError("Each view label must be distinct")
        initial = (
            names.index(label(spec["initial"]))
            if spec.get("initial") is not None
            else 0
        )
        buttons, panels = [], []
        for i, view in enumerate(views):
            pressed = "true" if i == initial else "false"
            buttons.append(
                f'<button class="btn" type="button" aria-pressed="{pressed}">{names[i]}</button>'
            )
            body = frames(view["frames"], manifest.parent)
            panels.append(
                f'<div class="guide-view" aria-hidden="{str(i != initial).lower()}">{body}</div>'
            )
        content = (
            f'<div class="viz-controls" role="group" aria-label="选择视图" data-start="{initial}">'
            + "".join(buttons)
            + '</div><div class="guide-stack" aria-live="polite">'
            + "".join(panels)
            + "</div>"
        )
        script = (assets / "switch.html").read_text(encoding="utf-8")
    key = hashlib.sha256(content.encode()).hexdigest()[:12]
    fragment = (layout + script).replace("__KEY__", key).replace("__FRAMES__", content)
    if len(fragment.encode()) >= MAX_BYTES:
        raise ValueError(
            "The combined fragment exceeds the host limit. Use smaller regions"
        )
    with output.open("x", encoding="utf-8", newline="\n") as dest:
        dest.write(fragment)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        build(args.manifest, args.output)
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as error:
        parser.error(str(error))
    print(args.output.resolve().as_posix())


if __name__ == "__main__":
    main()
