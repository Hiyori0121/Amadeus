from __future__ import annotations

from ctypes import wintypes
import json
import sys

import pytest

from wallpaper import windows_desktop_layer as desktop_layer


def _rect(left: int, top: int, right: int, bottom: int) -> wintypes.RECT:
    return wintypes.RECT(left, top, right, bottom)


def test_lively_anchor_rejects_hidden_and_placeholder_windows() -> None:
    assert not desktop_layer._usable_lively_window(
        visible=False,
        class_name="WindowsForms10.Window.0.app.0.test",
        rect=_rect(0, 0, 3840, 2160),
    )
    assert not desktop_layer._usable_lively_window(
        visible=True,
        class_name="WindowsForms10.Window.0.app.0.test",
        rect=_rect(0, 0, 14, 14),
    )
    assert desktop_layer._usable_lively_window(
        visible=True,
        class_name="WindowsForms10.Window.0.app.0.test",
        rect=_rect(0, 0, 3840, 2160),
    )


def test_lively_anchor_requires_the_wallpaper_window_class() -> None:
    assert not desktop_layer._usable_lively_window(
        visible=True,
        class_name="GDI+ Hook Window Class",
        rect=_rect(0, 0, 3840, 2160),
    )


def test_desktop_owner_transition_requires_the_postcondition() -> None:
    class User32:
        parent = 99
        style = 0x10000000
        owner = 0

        @classmethod
        def GetParent(cls, _hwnd: int) -> int:
            return cls.parent

        @classmethod
        def GetWindowLongPtrW(cls, _hwnd: int, _index: int) -> int:
            return cls.style

        @classmethod
        def SetWindowLongPtrW(cls, _hwnd: int, _index: int, style: int) -> int:
            cls.style = style
            return 0

        @staticmethod
        def SetParent(_hwnd: int, _parent: int) -> int:
            return 0

        @classmethod
        def GetWindow(cls, _hwnd: int, _command: int) -> int:
            return cls.owner

    ok, reason = desktop_layer._ensure_desktop_owned_window(User32(), 42, 77)
    assert not ok
    assert reason == "desktop-owner-postcondition-failed"


def test_desktop_owner_transition_restores_popup_style_and_owner() -> None:
    class User32:
        parent = 99
        style = 0x50000000
        owner = 0

        @classmethod
        def GetParent(cls, _hwnd: int) -> int:
            return cls.parent

        @classmethod
        def GetWindowLongPtrW(cls, _hwnd: int, _index: int) -> int:
            return cls.style

        @classmethod
        def SetParent(cls, _hwnd: int, _parent: int) -> int:
            cls.parent = 0
            return 0

        @classmethod
        def GetWindow(cls, _hwnd: int, _command: int) -> int:
            return cls.owner

        @classmethod
        def SetWindowLongPtrW(cls, _hwnd: int, index: int, value: int) -> int:
            if index == -16:
                cls.style = value
            if index == -8:
                cls.owner = value
            return 0

    user32 = User32()
    assert desktop_layer._ensure_desktop_owned_window(user32, 42, 77)[0]
    assert user32.style & 0x80000000
    assert not user32.style & 0x40000000
    assert user32.owner == 77


def test_desktop_watch_reconciles_when_the_available_layer_changes(monkeypatch) -> None:
    alive = iter((True, True, True, False))
    placements = iter(
        (
            (True, "workerw-behind-icons", False),
            (True, "above-lively-below-apps", True),
            (True, "workerw-behind-icons", False),
        )
    )
    emitted: list[dict[str, object]] = []

    class User32:
        @staticmethod
        def IsWindow(_hwnd: int) -> bool:
            return next(alive)

    monkeypatch.setattr(desktop_layer.sys, "platform", "win32")
    monkeypatch.setattr(desktop_layer, "_user32", lambda: User32())
    monkeypatch.setattr(desktop_layer, "_attach_window_to_desktop", lambda _hwnd: next(placements))
    monkeypatch.setattr(desktop_layer.time, "sleep", lambda _seconds: None)

    desktop_layer.watch_window_on_desktop(
        42,
        interval_s=0.2,
        emit=lambda message, **_kwargs: emitted.append(json.loads(message)),
    )

    assert emitted == [
        {"ok": True, "mode": "workerw-behind-icons", "reconciled": False},
        {"ok": True, "mode": "above-lively-below-apps", "reconciled": True},
        {"ok": True, "mode": "workerw-behind-icons", "reconciled": False},
    ]


def test_desktop_watch_reemits_same_layer_only_when_native_frame_changed(monkeypatch) -> None:
    alive = iter((True, True, True, False))
    placements = iter(
        (
            (True, "above-lively-below-apps", False),
            (True, "above-lively-below-apps", True),
            (True, "above-lively-below-apps", False),
        )
    )
    emitted: list[dict[str, object]] = []

    class User32:
        @staticmethod
        def IsWindow(_hwnd: int) -> bool:
            return next(alive)

    monkeypatch.setattr(desktop_layer.sys, "platform", "win32")
    monkeypatch.setattr(desktop_layer, "_user32", lambda: User32())
    monkeypatch.setattr(desktop_layer, "_attach_window_to_desktop", lambda _hwnd: next(placements))
    monkeypatch.setattr(desktop_layer.time, "sleep", lambda _seconds: None)

    desktop_layer.watch_window_on_desktop(
        42,
        interval_s=0.2,
        emit=lambda message, **_kwargs: emitted.append(json.loads(message)),
    )

    assert emitted == [
        {"ok": True, "mode": "above-lively-below-apps", "reconciled": False},
        {"ok": True, "mode": "above-lively-below-apps", "reconciled": True},
    ]



