#!/usr/bin/env python3
"""Invisible transparent GTK4 Wayland drop-catcher positioned directly over the Avatar during DnD."""

import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gdk, Gio, GLib, Gtk

SOCKET_PATH = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / f"antigravity-avatar-{os.getuid()}.sock"
WINDOW_TITLE = "__ag_avatar_drop__"


def send_drop(payload: dict) -> None:
    if not SOCKET_PATH.exists():
        return
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(3.0)
            s.connect(str(SOCKET_PATH))
            s.sendall((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
    except Exception:
        pass


class DropCatcherApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.gnome.AntigravityAvatar.DropCatcher")
        self._win = None
        self._css_provider = None

    def do_activate(self):
        if self._win is not None:
            return

        css = Gtk.CssProvider()
        css.load_from_data(
            b"""
            window, window.background {
                background-color: rgba(0, 0, 0, 0.0);
                background: transparent;
                box-shadow: none;
                border: none;
            }
            .ag-catcher-area {
                background-color: rgba(96, 165, 250, 0.04);
                border-radius: 28px;
                border: 2px dashed rgba(96, 165, 250, 0.55);
            }
            .ag-catcher-area.hover {
                background-color: rgba(96, 165, 250, 0.16);
                border-color: rgba(147, 197, 253, 0.95);
            }
            """
        )
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        self._css_provider = css

        win = Gtk.ApplicationWindow(application=self)
        win.set_title(WINDOW_TITLE)
        win.set_decorated(False)
        win.set_resizable(False)
        win.set_default_size(144, 144)

        area = Gtk.Box()
        area.add_css_class("ag-catcher-area")
        area.set_hexpand(True)
        area.set_vexpand(True)
        win.set_child(area)
        self._area = area

        # IMPORTANT: In GTK4, the LAST added controller is checked FIRST!
        # Order: str (lowest priority) -> Gio.File -> Gdk.Texture (browser images) -> Gdk.FileList (highest)
        dt_text = Gtk.DropTarget.new(str, Gdk.DragAction.COPY)
        dt_text.connect("enter", self._on_enter)
        dt_text.connect("leave", self._on_leave)
        dt_text.connect("drop", self._on_drop_text)
        area.add_controller(dt_text)

        dt_file = Gtk.DropTarget.new(Gio.File, Gdk.DragAction.COPY)
        dt_file.connect("enter", self._on_enter)
        dt_file.connect("leave", self._on_leave)
        dt_file.connect("drop", self._on_drop_single_file)
        area.add_controller(dt_file)

        dt_tex = Gtk.DropTarget.new(Gdk.Texture, Gdk.DragAction.COPY)
        dt_tex.connect("enter", self._on_enter)
        dt_tex.connect("leave", self._on_leave)
        dt_tex.connect("drop", self._on_drop_texture)
        area.add_controller(dt_tex)

        dt_files = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        dt_files.connect("enter", self._on_enter)
        dt_files.connect("leave", self._on_leave)
        dt_files.connect("drop", self._on_drop_files)
        area.add_controller(dt_files)

        self._win = win
        # Start hidden (unmapped) so it never steals clicks or appears in Alt-Tab
        win.set_visible(False)
        self.hold()
        self._start_stdin_reader()

    def _on_enter(self, _target, _x, _y):
        self._area.add_css_class("hover")
        return Gdk.DragAction.COPY

    def _on_leave(self, _target):
        self._area.remove_css_class("hover")

    def _finish_drop(self):
        self._area.remove_css_class("hover")
        if self._win:
            self._win.set_visible(False)

    def _on_drop_files(self, _target, value, _x, _y):
        files = value.get_files() if hasattr(value, "get_files") else []
        paths = [f.get_path() for f in files if f and f.get_path()]
        self._finish_drop()
        if paths:
            send_drop({"op": "drop_payload", "paths": paths})
            return True
        return False

    def _on_drop_single_file(self, _target, value, _x, _y):
        path = value.get_path() if value and hasattr(value, "get_path") else None
        self._finish_drop()
        if path:
            send_drop({"op": "drop_payload", "paths": [path]})
            return True
        return False

    def _on_drop_texture(self, _target, texture, _x, _y):
        self._finish_drop()
        try:
            out = Path(tempfile.gettempdir()) / f"ag_avatar_drop_{int(time.time() * 1000)}.png"
            texture.save_to_png(str(out))
            if out.exists() and out.stat().st_size > 100:
                send_drop({"op": "drop_payload", "paths": [str(out)], "temp_file": True})
                return True
        except Exception:
            pass
        return False

    def _on_drop_text(self, _target, value, _x, _y):
        txt = str(value or "").strip()
        self._finish_drop()
        if txt:
            send_drop({"op": "drop_payload", "text": txt})
            return True
        return False

    def _apply_cmd(self, line: str) -> bool:
        parts = line.strip().split()
        if not parts:
            return False
        cmd = parts[0].upper()
        if cmd == "SHOW" and self._win:
            w = int(parts[1]) if len(parts) > 1 else 144
            h = int(parts[2]) if len(parts) > 2 else 144
            self._win.set_default_size(max(80, w), max(80, h))
            self._win.set_visible(True)
            self._win.present()
        elif cmd == "HIDE" and self._win:
            self._area.remove_css_class("hover")
            self._win.set_visible(False)
        elif cmd == "QUIT":
            self.quit()
        return False

    def _start_stdin_reader(self):
        def reader():
            for line in sys.stdin:
                GLib.idle_add(self._apply_cmd, line)
            GLib.idle_add(self.quit)

        t = threading.Thread(target=reader, daemon=True)
        t.start()


if __name__ == "__main__":
    app = DropCatcherApp()
    app.run(sys.argv)
