#!/usr/bin/env python3
"""Lightweight GTK4 Wayland Drag-and-Drop receiver window (manual fallback via RMB -> 📥 Файл)."""

import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gio", "2.0")
from gi.repository import Gdk, Gio, Gtk

SOCKET_PATH = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / f"antigravity-avatar-{os.getuid()}.sock"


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


class DropApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.gnome.AntigravityAvatar.Dropzone")

    def do_activate(self):
        win = Gtk.ApplicationWindow(application=self)
        win.set_title("Antigravity — Перетащи файл или ссылку")
        win.set_default_size(340, 170)
        win.set_resizable(False)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(22)
        box.set_margin_bottom(22)
        box.set_margin_start(22)
        box.set_margin_end(22)

        lbl = Gtk.Label(label="📥 Брось сюда файл, картинку или текст\n(из Файлов / Браузера)")
        lbl.set_justify(Gtk.Justification.CENTER)
        box.append(lbl)

        sub = Gtk.Label(label="Картинки уйдут в Vision, код/логи — на разбор")
        sub.add_css_class("dim-label")
        box.append(sub)

        # In GTK4, last added controller has highest priority: str -> Gio.File -> Gdk.Texture -> Gdk.FileList
        drop_text = Gtk.DropTarget.new(str, Gdk.DragAction.COPY)
        drop_text.connect("drop", self._on_drop_text, win)
        box.add_controller(drop_text)

        drop_file = Gtk.DropTarget.new(Gio.File, Gdk.DragAction.COPY)
        drop_file.connect("drop", self._on_drop_single_file, win)
        box.add_controller(drop_file)

        drop_tex = Gtk.DropTarget.new(Gdk.Texture, Gdk.DragAction.COPY)
        drop_tex.connect("drop", self._on_drop_texture, win)
        box.add_controller(drop_tex)

        drop_files = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop_files.connect("drop", self._on_drop_files, win)
        box.add_controller(drop_files)

        win.set_child(box)
        win.present()

    def _on_drop_files(self, _target, value, _x, _y, win):
        files = value.get_files() if hasattr(value, "get_files") else []
        paths = [f.get_path() for f in files if f and f.get_path()]
        if paths:
            send_drop({"op": "drop_payload", "paths": paths})
            win.close()
            return True
        return False

    def _on_drop_single_file(self, _target, value, _x, _y, win):
        path = value.get_path() if value and hasattr(value, "get_path") else None
        if path:
            send_drop({"op": "drop_payload", "paths": [path]})
            win.close()
            return True
        return False

    def _on_drop_texture(self, _target, texture, _x, _y, win):
        try:
            out = Path(tempfile.gettempdir()) / f"ag_avatar_drop_{int(time.time() * 1000)}.png"
            texture.save_to_png(str(out))
            if out.exists() and out.stat().st_size > 100:
                send_drop({"op": "drop_payload", "paths": [str(out)], "temp_file": True})
                win.close()
                return True
        except Exception:
            pass
        return False

    def _on_drop_text(self, _target, value, _x, _y, win):
        txt = str(value or "").strip()
        if txt:
            send_drop({"op": "drop_payload", "text": txt})
            win.close()
            return True
        return False


if __name__ == "__main__":
    app = DropApp()
    app.run(sys.argv)
