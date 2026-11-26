#!/usr/bin/env python3
"""Zero-token Context & Idle Meme Director for Antigravity Desktop Avatar."""

from collections import deque
import datetime
import json
from pathlib import Path
import random
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional


class MemeDirector:
    def __init__(self, builtin_catalog_path: Path, user_memes_dir: Path):
        self.builtin_catalog_path = builtin_catalog_path
        self.user_memes_dir = user_memes_dir
        self.user_memes_dir.mkdir(parents=True, exist_ok=True)
        self._recent_ids: deque = deque(maxlen=12)
        self._last_meme_ts: float = 0.0
        self._last_idle_ts: float = time.time()
        self._last_weather_ts: float = 0.0
        self._last_weather_tag: str = ""
        self._error_streak: int = 0
        self._catalog: List[Dict[str, Any]] = []
        self.reload()

    def reload(self) -> None:
        items: List[Dict[str, Any]] = []
        if self.builtin_catalog_path.exists():
            try:
                items.extend(json.loads(self.builtin_catalog_path.read_text(encoding="utf-8")))
            except Exception:
                pass

        custom_json = self.user_memes_dir / "custom_memes.json"
        if custom_json.exists():
            try:
                custom = json.loads(custom_json.read_text(encoding="utf-8"))
                if isinstance(custom, list):
                    items.extend(custom)
            except Exception:
                pass
        else:
            # Create a helpful template so the user knows how to drop custom memes
            template = [
                {
                    "id": "example_custom_meme",
                    "triggers": ["idle"],
                    "emotion": "pepe_smug",
                    "clean": "Свой мем из папки memes/ готов к работе!",
                    "raw": "Свой мем из папки memes/ готов к работе!",
                    "sticker": "",
                    "sfx": "pop",
                    "weight": 0.4,
                }
            ]
            try:
                custom_json.write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass

        self._catalog = items

    def _resolve_sticker(self, item: Dict[str, Any]) -> str:
        sticker = item.get("sticker") or ""
        if sticker:
            p = Path(sticker)
            if not p.is_absolute():
                p = self.user_memes_dir / sticker
            if p.exists():
                return str(p)
        # Auto-discover sticker matching meme id in user memes folder
        meme_id = item.get("id", "")
        if meme_id:
            for ext in (".png", ".gif", ".webp", ".jpg"):
                candidate = self.user_memes_dir / f"{meme_id}{ext}"
                if candidate.exists():
                    return str(candidate)
        return ""

    def _resolve_sfx(self, item: Dict[str, Any]) -> str:
        sfx = item.get("sfx") or "pop"
        if sfx == "none":
            return ""
        # Check user custom audio file first
        for ext in (".wav", ".ogg", ".mp3"):
            for name in (item.get("id", ""), sfx):
                if not name:
                    continue
                cand = self.user_memes_dir / f"{name}{ext}"
                if cand.exists():
                    return str(cand)
        return sfx

    def pick_meme(
        self,
        trigger: str,
        profanity_mode: str = "clean",
        min_cooldown_sec: float = 0.0,
        force: bool = False,
    ) -> Optional[Dict[str, Any]]:
        now = time.time()
        if not force and min_cooldown_sec > 0 and (now - self._last_meme_ts) < min_cooldown_sec:
            return None

        # September 3rd Easter egg!
        today = datetime.date.today()
        if today.month == 9 and today.day == 3 and trigger == "idle" and random.random() < 0.45:
            trigger = "date_sep3"

        candidates = [m for m in self._catalog if trigger in (m.get("triggers") or [])]
        if not candidates:
            candidates = list(self._catalog)
        if not candidates:
            return None

        fresh = [m for m in candidates if m.get("id") not in self._recent_ids]
        pool = fresh if fresh else candidates
        weights = [max(0.1, float(m.get("weight", 1.0))) for m in pool]
        chosen = random.choices(pool, weights=weights, k=1)[0]

        self._recent_ids.append(chosen.get("id"))
        self._last_meme_ts = now

        text = chosen.get("raw") if profanity_mode == "raw" else chosen.get("clean")
        text = text or chosen.get("clean") or chosen.get("raw") or ""

        return {
            "id": chosen.get("id", "meme"),
            "emotion": chosen.get("emotion", "sus"),
            "caption": text,
            "sticker_path": self._resolve_sticker(chosen),
            "sfx": self._resolve_sfx(chosen),
            "duration_ms": int(chosen.get("duration_ms", 6500)),
        }

    def pick_by_id(self, meme_id: str, profanity_mode: str = "clean") -> Optional[Dict[str, Any]]:
        for m in self._catalog:
            if m.get("id") == meme_id:
                text = m.get("raw") if profanity_mode == "raw" else m.get("clean")
                return {
                    "id": meme_id,
                    "emotion": m.get("emotion", "sus"),
                    "caption": text or "",
                    "sticker_path": self._resolve_sticker(m),
                    "sfx": self._resolve_sfx(m),
                    "duration_ms": int(m.get("duration_ms", 6500)),
                }
        return None

    def on_tool_result(self, is_error: bool, command: str, cfg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not cfg.get("memes_enabled", True):
            return None
        profanity = cfg.get("meme_profanity_mode", "clean")

        if is_error:
            self._error_streak += 1
            if not cfg.get("memes_on_errors", True):
                return None
            trig = "multi_error" if self._error_streak >= 2 else "error"
            return self.pick_meme(trig, profanity_mode=profanity, min_cooldown_sec=8.0)

        prev_streak = self._error_streak
        self._error_streak = 0
        if "git reset" in (command or "").lower() or "rm -rf" in (command or "").lower():
            return self.pick_meme("git_reset", profanity_mode=profanity, min_cooldown_sec=12.0)
        if prev_streak >= 2 and cfg.get("memes_on_success", True):
            return self.pick_meme("success", profanity_mode=profanity, min_cooldown_sec=6.0)
        return None

    def maybe_idle_meme(self, desktop_state: Dict[str, Any], cfg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not cfg.get("memes_enabled", True) or not cfg.get("memes_idle_enabled", True):
            return None
        if not desktop_state.get("visible", False):
            return None
        if desktop_state.get("fullscreen", False) and not cfg.get("memes_in_fullscreen", False):
            return None

        interval_sec = max(120, int(cfg.get("memes_idle_interval_min", 12)) * 60)
        now = time.time()
        if (now - self._last_idle_ts) < interval_sec:
            return None

        self._last_idle_ts = now
        profanity = cfg.get("meme_profanity_mode", "clean")

        # Determine contextual trigger purely locally (0 tokens!)
        hour = datetime.datetime.now().hour
        win_cls = (desktop_state.get("active_window_class") or "").lower()
        win_title = (desktop_state.get("active_window_title") or "").lower()

        if cfg.get("enable_night_mode", True) and (hour >= 1 and hour < 5) and random.random() < 0.5:
            trig = "night"
        elif self._is_battery_low() and random.random() < 0.65:
            trig = "battery_low"
        elif desktop_state.get("mpris_playing") and random.random() < 0.35:
            trig = "music"
        elif any(k in win_cls or k in win_title for k in ("chrome", "firefox", "zen", "browser")) and random.random() < 0.4:
            trig = "browser"
        elif any(k in win_cls or k in win_title for k in ("terminal", "kitty", "alacritty", "wezterm", "ptyxis")) and random.random() < 0.4:
            trig = "terminal"
        elif any(k in win_cls or k in win_title for k in ("antigravity", "code", "idea", "zed")) and random.random() < 0.45:
            trig = "coding"
        else:
            trig = "idle"

        return self.pick_meme(trig, profanity_mode=profanity, min_cooldown_sec=45.0)

    def on_shaken(self, cfg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not cfg.get("memes_enabled", True):
            return None
        return self.pick_meme("shaken", profanity_mode=cfg.get("meme_profanity_mode", "clean"), force=True)

    def on_wallpaper_changed(self, cfg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not cfg.get("memes_enabled", True) or not cfg.get("memes_on_wallpaper", True):
            return None
        return self.pick_meme("wallpaper", profanity_mode=cfg.get("meme_profanity_mode", "clean"), min_cooldown_sec=4.0)

    def on_window_opened(self, info: Dict[str, Any], cfg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not cfg.get("memes_enabled", True) or not cfg.get("memes_on_window_open", True):
            return None
        cls = (info.get("wm_class") or "").lower()
        title = (info.get("title") or "").lower()
        hay = f"{cls} {title}"
        trig = None
        if any(k in hay for k in ("steam", "lutris", "heroic", "minecraft", "dota", "cs2", "cyberpunk", "prism")):
            trig = "window_game"
        elif any(k in hay for k in ("telegram", "ayugram", "discord", "slack", "vesktop")):
            trig = "window_telegram"
        elif any(k in hay for k in ("antigravity", "code", "vscodium", "zed", "pycharm", "idea", "neovim", "nvim")):
            trig = "window_ide"
        elif any(k in hay for k in ("nautilus", "files", "dolphin", "nemo", "thunar")):
            trig = "window_files"
        elif any(k in hay for k in ("gnome-control-center", "settings", "tweaks", "extensions")):
            trig = "window_settings"
        elif any(k in hay for k in ("system-monitor", "resources", "missioncenter", "btop", "htop")):
            trig = "window_sysmon"
        elif any(k in hay for k in ("spotify", "vlc", "mpv", "celluloid", "obs", "youtube", "amberol")):
            trig = "window_media"
        elif any(k in hay for k in ("blender", "gimp", "inkscape", "figma", "krita", "davinci", "kdenlive", "godot")):
            trig = "window_creative"
        elif any(k in hay for k in ("obsidian", "notion", "libreoffice", "logseq", "apostrophe")):
            trig = "window_notes"
        elif any(k in hay for k in ("chrome", "firefox", "zen", "brave", "vivaldi")):
            trig = "browser"
        elif any(k in hay for k in ("terminal", "ptyxis", "kitty", "alacritty", "wezterm", "konsole")):
            trig = "terminal"
        elif random.random() < 0.25:
            trig = "window_generic"

        if not trig:
            return None
        return self.pick_meme(trig, profanity_mode=cfg.get("meme_profanity_mode", "clean"), min_cooldown_sec=22.0)

    def get_weather_summary(self, cfg: Dict[str, Any]) -> str:
        """Fetch live short weather summary in Russian (0 LLM tokens)."""
        city = urllib.parse.quote((cfg.get("weather_city") or "").strip())
        url = f"https://wttr.in/{city}?format=j1&lang=ru"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            cur = (data.get("current_condition") or [{}])[0]
            area = ((data.get("nearest_area") or [{}])[0].get("areaName") or [{}])[0].get("value", "")
            temp_c = cur.get("temp_C", "?")
            feels = cur.get("FeelsLikeC", temp_c)
            desc_ru = ((cur.get("lang_ru") or [{}])[0].get("value")) or ((cur.get("weatherDesc") or [{}])[0].get("value", ""))
            place = f" ({area})" if area else ""
            return f"Погода{place}: {temp_c}°C (ощущается {feels}°C), {desc_ru}."
        except Exception:
            return "Не получилось загрузить погоду — проверь интернет."

    def check_weather_meme(self, cfg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Lightweight hourly 0-token weather check via wttr.in."""
        if not cfg.get("memes_enabled", True) or not cfg.get("memes_on_weather", True):
            return None
        now = time.time()
        if (now - self._last_weather_ts) < 3600:
            return None
        self._last_weather_ts = now

        city = urllib.parse.quote((cfg.get("weather_city") or "").strip())
        url = f"https://wttr.in/{city}?format=j1"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            cur = (data.get("current_condition") or [{}])[0]
            temp_c = int(cur.get("temp_C", 15))
            desc = " ".join(d.get("value", "") for d in (cur.get("weatherDesc") or [])).lower()

            tag = ""
            if any(k in desc for k in ("snow", "sleet", "blizzard")):
                tag = "weather_snow"
            elif any(k in desc for k in ("rain", "drizzle", "shower", "thunder")):
                tag = "weather_rain"
            elif temp_c <= -2:
                tag = "weather_cold"
            elif temp_c >= 28:
                tag = "weather_hot"

            if tag and tag != self._last_weather_tag:
                self._last_weather_tag = tag
                meme = self.pick_meme(tag, profanity_mode=cfg.get("meme_profanity_mode", "clean"), min_cooldown_sec=20.0)
                if meme:
                    meme["caption"] = f"({temp_c:+d}°C) {meme['caption']}"
                return meme
        except Exception:
            pass
        return None

    def _is_battery_low(self) -> bool:
        try:
            for bat in Path("/sys/class/power_supply").glob("BAT*"):
                cap = int((bat / "capacity").read_text().strip())
                status = (bat / "status").read_text().strip().lower()
                if status == "discharging" and cap <= 18:
                    return True
        except Exception:
            pass
        return False
