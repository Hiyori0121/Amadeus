"""Live Windows check that the wallpaper Slice stays below ordinary app windows.

Run while Amadeus is in managed wallpaper mode. Opens a test-owned Tk window
over the Slice (a stand-in for the control panel), samples top-level Z-order
for --seconds, and exits 1 (RED) when the Slice ranks above it, 0 (GREEN)
otherwise, 2 when no visible Slice exists.
"""
import argparse
import ctypes
import sys
import time
import tkinter as tk
from ctypes import wintypes

SLICE_TITLE = "Amadeus Slice"
GW_HWNDNEXT = 2
GW_CHILD = 5


def _user32():
    user32 = ctypes.WinDLL("user32")
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HWND
    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetWindow.restype = wintypes.HWND
    user32.GetParent.argtypes = [wintypes.HWND]
    user32.GetParent.restype = wintypes.HWND
    user32.GetDesktopWindow.restype = wintypes.HWND
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    return user32


def _rank(user32, hwnd: int) -> int | None:
    """Return the top-level Z-order index of hwnd, 0 being the topmost."""
    order, current = 0, user32.GetWindow(user32.GetDesktopWindow(), GW_CHILD)
    while current:
        if int(current) == hwnd:
            return order
        order += 1
        current = user32.GetWindow(current, GW_HWNDNEXT)
    return None


def run(seconds: float) -> int:
    user32 = _user32()
    found = user32.FindWindowW(None, SLICE_TITLE)
    if not found or not user32.IsWindowVisible(found):
        print(f"NO-SLICE: no visible {SLICE_TITLE!r} window; enter wallpaper mode first")
        return 2
    slice_hwnd = int(found)
    rect = wintypes.RECT()
    user32.GetWindowRect(slice_hwnd, ctypes.byref(rect))
    root = tk.Tk()
    root.title("slice-layering-probe")
    root.geometry(f"{rect.right - rect.left}x{rect.bottom - rect.top}+{rect.left}+{rect.top}")
    root.update()
    probe_hwnd = int(user32.GetParent(root.winfo_id()) or root.winfo_id())
    root.lift()
    root.focus_force()
    samples = raised = 0
    deadline = time.monotonic() + seconds
    try:
        while time.monotonic() < deadline:
            root.update()
            slice_rank, probe_rank = _rank(user32, slice_hwnd), _rank(user32, probe_hwnd)
            samples += 1
            if slice_rank is not None and probe_rank is not None and slice_rank < probe_rank:
                raised += 1
            time.sleep(0.1)
    finally:
        root.destroy()
    print(f"{'RED' if raised else 'GREEN'}: Slice above the foreground window in {raised}/{samples} samples")
    return 1 if raised else 0


def main() -> int:
    if sys.platform != "win32":
        print("unsupported platform: Windows only")
        return 2
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seconds", type=float, default=4.0,
                        help="Sampling window; keep it above the desktop monitor's 1 s interval.")
    return run(parser.parse_args().seconds)


if __name__ == "__main__":
    raise SystemExit(main())