def test_z_order_reconciliation_preserves_electron_geometry(monkeypatch) -> None:
    calls = []
    geometry = {"x": -1920, "y": 120, "width": 1920, "height": 1080}
    before = dict(geometry)

    class User32:
        @staticmethod
        def IsWindow(_hwnd):
            return True

        @staticmethod
        def FindWindowW(_kind, _title):
            return 77

        @staticmethod
        def GetWindow(_hwnd, _command):
            return 88

        @staticmethod
        def GetWindowRect(_hwnd, pointer):
            # Emulate a helper observing scaled coordinates on another monitor.
            pointer._obj.left, pointer._obj.top = -1280, 80
            pointer._obj.right, pointer._obj.bottom = 0, 800
            return True

        @staticmethod
        def SetWindowPos(hwnd, after, x, y, width, height, flags):
            calls.append((hwnd, after, flags))
            if not flags & 0x0002:
                geometry.update(x=x, y=y)
            if not flags & 0x0001:
                geometry.update(width=width, height=height)
            return True

    monkeypatch.setattr(desktop_layer, "_ensure_desktop_owned_window", lambda *_: (True, "unchanged"))
    ok, mode, changed = desktop_layer._place_above_desktop_anchor(User32(), 42, 99, "desktop")
    assert (ok, mode, changed) == (True, "desktop", True)
    assert calls[0][:2] == (42, 88)
    assert geometry == before


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 EnumWindows callback contract")
def test_lively_reparented_without_ws_child_anchors_slice_above_its_workerw(monkeypatch) -> None:
    # Top-level Z-order, top to bottom. Lively 2.x reparents its surface under
    # the wallpaper WorkerW without WS_CHILD, so GetParent reports no parent.
    top_levels = [11, 21, 22, 30]
    classes = {11: "Chrome_WidgetWin_1", 21: "WorkerW", 22: "WorkerW", 30: "Progman",
               40: "WindowsForms10.Window.0.app.0.test", 42: "Chrome_WidgetWin_1"}
    children = {22: [40]}
    calls = []

    class User32:
        @staticmethod
        def IsWindow(_hwnd):
            return True

        @staticmethod
        def IsWindowVisible(_hwnd):
            return True

        @staticmethod
        def FindWindowW(kind, _title):
            return 30 if kind == "Progman" else 0

        @staticmethod
        def GetClassNameW(hwnd, buffer, _size):
            buffer.value = classes.get(int(hwnd or 0), "")
            return len(buffer.value)

        @staticmethod
        def GetWindowRect(_hwnd, pointer):
            pointer._obj.left, pointer._obj.top = 0, 0
            pointer._obj.right, pointer._obj.bottom = 1920, 1080
            return True

        @staticmethod
        def GetWindowThreadProcessId(_hwnd, pointer):
            pointer._obj.value = 7
            return 1

        @staticmethod
        def GetParent(_hwnd):
            return 0

        @staticmethod
        def GetAncestor(hwnd, _flags):
            return 22 if hwnd == 40 else hwnd

        @staticmethod
        def EnumWindows(callback, _param):
            for hwnd in top_levels:
                callback(hwnd, 0)
            return True

        @staticmethod
        def EnumChildWindows(parent, callback, _param):
            for hwnd in children.get(int(parent or 0), []):
                callback(hwnd, 0)
            return True

        @staticmethod
        def GetWindow(hwnd, command):
            assert command == 3  # GW_HWNDPREV
            siblings = top_levels if hwnd in top_levels else [40]
            index = siblings.index(hwnd)
            return siblings[index - 1] if index else 0

        @staticmethod
        def SetWindowPos(hwnd, after, *_rest):
            calls.append((hwnd, after))
            return True

    monkeypatch.setattr(desktop_layer, "_user32", lambda: User32())
    monkeypatch.setattr(desktop_layer, "_process_image_name", lambda _pid: "C:/Lively/Lively.Player.WebView2.exe")
    monkeypatch.setattr(desktop_layer, "_ensure_desktop_owned_window", lambda *_: (True, "unchanged"))

    ok, mode, _changed = desktop_layer._attach_window_to_desktop(42)

    assert (ok, mode) == (True, "above-lively-below-apps")
    # Insert-after 0 is HWND_TOP, which would raise Slice above every app.
    assert calls == [(42, 21)]


if __name__ == "__main__":
    class _MonkeyPatch:
        def __init__(self) -> None:
            self._undo: list[tuple[object, str, object]] = []

        def setattr(self, obj, name: str, value) -> None:
            self._undo.append((obj, name, getattr(obj, name)))
            setattr(obj, name, value)

        def undo(self) -> None:
            for obj, name, value in reversed(self._undo):
                setattr(obj, name, value)

    test_lively_anchor_rejects_hidden_and_placeholder_windows()
    test_lively_anchor_requires_the_wallpaper_window_class()
    test_desktop_owner_transition_requires_the_postcondition()
    test_desktop_owner_transition_restores_popup_style_and_owner()
    for test in (
        test_z_order_reconciliation_preserves_electron_geometry,
        test_desktop_watch_reconciles_when_the_available_layer_changes,
        test_desktop_watch_reemits_same_layer_only_when_native_frame_changed,
    ):
        patch = _MonkeyPatch()
        try:
            test(patch)
        finally:
            patch.undo()
    print("ok: Windows desktop Slice placement and reconciliation contracts")
