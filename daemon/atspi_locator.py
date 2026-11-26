#!/usr/bin/env python3
"""AT-SPI2 UI element coordinate locator for smart avatar pointing (per-app budget + gnome-shell priority)."""

from typing import Dict, Optional


def find_ui_element(query: str, max_depth: int = 8) -> Optional[Dict[str, int]]:
    """Search active accessible applications for a widget whose name matches query."""
    needle = (query or "").strip().lower()
    if not needle:
        return None
    try:
        import gi
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi
    except Exception:
        return None

    try:
        desktop = Atspi.get_desktop(0)
    except Exception:
        return None

    def search_app(app_node) -> Optional[Dict[str, int]]:
        visited = 0

        def walk(node, depth: int) -> Optional[Dict[str, int]]:
            nonlocal visited
            if node is None or depth > max_depth or visited > 260:
                return None
            visited += 1
            try:
                name = (node.get_name() or "").strip()
                if name and needle in name.lower():
                    comp = node.get_component_iface()
                    if comp:
                        ext = comp.get_extents(Atspi.CoordType.SCREEN)
                        if ext.width > 4 and ext.height > 4 and ext.x >= 0 and ext.y >= 0:
                            return {
                                "x": int(ext.x + ext.width / 2),
                                "y": int(ext.y + ext.height / 2),
                                "width": int(ext.width),
                                "height": int(ext.height),
                                "name": name,
                            }
                count = min(node.get_child_count(), 36)
                for i in range(count):
                    found = walk(node.get_child_at_index(i), depth + 1)
                    if found:
                        return found
            except Exception:
                return None
            return None

        return walk(app_node, 0)

    try:
        apps = [desktop.get_child_at_index(i) for i in range(desktop.get_child_count())]
        # Prioritize gnome-shell so top bar / quick settings elements are always found quickly
        apps.sort(key=lambda a: 0 if a and "gnome-shell" in (a.get_name() or "").lower() else 1)
        for app in apps:
            if not app:
                continue
            res = search_app(app)
            if res:
                return res
    except Exception:
        return None
    return None
