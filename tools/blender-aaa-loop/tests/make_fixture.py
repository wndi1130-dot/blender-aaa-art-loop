# rust-exception: platform Blender bpy fixture builder for the hero_preview.py regression tests
"""Build a tiny scene .blend and a gradient reference JPEG for hero_preview.py tests.

    blender -b --factory-startup --python-exit-code 1 -P make_fixture.py -- <blend_out> <ref_out> <w> <h> [--no-camera]

The factory-startup scene already holds a camera, a cube and a light. The camera is renamed CAM_EYE,
or removed with --no-camera (to drive the tool's "no camera" failure path).
"""
import sys

import bpy


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    blend_out, ref_out, w, h = argv[0], argv[1], int(argv[2]), int(argv[3])
    no_camera = "--no-camera" in argv[4:]

    sc = bpy.context.scene
    cams = [o for o in sc.objects if o.type == "CAMERA"]
    if not cams:
        raise RuntimeError("factory scene has no camera")
    if no_camera:
        for cam in cams:
            bpy.data.objects.remove(cam, do_unlink=True)
        sc.camera = None
    else:
        cams[0].name = "CAM_EYE"
        sc.camera = cams[0]

    img = bpy.data.images.new("fixture_ref", w, h, alpha=False)
    px = []
    for y in range(h):
        for x in range(w):
            px.extend((x / max(1, w - 1), y / max(1, h - 1), 0.25, 1.0))
    img.pixels.foreach_set(px)
    img.filepath_raw = ref_out
    img.file_format = "JPEG"
    img.save()

    bpy.ops.wm.save_as_mainfile(filepath=blend_out)
    print("FIXTURE_OK", flush=True)


main()
