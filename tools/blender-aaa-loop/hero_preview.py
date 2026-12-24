# rust-exception: Blender 4.5 platform bpy AAA Art-First Visual Loop Previewer (Cockpit + Exterior)
# Shared canonical location: tools/blender-aaa-loop/hero_preview.py
# Usage:
#   blender.exe -b --factory-startup --python-exit-code 1 out/hero.blend -P hero_preview.py -- \
#       [--mode cockpit|exterior] [--ref target_ref_1080.jpg] [--out out] [--w 960] [--h 540] [--samples 32]
import argparse
import atexit
import ctypes
import gc
import hashlib
import json
import os
import signal
import sys
import threading
import time
import traceback
import uuid

if sys.platform == "win32":
    from ctypes import wintypes
else:
    wintypes = None

_CANONICAL_MUTEX_NAME = "Local\\AgyBlenderGpuRenderLock"
_BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
_IDLE_PRIORITY_CLASS = 0x00000040
_WAIT_OBJECT_0 = 0x00000000
_WAIT_ABANDONED = 0x00000080
_WAIT_TIMEOUT = 0x00000102
_ERROR_ACCESS_DENIED = 5
_ERROR_NOT_OWNER = 288
_MUTEX_SYNC_MODIFY = 0x00100001  # SYNCHRONIZE | MUTEX_MODIFY_STATE
# Session-local mutex DACL: full access for SYSTEM/Admins/Authenticated Users,
# least-privilege SYNCHRONIZE|MUTEX_MODIFY_STATE for Restricted Code (Codex sandbox) & AppContainers.
_LOCK_SDDL = (
    "D:(A;;0x001F0001;;;SY)(A;;0x001F0001;;;BA)(A;;0x001F0001;;;AU)"
    "(A;;0x00100001;;;RC)(A;;0x00100001;;;AC)"
)


def _env_bool(name, default=False):
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name, default, lo, hi):
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        val = int(raw.strip())
    except ValueError:
        return default
    return max(lo, min(hi, val))


