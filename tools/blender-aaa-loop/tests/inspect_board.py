# rust-exception: platform Blender bpy probe that measures a hero_preview compare board against its inputs
"""Print one `BOARD_JSON {...}` line describing a compare board.

    blender -b --factory-startup --python-exit-code 1 -P inspect_board.py -- <board.jpg> <ref.jpg> <preview_1p.png> <w> <h> <hdr>

Board layout, top-down: header 1 | reference (w x h) | header 2 | live render (w x h).
Blender image rows run bottom-up, so the live render is rows [0, h) and the reference rows [h + hdr, 2h + hdr).
`*_mad` values are mean absolute differences on 0..1 RGB, after scaling the input to (w, h).
"""
import json
import sys

import bpy
import numpy as np


def _rgba(path, w=None, h=None):
    img = bpy.data.images.load(path, check_existing=False)
    try:
        if w is not None and tuple(img.size) != (w, h):
            img.scale(w, h)
        iw, ih = img.size
        buf = np.empty(iw * ih * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        return buf.reshape(ih, iw, 4), iw, ih
    finally:
        bpy.data.images.remove(img)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    board_p, ref_p, live_p = argv[0], argv[1], argv[2]
    w, h, hdr = int(argv[3]), int(argv[4]), int(argv[5])

    board, bw, bh = _rgba(board_p)
    ref, _, _ = _rgba(ref_p, w, h)
    live, _, _ = _rgba(live_p, w, h)

    out = {"w": bw, "h": bh}
    if (bw, bh) == (w, 2 * (h + hdr)):
        rgb = board[:, :, :3]
        live_region = rgb[0:h]
        ref_region = rgb[h + hdr:2 * h + hdr]
        top_header = rgb[2 * h + hdr:]
        out["ref_mad"] = float(np.abs(ref_region - ref[:, :, :3]).mean())
        out["live_mad"] = float(np.abs(live_region - live[:, :, :3]).mean())
        out["swap_mad"] = float(np.abs(ref_region - live[:, :, :3]).mean())
        # Yellow header text (250, 204, 21) shows up as bright red+green pixels in header 1.
        out["header_text_px"] = int(((top_header[:, :, 0] > 0.5) & (top_header[:, :, 1] > 0.4)).sum())
    print("BOARD_JSON " + json.dumps(out), flush=True)


main()
