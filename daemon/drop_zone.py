#!/usr/bin/env python3
"""Lightweight GTK4 Wayland Drag-and-Drop receiver window for Antigravity Avatar."""

import json
import os
from pathlib import Path
import socket
import sys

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

        # Accept both Gdk.FileList (Nautilus) and plain text / URLs (Browser)
        drop_files = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop_files.connect("drop", self._on_drop_files, win)
        box.add_controller(drop_files)

        drop_text = Gtk.DropTarget.new(str, Gdk.DragAction.COPY)
        drop_text.connect("drop", self._on_drop_text, win)
        box.add_controller(drop_text)

        win.set_child(box)
        win.present()

    def _on_drop_files(self, _target, value, _x, _y, win):
        files = value.get_files() if hasattr(value, "get_files") else []
        paths = [f.get_path() for f in files if f.get_path()]
        if paths:
            send_drop({"op": "drop_payload", "paths": paths})
            win.close()
            return True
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