def _load_win32_apis():
    if sys.platform != "win32":
        return None, None
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

    handle_t = ctypes.c_void_p
    dword_ptr_t = ctypes.c_size_t

    class _SECURITY_ATTRIBUTES(ctypes.Structure):
        _fields_ = [
            ("nLength", wintypes.DWORD),
            ("lpSecurityDescriptor", ctypes.c_void_p),
            ("bInheritHandle", wintypes.BOOL),
        ]

    class _MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", wintypes.DWORD),
            ("dwMemoryLoad", wintypes.DWORD),
            ("ullTotalPhys", ctypes.c_uint64),
            ("ullAvailPhys", ctypes.c_uint64),
            ("ullTotalPageFile", ctypes.c_uint64),
            ("ullAvailPageFile", ctypes.c_uint64),
            ("ullTotalVirtual", ctypes.c_uint64),
            ("ullAvailVirtual", ctypes.c_uint64),
            ("ullAvailExtendedVirtual", ctypes.c_uint64),
        ]

    kernel32.GetCurrentProcess.argtypes = []
    kernel32.GetCurrentProcess.restype = handle_t
    kernel32.SetPriorityClass.argtypes = [handle_t, wintypes.DWORD]
    kernel32.SetPriorityClass.restype = wintypes.BOOL
    kernel32.GetProcessAffinityMask.argtypes = [
        handle_t,
        ctypes.POINTER(dword_ptr_t),
        ctypes.POINTER(dword_ptr_t),
    ]
    kernel32.GetProcessAffinityMask.restype = wintypes.BOOL
    kernel32.SetProcessAffinityMask.argtypes = [handle_t, dword_ptr_t]
    kernel32.SetProcessAffinityMask.restype = wintypes.BOOL
    kernel32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MEMORYSTATUSEX)]
    kernel32.GlobalMemoryStatusEx.restype = wintypes.BOOL
    kernel32.CreateMutexExW.argtypes = [
        ctypes.POINTER(_SECURITY_ATTRIBUTES),
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
    ]
    kernel32.CreateMutexExW.restype = handle_t
    kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.OpenMutexW.restype = handle_t
    kernel32.WaitForSingleObject.argtypes = [handle_t, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.ReleaseMutex.argtypes = [handle_t]
    kernel32.ReleaseMutex.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [handle_t]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = wintypes.BOOL

    return (kernel32, advapi32), (_SECURITY_ATTRIBUTES, _MEMORYSTATUSEX)


def get_available_ram_mb():
    """Return physical available RAM in MiB on Windows, or None if unavailable."""
    if sys.platform != "win32":
        return None
    (kernel32, _), (_, mem_cls) = _load_win32_apis()
    ms = mem_cls()
    ms.dwLength = ctypes.sizeof(mem_cls)
    if not kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
        return None
    return int(ms.ullAvailPhys // (1024 * 1024))


def apply_local_throttle():
    """Lower Blender priority and reserve lower logical CPUs (P-cores on Intel hybrid) for DWM/UI."""
    cpu_total = os.cpu_count() or 4
    requested_threads = _env_int("BLENDER_RENDER_THREADS", min(6, max(2, cpu_total // 2)), 1, cpu_total)
    info = {
        "priority": "unchanged",
        "affinity_cores": None,
        "render_threads": requested_threads,
    }
    if sys.platform != "win32" or _env_bool("BLENDER_LOCAL_UNTHROTTLED", False):
        return info

    (kernel32, _), _ = _load_win32_apis()
    proc = kernel32.GetCurrentProcess()

    prio_mode = os.environ.get("BLENDER_PRIORITY", "below_normal").strip().lower()
    prio_val = _IDLE_PRIORITY_CLASS if prio_mode == "idle" else _BELOW_NORMAL_PRIORITY_CLASS
    if kernel32.SetPriorityClass(proc, prio_val):
        info["priority"] = "idle" if prio_val == _IDLE_PRIORITY_CLASS else "below_normal"

    proc_mask = ctypes.c_size_t(0)
    sys_mask = ctypes.c_size_t(0)
    if kernel32.GetProcessAffinityMask(proc, ctypes.byref(proc_mask), ctypes.byref(sys_mask)):
        bits = [i for i in range(64) if (proc_mask.value >> i) & 1]
        n = len(bits)
        if n >= 6:
            reserve = 4 if n >= 12 else 2
            max_cores = _env_int("BLENDER_AFFINITY_MAX_CORES", 8, 2, n)
            chosen = bits[reserve : reserve + max_cores]
            if not chosen:
                chosen = bits[-max(2, n // 2) :]
            new_mask = 0
            for b in chosen:
                new_mask |= 1 << b
            if new_mask and kernel32.SetProcessAffinityMask(proc, ctypes.c_size_t(new_mask)):
                info["affinity_cores"] = len(chosen)
                # Ensure render threads never exceed the final affinity core count.
                if "BLENDER_RENDER_THREADS" not in os.environ:
                    info["render_threads"] = min(6, max(2, len(chosen)))
                else:
                    info["render_threads"] = min(requested_threads, len(chosen))
    return info


def _positive_int(value):
    try:
        iv = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {value!r}") from exc
    if iv <= 0:
        raise argparse.ArgumentTypeError(f"must be > 0, got {iv}")
    return iv


def parse_cli_args(argv):
    parser = argparse.ArgumentParser(prog="hero_preview.py", add_help=False)
    parser.add_argument("--mode", choices=("cockpit", "exterior"), default="cockpit")
    parser.add_argument("--out", default=None)
    parser.add_argument("--ref", default=None)
    parser.add_argument("--w", type=_positive_int, default=960)
    parser.add_argument("--h", type=_positive_int, default=540)
    parser.add_argument("--samples", type=_positive_int, default=32)
    return parser.parse_args(argv)


def _default_meta_path_for_mutex(mutex_name):
    lock_dir = os.path.join(os.path.expanduser("~"), ".ai-harness", "state", "locks")
    if mutex_name == _CANONICAL_MUTEX_NAME:
        return os.path.join(lock_dir, "blender_gpu_lock.json")
    digest = hashlib.sha256(mutex_name.encode("utf-8")).hexdigest()[:12]
    return os.path.join(lock_dir, f"blender_gpu_lock_{digest}.json")


class LocalGpuRenderLock:
    """Cross-process Windows Named Mutex serializing local iGPU Blender renders.

    State machine:
      INIT -> WAITING_MUTEX -> HELD_WAITING_RAM -> HELD_ACTIVE -> RELEASED
    Crash recovery:
      OS kernel automatically signals WAIT_ABANDONED if prior holder crashes or is killed.
    Fail-closed guarantees:
      - SDDL security descriptor creation failure aborts instead of falling back to default DACL.
      - Mutex wait timeout aborts instead of running concurrently on the iGPU.
      - RAM query failure or RAM below hard_min_ram_mb after wait aborts instead of thrashing.
      - SIGINT is deferred across the WaitForSingleObject -> _held transition to eliminate lock leaks.
    """

    def __init__(
        self,
        out_dir="",
        mutex_name=None,
        timeout_sec=None,
        min_ram_mb=None,
        hard_min_ram_mb=None,
        ram_wait_sec=None,
        meta_path=None,
        ram_probe=None,
    ):
        self.out_dir = out_dir
        self.mutex_name = mutex_name or _CANONICAL_MUTEX_NAME
        self.timeout_sec = (
            timeout_sec
            if timeout_sec is not None
            else _env_int("BLENDER_GPU_LOCK_TIMEOUT", 600, 1, 7200)
        )
        self.min_ram_mb = (
            min_ram_mb
            if min_ram_mb is not None
            else _env_int("BLENDER_MIN_AVAIL_RAM_MB", 2048, 0, 16384)
        )
        self.hard_min_ram_mb = (
            hard_min_ram_mb
            if hard_min_ram_mb is not None
            else _env_int("BLENDER_HARD_MIN_RAM_MB", 1024, 0, 16384)
        )
        if self.min_ram_mb > 0 and self.hard_min_ram_mb > self.min_ram_mb:
            self.hard_min_ram_mb = self.min_ram_mb
        self.ram_wait_sec = (
            ram_wait_sec
            if ram_wait_sec is not None
            else _env_int("BLENDER_RAM_WAIT_SEC", 60, 0, 300)
        )
        self.meta_path = (
            meta_path if meta_path is not None else _default_meta_path_for_mutex(self.mutex_name)
        )
        self._ram_probe = ram_probe if ram_probe is not None else get_available_ram_mb
        self._token = uuid.uuid4().hex
        self._handle = None
        self._held = False
        self._abandoned_recovered = False
        self._apis = None

    def _read_owner_summary(self):
        if not self.meta_path:
            return "unknown"
        try:
            with open(self.meta_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return f"pid={data.get('pid')} since={data.get('acquired_at')} out={data.get('out_dir')}"
        except Exception:
            return "unknown"

    def _write_owner_meta(self):
        if not self.meta_path:
            return
        tmp_path = None
        try:
            parent = os.path.dirname(self.meta_path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            tmp_path = f"{self.meta_path}.{os.getpid()}.{self._token[:8]}.tmp"
            payload = {
                "pid": os.getpid(),
                "token": self._token,
                "mutex": self.mutex_name,
                "acquired_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "out_dir": self.out_dir,
                "cwd": os.getcwd(),
            }
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
            os.replace(tmp_path, self.meta_path)
            tmp_path = None
        except Exception:
            # Sandboxed workspaces (e.g. Codex workspace-write) may disallow writes outside workdir.
            pass
        finally:
            if tmp_path:
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def _clear_owner_meta(self):
        if not self.meta_path:
            return
        try:
            with open(self.meta_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if (
                data.get("pid") == os.getpid()
                and data.get("token") == self._token
                and data.get("mutex") == self.mutex_name
            ):
                os.remove(self.meta_path)
        except Exception:
            pass

    def _wait_slice_interrupt_safe(self, kernel32, slice_ms):
        """Wait on mutex while deferring SIGINT across kernel ownership grant -> _held update."""
        in_main = threading.current_thread() is threading.main_thread()
        sigint_flag = [False]
        prev_handler = None
        installed = False

        if in_main:
            try:
                prev_handler = signal.getsignal(signal.SIGINT)

                def _defer_sigint(_signum, _frame):
                    sigint_flag[0] = True

                signal.signal(signal.SIGINT, _defer_sigint)
                installed = True
            except (ValueError, OSError):
                installed = False

        try:
            rc = kernel32.WaitForSingleObject(self._handle, slice_ms)
            if rc == _WAIT_OBJECT_0 or rc == _WAIT_ABANDONED:
                self._held = True
                self._abandoned_recovered = rc == _WAIT_ABANDONED
        finally:
            if installed:
                try:
                    signal.signal(
                        signal.SIGINT,
                        prev_handler if prev_handler is not None else signal.SIG_DFL,
                    )
                except (ValueError, OSError, TypeError):
                    pass

        if sigint_flag[0]:
            raise KeyboardInterrupt("Interrupted while acquiring GPU render lock")
        return rc

    def _enforce_ram_headroom(self):
        if self.min_ram_mb <= 0 and self.hard_min_ram_mb <= 0:
            return
        avail = self._ram_probe()
        if avail is None:
            raise RuntimeError(
                "[hero_preview] GlobalMemoryStatusEx failed; aborting fail-closed to prevent RAM thrashing"
            )
        if avail >= self.min_ram_mb:
            return

        print(
            f"[hero_preview] low physical RAM ({avail} MB < target {self.min_ram_mb} MB, "
            f"hard_floor={self.hard_min_ram_mb} MB); waiting up to {self.ram_wait_sec}s under GPU lock...",
            flush=True,
        )
        ram_deadline = time.monotonic() + self.ram_wait_sec
        while time.monotonic() < ram_deadline:
            time.sleep(1.0)
            avail = self._ram_probe()
            if avail is None:
                raise RuntimeError(
                    "[hero_preview] GlobalMemoryStatusEx failed during wait; aborting fail-closed"
                )
            if avail >= self.min_ram_mb:
                print(
                    f"[hero_preview] RAM recovered ({avail} MB >= {self.min_ram_mb} MB); proceeding",
                    flush=True,
                )
                return

        if avail < self.hard_min_ram_mb:
            raise MemoryError(
                f"[hero_preview] Physical available RAM ({avail} MB) remained below hard floor "
                f"({self.hard_min_ram_mb} MB) after {self.ram_wait_sec}s; aborting fail-closed "
                f"to prevent system thrashing."
            )
        print(
            f"[hero_preview] RAM wait ended ({avail} MB, above hard floor {self.hard_min_ram_mb} MB); "
            f"proceeding exclusively under GPU lock",
            flush=True,
        )

    def acquire(self):
        if sys.platform != "win32":
            return self
        if self._held:
            return self

        (kernel32, advapi32), (sa_cls, _) = _load_win32_apis()
        self._apis = kernel32

        try:
            sd = ctypes.c_void_p(0)
            h = None
            last_err = 0
            try:
                sd_ok = advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
                    _LOCK_SDDL, 1, ctypes.byref(sd), None
                )
                if not sd_ok or not sd.value:
                    sd_err = ctypes.get_last_error()
                    raise RuntimeError(
                        f"[hero_preview] Failed to build mutex SDDL security descriptor (winerr={sd_err})"
                    )
                sa = sa_cls(ctypes.sizeof(sa_cls), sd.value, False)
                h = kernel32.CreateMutexExW(
                    ctypes.byref(sa), self.mutex_name, 0, _MUTEX_SYNC_MODIFY
                )
                last_err = ctypes.get_last_error()
            finally:
                if sd.value:
                    kernel32.LocalFree(sd)

            if not h and last_err == _ERROR_ACCESS_DENIED:
                h = kernel32.OpenMutexW(_MUTEX_SYNC_MODIFY, False, self.mutex_name)
                last_err = ctypes.get_last_error()

            if not h:
                raise RuntimeError(
                    f"[hero_preview] Failed to open GPU render mutex '{self.mutex_name}' (winerr={last_err})"
                )

            self._handle = h
            start = time.monotonic()
            deadline = start + self.timeout_sec
            last_log = 0.0

            while True:
                remaining = deadline - time.monotonic()
                slice_ms = max(1, min(1000, int(remaining * 1000))) if remaining > 0 else 0
                rc = self._wait_slice_interrupt_safe(kernel32, slice_ms)
                if rc == _WAIT_OBJECT_0 or rc == _WAIT_ABANDONED:
                    atexit.register(self.release)
                    waited = time.monotonic() - start
                    if self._abandoned_recovered:
                        print(
                            f"[hero_preview] recovered abandoned GPU lock after {waited:.1f}s",
                            flush=True,
                        )
                    elif waited >= 0.5:
                        print(
                            f"[hero_preview] acquired GPU lock after waiting {waited:.1f}s",
                            flush=True,
                        )
                    self._write_owner_meta()
                    break
                if rc == _WAIT_TIMEOUT:
                    now = time.monotonic()
                    if now >= deadline:
                        owner = self._read_owner_summary()
                        raise TimeoutError(
                            f"[hero_preview] Timed out after {self.timeout_sec}s waiting for GPU lock "
                            f"'{self.mutex_name}' (owner={owner})"
                        )
                    if now - last_log >= 15.0:
                        elapsed = now - start
                        owner = self._read_owner_summary()
                        print(
                            f"[hero_preview] waiting for GPU render lock ({elapsed:.0f}s/{self.timeout_sec}s, owner={owner})",
                            flush=True,
                        )
                        last_log = now
                    continue
                err = ctypes.get_last_error()
                raise RuntimeError(
                    f"[hero_preview] WaitForSingleObject failed on '{self.mutex_name}' "
                    f"(rc={hex(rc)}, winerr={err})"
                )

            self._enforce_ram_headroom()
        except BaseException:
            self.release()
            raise

        return self

    def release(self):
        try:
            try:
                atexit.unregister(self.release)
            except Exception:
                pass
            if self._held:
                self._clear_owner_meta()
        finally:
            kernel32 = self._apis
            if self._held and self._handle and kernel32 is not None:
                ok = kernel32.ReleaseMutex(self._handle)
                if ok:
                    self._held = False
                else:
                    err = ctypes.get_last_error()
                    if err == _ERROR_NOT_OWNER:
                        self._held = False
                    else:
                        print(
                            f"[hero_preview] WARNING: ReleaseMutex failed (winerr={err})",
                            file=sys.stderr,
                            flush=True,
                        )
            elif not self._handle:
                self._held = False

            if self._handle and kernel32 is not None and not self._held:
                h = self._handle
                self._handle = None
                if not kernel32.CloseHandle(h):
                    err = ctypes.get_last_error()
                    print(
                        f"[hero_preview] WARNING: CloseHandle failed (winerr={err})",
                        file=sys.stderr,
                        flush=True,
                    )

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def _render_and_verify(bpy_mod, out_path, label):
    sc = bpy_mod.context.scene
    sc.render.filepath = out_path
    res = bpy_mod.ops.render.render(write_still=True)
    if "FINISHED" not in res:
        raise RuntimeError(f"[hero_preview] render '{label}' did not finish (result={res})")
    if not os.path.isfile(out_path) or os.path.getsize(out_path) == 0:
        raise RuntimeError(f"[hero_preview] render '{label}' produced missing/empty file: {out_path}")


EXIT_FAILED = 1
EXIT_COMPARE_FAILED = 3

BOARD_NAME = "compare_side_by_side.jpg"
PREVIEW_NAMES = ("preview_1p.png", "preview_34.png")
BOARD_HDR = 28
BOARD_BG = (0.1, 0.1, 0.1)
HEADER_TOP = "01 / TARGET REFERENCE (target_ref_1080.jpg — MATCH THIS QUALITY!)"
HEADER_MID = "02 / LIVE BLENDER HERO RENDER (out/preview_1p.png — CRITIQUE EVERY GAP!)"
HEADER_TOP_RGB = (250, 204, 21)
HEADER_MID_RGB = (56, 189, 248)


class CompareBoardError(RuntimeError):
    """Compare-board failure (missing/unreadable reference or preview, bad layout, save error)."""


def prev_name(name):
    """compare_side_by_side.jpg -> compare_side_by_side.prev.jpg (previous run is kept beside the new one)."""
    root, ext = os.path.splitext(name)
    return f"{root}.prev{ext}"


def invalidate_outputs(out_dir):
    """Move the previous board and previews aside as *.prev.*; return the original names that were moved."""
    moved = []
    for name in (BOARD_NAME,) + PREVIEW_NAMES:
        src = os.path.join(out_dir, name)
        if not os.path.isfile(src):
            continue
        os.replace(src, os.path.join(out_dir, prev_name(name)))
        moved.append(name)
    if moved:
        kept = ", ".join(prev_name(name) for name in moved)
        print(f"[hero_preview] previous run kept as .prev: {kept}", flush=True)
    return moved


def _check_input(name, arr, w, h):
    """Headers must be (hdr, w, 4); a plain 2D mask is accepted too."""
    import numpy as np

    if arr is None:
        return
    arr = np.asarray(arr)
    if arr.shape[:2] != (h, w) or arr.ndim not in (2, 3) or (arr.ndim == 3 and arr.shape[2] != 4):
        raise CompareBoardError(f"{name} shape {arr.shape} does not match the board size ({h}, {w}, 4)")


def _overlay_header(region, text_rgba, bg):
    import numpy as np

    region[:] = (float(bg[0]), float(bg[1]), float(bg[2]), 1.0)
    if text_rgba is None:
        return
    text_rgba = np.asarray(text_rgba, dtype=np.float32)
    if text_rgba.ndim == 2:
        ones = np.ones_like(text_rgba)
        text_rgba = np.dstack([ones, ones, ones, text_rgba])
    alpha = text_rgba[:, :, 3:4].astype(np.float32)
    rgb = text_rgba[:, :, :3].astype(np.float32)
    region[:, :, :3] = region[:, :, :3] * (1.0 - alpha) + rgb * alpha
    region[:, :, 3] = 1.0


def _compose_stack(ref, live, hdr, bg, top_header, mid_header):
    import numpy as np

    ref = np.asarray(ref, dtype=np.float32)
    live = np.asarray(live, dtype=np.float32)
    if ref.ndim != 3 or ref.shape[2] != 4 or live.shape != ref.shape:
        raise CompareBoardError(f"reference {ref.shape} and live {live.shape} layouts do not match")
    h, w, _ = ref.shape
    hdr = int(hdr)
    if hdr < 0 or h < 1 or w < 1:
        raise CompareBoardError(f"invalid board geometry: {w}x{h} with header {hdr}")
    _check_input("top header", top_header, w, hdr)
    _check_input("mid header", mid_header, w, hdr)

    board = np.empty((2 * (h + hdr), w, 4), dtype=np.float32)
    board[0:h, :, :] = live
    _overlay_header(board[h:h + hdr], mid_header, bg)
    board[h + hdr:2 * h + hdr, :, :] = ref
    _overlay_header(board[2 * h + hdr:], top_header, bg)
    board[:, :, 3] = 1.0
    return board


def compose_board(ref, live, hdr, bg, top_header=None, mid_header=None):
    """Stack a compare board bottom-up: live | mid header | reference | top header.

    All inputs are float32 (rows, cols, 4) with rows running bottom-up (Blender pixel order).
    Headers overlay their text on the background colour by alpha; the result is opaque.
    """
    if ref is None or live is None:
        raise CompareBoardError("compare board needs both a reference and a live preview image")
    return _compose_stack(ref, live, hdr, bg, top_header, mid_header)


def _load_image_rgb(bpy_mod, path, w=None, h=None):
    """Read an image through bpy (no PIL) as float32 (h, w, 4) in bottom-up row order."""
    import numpy as np

    if not path or not os.path.isfile(path):
        raise CompareBoardError(f"image not found: {path}")
    try:
        img = bpy_mod.data.images.load(path, check_existing=False)
    except Exception as exc:
        raise CompareBoardError(f"cannot read image {path}: {exc}") from exc
    try:
        iw, ih = int(img.size[0]), int(img.size[1])
        if iw <= 0 or ih <= 0:
            raise CompareBoardError(f"cannot decode image {path} (size {iw}x{ih})")
        if w is not None and h is not None and (iw, ih) != (int(w), int(h)):
            img.scale(int(w), int(h))
            iw, ih = int(img.size[0]), int(img.size[1])
            if iw <= 0 or ih <= 0:
                raise CompareBoardError(f"cannot resize image {path} to {w}x{h}")
        buf = np.empty(iw * ih * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        return buf.reshape(ih, iw, 4)
    except CompareBoardError:
        raise
    except Exception as exc:
        raise CompareBoardError(f"cannot read pixels of {path}: {exc}") from exc
    finally:
        try:
            bpy_mod.data.images.remove(img)
        except Exception:
            pass


def _save_board_image(bpy_mod, board, path):
    """Write the board exactly the way tests/make_fixture.py writes its JPEG.

    The board values are handed to the image buffer untouched: get() and set() are symmetric, so the
    file ends up holding the same numbers that bpy.data.images.load() reported for the inputs
    (no second colour transform).
    """
    import numpy as np

    h, w = int(board.shape[0]), int(board.shape[1])
    img = None
    try:
        img = bpy_mod.data.images.new("hero_preview_compare", w, h, alpha=False)
        img.pixels.foreach_set(np.ascontiguousarray(board, dtype=np.float32).reshape(-1))
        img.filepath_raw = path
        img.file_format = "JPEG"
        img.save()
    except Exception as exc:
        raise CompareBoardError(f"cannot save compare board {path}: {exc}") from exc
    finally:
        if img is not None:
            try:
                bpy_mod.data.images.remove(img)
            except Exception:
                pass
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise CompareBoardError(f"compare board was not written: {path}")


def _draw_header_text(bpy_mod, text, rgb, w, hdr, work_dir):
    """Rasterise `text` into a (hdr, w, 4) layer with blf over an imbuf (bottom-up rows).

    The glyph coverage comes back as the alpha channel of a temp PNG: an imbuf has no pixel access.
    """
    import blf
    import imbuf
    import numpy as np

    font_id = 0
    margin = 12
    size = hdr * 0.55
    blf.size(font_id, size)
    text_w = blf.dimensions(font_id, text)[0]
    if text_w > w - 2 * margin:
        size = max(6.0, size * (w - 2 * margin) / text_w)
        blf.size(font_id, size)
    blf.color(font_id, 1.0, 1.0, 1.0, 1.0)
    buf = imbuf.new((w, hdr))
    with blf.bind_imbuf(font_id, buf):
        blf.position(font_id, margin, (hdr - 0.7 * size) * 0.5, 0)
        blf.draw_buffer(font_id, text)
    tmp_png = os.path.join(work_dir, f"header_text_{os.getpid()}_{uuid.uuid4().hex[:8]}.tmp.png")
    try:
        imbuf.write(buf, filepath=tmp_png)
        coverage = _load_image_rgb(bpy_mod, tmp_png, w, hdr)[:, :, 3]
    finally:
        buf.free()
        if os.path.isfile(tmp_png):
            os.remove(tmp_png)

    layer = np.empty((hdr, w, 4), dtype=np.float32)
    layer[:, :, :3] = [channel / 255.0 for channel in rgb]
    layer[:, :, 3] = coverage
    return layer


def build_compare_board(bpy_mod, ref_path, live_path, out_dir, w, h, hdr, bg):
    """Read reference + live preview through bpy, stack them with headers and save the board atomically."""
    if not ref_path or not os.path.isfile(ref_path):
        raise CompareBoardError(f"reference image missing: {ref_path}")
    if not live_path or not os.path.isfile(live_path):
        raise CompareBoardError(f"live preview image missing: {live_path}")
    ref = _load_image_rgb(bpy_mod, ref_path, w, h)
    live = _load_image_rgb(bpy_mod, live_path, w, h)
    top = _header_layer(bpy_mod, HEADER_TOP, HEADER_TOP_RGB, w, hdr, out_dir)
    mid = _header_layer(bpy_mod, HEADER_MID, HEADER_MID_RGB, w, hdr, out_dir)
    board = _compose_stack(ref, live, hdr, bg, top, mid)
    # The temp name keeps a .jpg extension so Blender picks the JPEG writer; os.replace makes it atomic.
    stamp = f"{os.getpid()}-{uuid.uuid4().hex[:8]}"
    board_path = os.path.join(out_dir, BOARD_NAME)
    tmp_path = os.path.join(out_dir, f"compare_side_by_side_{stamp}.tmp.jpg")
    try:
        _save_board_image(bpy_mod, board, tmp_path)
        os.replace(tmp_path, board_path)
    except CompareBoardError:
        raise
    except Exception as exc:
        raise CompareBoardError(f"cannot write compare board {board_path}: {exc}") from exc
    finally:
        if os.path.isfile(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
    return board_path


def _header_layer(bpy_mod, text, rgb, w, hdr, work_dir):
    try:
        return _draw_header_text(bpy_mod, text, rgb, w, hdr, work_dir)
    except Exception as exc:
        # The label is decoration; the board itself is still usable without it.
        print(f"[hero_preview] header text skipped ({type(exc).__name__}: {exc})", flush=True)
        return None


def main():
    throttle = apply_local_throttle()
    print(
        f"[hero_preview] throttle: priority={throttle['priority']} "
        f"affinity_cores={throttle['affinity_cores']} threads={throttle['render_threads']}",
        flush=True,
    )

    import bpy
    from mathutils import Vector

    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parse_cli_args(argv)

    MODE = args.mode
    OUT_DIR = os.path.abspath(args.out or os.path.dirname(bpy.data.filepath) or ".")
    REF_IMG = os.path.abspath(args.ref or os.path.join(os.path.dirname(OUT_DIR), "target_ref_1080.jpg"))
    W, H, SAMPLES = args.w, args.h, args.samples

    os.makedirs(OUT_DIR, exist_ok=True)

    if (W * H > 1280 * 720 or SAMPLES > 48) and os.environ.get("COMPUTERNAME", "") == "귀제비":
        print(
            f"[hero_preview] WARNING: high local render load ({W}x{H}, samples={SAMPLES}) on iGPU host; "
            f"offload Stage-2/showcase renders to oldlap via pcompute.",
            flush=True,
        )

    with LocalGpuRenderLock(out_dir=OUT_DIR):
        # Only touch the output folder while holding the lock: another run may still be writing here.
        invalidate_outputs(OUT_DIR)
        # Fail before rendering when the comparison target is missing: a board-less run is not a success.
        if not os.path.isfile(REF_IMG):
            raise CompareBoardError(f"reference image not found: {REF_IMG}")
        gc.collect()
        sc = bpy.context.scene
        sc.render.engine = "BLENDER_EEVEE_NEXT"
        sc.render.threads_mode = "FIXED"
        sc.render.threads = throttle["render_threads"]
        sc.eevee.taa_render_samples = SAMPLES
        if hasattr(sc.eevee, "use_raytracing"):
            sc.eevee.use_raytracing = True
        if hasattr(sc.eevee, "use_gtao"):
            sc.eevee.use_gtao = True
            sc.eevee.gtao_distance = 0.45
        if hasattr(sc.eevee, "use_shadows"):
            sc.eevee.use_shadows = True

        sc.view_settings.view_transform = "AgX"
        if not sc.view_settings.look or sc.view_settings.look == "None":
            try:
                sc.view_settings.look = "AgX - Medium High Contrast"
            except Exception:
                pass

        if not sc.use_nodes or not any(n.type == "GLARE" for n in sc.node_tree.nodes):
            sc.use_nodes = True
            nt = sc.node_tree
            nt.nodes.clear()
            rl = nt.nodes.new("CompositorNodeRLayers")
            gl = nt.nodes.new("CompositorNodeGlare")
            try:
                gl.glare_type = "FOG_GLOW"
            except Exception:
                pass
            if hasattr(gl, "quality"):
                gl.quality = "HIGH"
            if hasattr(gl, "threshold"):
                gl.threshold = 0.95
            if hasattr(gl, "size"):
                gl.size = 7
            if hasattr(gl, "mix"):
                gl.mix = -0.35
            comp = nt.nodes.new("CompositorNodeComposite")
            nt.links.new(rl.outputs["Image"], gl.inputs["Image"])
            nt.links.new(gl.outputs["Image"], comp.inputs["Image"])

        sc.render.resolution_x = W
        sc.render.resolution_y = H
        sc.render.resolution_percentage = 100
        sc.render.image_settings.file_format = "PNG"
        sc.render.image_settings.color_mode = "RGB"
        sc.render.image_settings.color_depth = "8"

        cam = bpy.data.objects.get("CAM_EYE") or bpy.data.objects.get("CAM_HERO") or sc.camera
        if cam is None:
            raise SystemExit("[hero_preview] No CAM_EYE / CAM_HERO / scene camera found!")
        sc.camera = cam

        p1 = os.path.join(OUT_DIR, "preview_1p.png")
        _render_and_verify(bpy, p1, "preview_1p")
        print(f"[hero_preview] wrote {p1} ({W}x{H}, mode={MODE}, RT=ON, samples={SAMPLES})", flush=True)

        # Secondary 3/4 inspection shot
        if MODE == "exterior":
            pts = []
            for o in bpy.data.objects:
                if o.type == "MESH" and not o.hide_render:
                    for c in o.bound_box:
                        pts.append(o.matrix_world @ Vector(c))
            if pts:
                mn = Vector((min(v.x for v in pts), min(v.y for v in pts), min(v.z for v in pts)))
                mx = Vector((max(v.x for v in pts), max(v.y for v in pts), max(v.z for v in pts)))
                ctr = (mn + mx) * 0.5
                rad = max((mx - mn).length * 0.5, 1.0)
            else:
                ctr, rad = Vector((0, 0, 0)), 5.0
            cam34_d = bpy.data.cameras.new("_HERO34_CAM")
            cam34_d.lens = 35.0
            cam34 = bpy.data.objects.new("_HERO34_CAM", cam34_d)
            sc.collection.objects.link(cam34)
            cam34.location = ctr + Vector((rad * 1.45, rad * 1.55, rad * 0.72))
            cam34.rotation_euler = (ctr - cam34.location).to_track_quat("-Z", "Y").to_euler()
            sc.camera = cam34
        else:
            cam34_d = bpy.data.cameras.new("_HERO34_CAM")
            cam34_d.lens = 22.0
            cam34 = bpy.data.objects.new("_HERO34_CAM", cam34_d)
            sc.collection.objects.link(cam34)
            cam34.location = Vector((-0.44, 0.48, 0.22))
            cam34.rotation_euler = (Vector((0.0, -0.78, -0.22)) - cam34.location).to_track_quat("-Z", "Y").to_euler()
            sc.camera = cam34

            ld = bpy.data.lights.new("_HERO34_FILL", type="AREA")
            ld.energy = 18.0
            ld.size = 1.1
            lo = bpy.data.objects.new("_HERO34_FILL", ld)
            sc.collection.objects.link(lo)
            lo.location = Vector((-0.25, 0.38, 0.62))
            lo.rotation_euler = (Vector((0.0, -0.75, -0.25)) - lo.location).to_track_quat("-Z", "Y").to_euler()

        p34 = os.path.join(OUT_DIR, "preview_34.png")
        _render_and_verify(bpy, p34, "preview_34")
        print(f"[hero_preview] wrote {p34}", flush=True)

        # Stitch 1:1 stacked visual comparison board (TOP: Reference | BOTTOM: Live Blender Render).
        # No PIL in Blender's Python: read/scale/save go through bpy.data.images, layout through numpy.
        board_path = build_compare_board(bpy, REF_IMG, p1, OUT_DIR, W, H, BOARD_HDR, BOARD_BG)
        print(f"[hero_preview] wrote {board_path}", flush=True)


def run():
    """Run main(); failures are reported and turned into an exit code even without --python-exit-code."""
    try:
        main()
    except BaseException as exc:
        # argparse has already printed why; keep its exit code (2, or 0 for --help).
        from_argparse = isinstance(exc, SystemExit) and isinstance(exc.code, int)
        code = EXIT_FAILED
        if isinstance(exc, CompareBoardError):
            code = EXIT_COMPARE_FAILED
        elif from_argparse:
            code = exc.code
        elif not isinstance(exc, SystemExit):
            traceback.print_exc()
        if not from_argparse:
            message = f"[hero_preview] FAIL (exit {code}): {exc}"
            print(message.encode("ascii", "backslashreplace").decode("ascii"), file=sys.stderr)
        sys.stdout.flush()
        sys.stderr.flush()
        # Blender swallows script exceptions and may exit 0, so leave with the real code.
        # Locks are already released: the `with` above ran its __exit__ before we got here.
        os._exit(code)
    return 0


if __name__ == "__main__":
    run()
