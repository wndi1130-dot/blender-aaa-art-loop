# rust-exception: existing hero_preview.py is a Blender (bpy) platform script; its regression tests stay Python and drive the real blender.exe
"""Regression tests for hero_preview.py: compare-board freshness and failure exit codes.

    python -m unittest discover -s tools/blender-aaa-loop/tests -v

Unit tests import the tool as a plain module (no bpy; numpy needed for the board layout test).
Integration tests run the real Blender (BLENDER_EXE, default Blender 4.5) through the tool's own GPU
mutex and RAM guard, at 64x36 with 1 sample, inside a temp folder whose name holds Korean and spaces.
HERO_PREVIEW_PATH picks the tool under test (default: ../hero_preview.py).
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.abspath(os.environ.get("HERO_PREVIEW_PATH") or os.path.join(HERE, "..", "hero_preview.py"))
BLENDER = os.environ.get("BLENDER_EXE") or r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe"
W, H, HDR = 64, 36, 28
EXIT_FAILED, EXIT_COMPARE_FAILED = 1, 3
OLD_BOARD = b"OLD-BOARD-FROM-A-PREVIOUS-RUN"
OLDER_BOARD = b"OLDER-BOARD-TWO-RUNS-AGO"
RUN_TIMEOUT_SEC = 900  # the tool may wait up to 600 s for the shared GPU lock
BOARD, PREV_BOARD = "compare_side_by_side.jpg", "compare_side_by_side.prev.jpg"
PREVIEWS = ("preview_1p.png", "preview_34.png")


def load_tool_module():
    spec = importlib.util.spec_from_file_location("hero_preview_under_test", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def jpeg_size(path):
    """(width, height) from a JPEG SOF header, or None when the file is not a JPEG."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0x01, 0xFF) or 0xD0 <= marker <= 0xD7:
            i += 1 if marker == 0xFF else 2
            continue
        if marker in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return None


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def write_bytes(path, data):
    with open(path, "wb") as f:
        f.write(data)


def run_blender(args, timeout=RUN_TIMEOUT_SEC):
    proc = subprocess.run([BLENDER] + args, capture_output=True, timeout=timeout)
    out = (proc.stdout + proc.stderr).decode("utf-8", errors="replace")
    return proc.returncode, out


class UnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_tool_module()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="hero_preview_unit_", ignore_cleanup_errors=True)
        self.dir = os.path.join(self._tmp.name, "조종석 시험 out")
        os.makedirs(self.dir)

    def tearDown(self):
        self._tmp.cleanup()

    def test_prev_name_keeps_extension(self):
        self.assertEqual(self.mod.prev_name("compare_side_by_side.jpg"), "compare_side_by_side.prev.jpg")
        self.assertEqual(self.mod.prev_name("preview_1p.png"), "preview_1p.prev.png")

    def test_invalidate_outputs_moves_existing_and_skips_missing(self):
        write_bytes(os.path.join(self.dir, BOARD), OLD_BOARD)
        write_bytes(os.path.join(self.dir, PREV_BOARD), OLDER_BOARD)
        write_bytes(os.path.join(self.dir, "preview_1p.png"), b"P1")
        moved = self.mod.invalidate_outputs(self.dir)
        self.assertEqual(sorted(moved), sorted([BOARD, "preview_1p.png"]))
        self.assertFalse(os.path.exists(os.path.join(self.dir, BOARD)))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "preview_1p.png")))
        self.assertEqual(read_bytes(os.path.join(self.dir, PREV_BOARD)), OLD_BOARD)
        self.assertEqual(read_bytes(os.path.join(self.dir, "preview_1p.prev.png")), b"P1")
        self.assertFalse(os.path.exists(os.path.join(self.dir, "preview_34.prev.png")))
        self.assertEqual(self.mod.invalidate_outputs(self.dir), [])

    def test_outputs_stay_put_until_the_lock_is_held(self):
        """A second run must not move files the lock holder is still writing."""
        write_bytes(os.path.join(self.dir, "preview_1p.png"), b"BUSY")
        seen = {}

        class BusyLock:
            def __init__(lock, out_dir=""):
                lock.out_dir = out_dir

            def __enter__(lock):
                seen["present"] = os.path.exists(os.path.join(lock.out_dir, "preview_1p.png"))
                raise RuntimeError("still waiting")

            def __exit__(lock, *exc):
                return False

        bpy = types.SimpleNamespace(data=types.SimpleNamespace(filepath=""))
        argv = ["blender", "--", "--out", self.dir, "--ref", os.path.join(self.dir, "typo.jpg")]
        with mock.patch.dict(sys.modules, {"bpy": bpy, "mathutils": types.SimpleNamespace(Vector=tuple)}), \
                mock.patch.object(sys, "argv", argv), \
                mock.patch.object(self.mod, "LocalGpuRenderLock", BusyLock), \
                mock.patch.object(self.mod, "apply_local_throttle",
                                  lambda: {"priority": "-", "affinity_cores": "-", "render_threads": 1}):
            with self.assertRaisesRegex(RuntimeError, "still waiting"):
                self.mod.main()
        self.assertTrue(seen["present"])
        self.assertEqual(read_bytes(os.path.join(self.dir, "preview_1p.png")), b"BUSY")

    def test_compose_board_layout_bottom_up(self):
        import numpy as np

        ref = np.full((H, W, 4), 0.2, dtype=np.float32)
        live = np.full((H, W, 4), 0.7, dtype=np.float32)
        bg = (0.1, 0.1, 0.1)
        board = self.mod.compose_board(ref, live, HDR, bg)
        self.assertEqual(board.shape, (2 * (H + HDR), W, 4))
        np.testing.assert_allclose(board[0:H, :, :3], 0.7)
        np.testing.assert_allclose(board[H:H + HDR, :, :3], 0.1)
        np.testing.assert_allclose(board[H + HDR:2 * H + HDR, :, :3], 0.2)
        np.testing.assert_allclose(board[2 * H + HDR:, :, :3], 0.1)
        np.testing.assert_allclose(board[:, :, 3], 1.0)

    def test_compose_board_overlays_header_text_by_alpha(self):
        import numpy as np

        ref = np.zeros((H, W, 4), dtype=np.float32)
        live = np.zeros((H, W, 4), dtype=np.float32)
        top = np.zeros((HDR, W, 4), dtype=np.float32)
        top[5, 7] = (1.0, 0.8, 0.1, 1.0)
        board = self.mod.compose_board(ref, live, HDR, (0.0, 0.0, 0.0), top_header=top)
        np.testing.assert_allclose(board[2 * H + HDR + 5, 7, :3], (1.0, 0.8, 0.1), atol=1e-6)
        self.assertAlmostEqual(float(board[2 * H + HDR:, :, :3].sum()), 1.9, places=5)

    def test_compose_board_rejects_mismatched_inputs(self):
        import numpy as np

        ref = np.zeros((H, W, 4), dtype=np.float32)
        live = np.zeros((H, W + 1, 4), dtype=np.float32)
        with self.assertRaises(self.mod.CompareBoardError):
            self.mod.compose_board(ref, live, HDR, (0.0, 0.0, 0.0))


@unittest.skipUnless(os.path.isfile(BLENDER), f"Blender not found: {BLENDER}")
class BlenderIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="hero_preview_it_", ignore_cleanup_errors=True)
        base = os.path.join(cls._tmp.name, "fixture")
        os.makedirs(base)
        cls.blend = os.path.join(base, "hero.blend")
        cls.blend_nocam = os.path.join(base, "hero_nocam.blend")
        cls.ref = os.path.join(base, "target_ref_1080.jpg")
        fixture = os.path.join(HERE, "make_fixture.py")
        for blend, extra in ((cls.blend, []), (cls.blend_nocam, ["--no-camera"])):
            rc, out = run_blender(
                ["-b", "--factory-startup", "--python-exit-code", "1", "-P", fixture, "--",
                 blend, cls.ref, str(W), str(H)] + extra,
                timeout=300,
            )
            if rc != 0 or "FIXTURE_OK" not in out:
                raise RuntimeError(f"fixture build failed (rc={rc}):\n{out[-2000:]}")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def make_kit(self, blend=None):
        kit = tempfile.mkdtemp(prefix="kit_", dir=self._tmp.name)
        kit = os.path.join(kit, "조종석 시험 kit")
        out = os.path.join(kit, "out")
        os.makedirs(out)
        shutil.copy2(blend or self.blend, os.path.join(out, "hero.blend"))
        shutil.copy2(self.ref, os.path.join(kit, "target_ref_1080.jpg"))
        write_bytes(os.path.join(out, BOARD), OLD_BOARD)
        return kit, out

    def run_tool(self, out, ref, exit_code_flag=True):
        args = ["-b", "--factory-startup"]
        if exit_code_flag:
            args += ["--python-exit-code", "1"]
        args += [os.path.join(out, "hero.blend"), "-P", TOOL, "--", "--mode", "cockpit", "--out", out,
                 "--ref", ref, "--w", str(W), "--h", str(H), "--samples", "1"]
        return run_blender(args)

    def assert_old_board_set_aside(self, out, log):
        self.assertFalse(os.path.exists(os.path.join(out, BOARD)), f"stale board left under live name\n{log[-3000:]}")
        self.assertEqual(read_bytes(os.path.join(out, PREV_BOARD)), OLD_BOARD)

    def assert_no_temp_leftovers(self, out):
        leftovers = [n for n in os.listdir(out) if ".tmp" in n]
        self.assertEqual(leftovers, [])

    def test_success_writes_fresh_board_and_keeps_previous_one(self):
        kit, out = self.make_kit()
        ref = os.path.join(kit, "target_ref_1080.jpg")
        rc, log = self.run_tool(out, ref)
        self.assertEqual(rc, 0, log[-3000:])
        board = os.path.join(out, BOARD)
        self.assertTrue(os.path.isfile(board), log[-3000:])
        self.assertEqual(jpeg_size(board), (W, 2 * (H + HDR)))
        self.assertEqual(read_bytes(os.path.join(out, PREV_BOARD)), OLD_BOARD)
        for name in PREVIEWS:
            self.assertTrue(os.path.isfile(os.path.join(out, name)), name)
        self.assert_no_temp_leftovers(out)

        rc, probe = run_blender(
            ["-b", "--factory-startup", "--python-exit-code", "1", "-P", os.path.join(HERE, "inspect_board.py"), "--",
             board, ref, os.path.join(out, "preview_1p.png"), str(W), str(H), str(HDR)],
            timeout=300,
        )
        self.assertEqual(rc, 0, probe[-2000:])
        line = next(l for l in probe.splitlines() if l.startswith("BOARD_JSON "))
        stats = json.loads(line[len("BOARD_JSON "):])
        self.assertLess(stats["ref_mad"], 0.08, stats)
        self.assertLess(stats["live_mad"], 0.08, stats)
        self.assertGreater(stats["swap_mad"], stats["ref_mad"] + 0.05, stats)
        self.assertGreater(stats["header_text_px"], 0, stats)

    def test_missing_reference_fails_fast_with_exit_3(self):
        kit, out = self.make_kit()
        rc, log = self.run_tool(out, os.path.join(kit, "no_such_ref.jpg"))
        self.assertEqual(rc, EXIT_COMPARE_FAILED, log[-3000:])
        self.assertIn("FAIL", log)
        self.assert_old_board_set_aside(out, log)
        for name in PREVIEWS:
            self.assertFalse(os.path.exists(os.path.join(out, name)), name)

    def test_missing_reference_exit_3_without_python_exit_code_flag(self):
        kit, out = self.make_kit()
        rc, log = self.run_tool(out, os.path.join(kit, "no_such_ref.jpg"), exit_code_flag=False)
        self.assertEqual(rc, EXIT_COMPARE_FAILED, log[-3000:])
        self.assert_old_board_set_aside(out, log)

    def test_unreadable_reference_exit_3_and_no_partial_board(self):
        kit, out = self.make_kit()
        bad = os.path.join(kit, "broken_ref.jpg")
        write_bytes(bad, b"this is not a jpeg" * 64)
        rc, log = self.run_tool(out, bad)
        self.assertEqual(rc, EXIT_COMPARE_FAILED, log[-3000:])
        self.assert_old_board_set_aside(out, log)
        self.assert_no_temp_leftovers(out)

    def test_render_side_failure_exits_nonzero_without_flag(self):
        kit, out = self.make_kit(blend=self.blend_nocam)
        rc, log = self.run_tool(out, os.path.join(kit, "target_ref_1080.jpg"), exit_code_flag=False)
        self.assertEqual(rc, EXIT_FAILED, log[-3000:])
        self.assert_old_board_set_aside(out, log)


if __name__ == "__main__":
    unittest.main()
