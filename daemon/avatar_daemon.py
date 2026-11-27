#!/usr/bin/env python3
"""Antigravity Desktop Avatar Companion Daemon.

Bridges:
- GNOME Shell Extension over Session D-Bus
- Antigravity Plugin (MCP server + 0-token Hooks) over local Unix socket
- Local 0-token Intent Router + Context/Idle Meme Director
- Lean Gemini Flash-Lite LLM + Dual SQLite Memory
- Speech Engine (faster-whisper + edge-tts/Piper) with CPU/GPU/Auto resolver
"""

import asyncio
import json
import logging
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
from typing import Any, Dict, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
EXT_DIR = SCRIPT_DIR.parent
DATA_DIR = Path.home() / ".local" / "share" / "antigravity-avatar"
DATA_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    filename=str(DATA_DIR / "daemon.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
SOCKET_PATH = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / f"antigravity-avatar-{os.getuid()}.sock"

DBUS_NAME = "org.gnome.Shell"
DBUS_PATH = "/org/gnome/Shell/Extensions/AntigravityAvatar"
DBUS_IFACE = "org.gnome.Shell.Extensions.AntigravityAvatar"

sys.path.insert(0, str(SCRIPT_DIR))

from atspi_locator import find_ui_element
from intent_router import LocalIntentRouter
from llm_client import LeanLLMClient
from meme_director import MemeDirector
from memory_store import MemoryStore
from speech_engine import SpeechEngine
from system_context import (
    detect_needed_topics,
    get_cpu_percent,
    get_cpu_temp_c,
    get_now_playing,
    get_ram_gb,
    inspect_topic,
    lock_screen,
    open_folder,
    parse_audio_route_spec,
    play_song_smart,
    route_app_audio,
    set_brightness,
    set_dnd,
    set_night_light,
    set_power_profile,
    set_system_volume,
    switch_audio_output,
)


class GSettingsReader:
    def __init__(self, schema_dir: Path):
        self._settings = None
        try:
            import gi
            gi.require_version("Gio", "2.0")
            from gi.repository import Gio
            source = Gio.SettingsSchemaSource.new_from_directory(
                str(schema_dir), Gio.SettingsSchemaSource.get_default(), False
            )
            schema = source.lookup("org.gnome.shell.extensions.antigravity-avatar", True)
            if schema:
                self._settings = Gio.Settings.new_full(schema, None, None)
        except Exception:
            self._settings = None

    def get_all(self) -> Dict[str, Any]:
        s = self._settings
        if not s:
            return {
                "ai_provider": "gemini-api",
                "api_key": "",
                "api_base_url": "",
                "ai_model": "gemini-2.5-flash-lite",
                "max_output_tokens": 90,
                "enable_local_router": True,
                "allow_agy_commands": True,
                "history_window": 4,
                "compute_device": "auto",
                "stt_engine": "faster-whisper",
                "stt_model": "base",
                "stt_language": "ru",
                "stt_unload_minutes": 5,
                "tts_engine": "edge-tts",
                "gemini_tts_model": "gemini-3.8-flash-lite-tts",
                "gemini_tts_voice": "Puck",
                "tts_voice": "ru-RU-DmitryNeural",
                "music_player_preference": "spotify",
                "game_mode": False,
                "tts_rate": 1.08,
                "tts_mode": "voice-only",
                "tts_volume": 0.85,
                "personality_preset": "meme-bro",
                "custom_system_prompt": "",
                "meme_profanity_mode": "clean",
                "memes_enabled": True,
                "memes_in_fullscreen": False,
                "memes_on_errors": True,
                "memes_on_wait": True,
                "memes_on_success": True,
                "memes_on_wallpaper": True,
                "memes_on_window_open": True,
                "memes_on_weather": True,
                "weather_city": "",
                "memes_idle_enabled": True,
                "memes_idle_interval_min": 12,
                "memes_sfx_enabled": True,
                "memes_sfx_volume": 0.6,
                "enable_night_mode": True,
                "permission_bubble_mode": "risky",
                "permission_timeout_sec": 25,
                "memory_auto_extract": True,
                "preferred_agy_surface": "app",
            }
        return {
            "ai_provider": s.get_string("ai-provider"),
            "api_key": s.get_string("api-key"),
            "api_base_url": s.get_string("api-base-url"),
            "ai_model": s.get_string("ai-model"),
            "max_output_tokens": s.get_int("max-output-tokens"),
            "enable_local_router": s.get_boolean("enable-local-router"),
            "allow_agy_commands": s.get_boolean("allow-agy-commands"),
            "history_window": s.get_int("history-window"),
            "compute_device": s.get_string("compute-device"),
            "stt_engine": s.get_string("stt-engine"),
            "stt_model": s.get_string("stt-model"),
            "stt_language": s.get_string("stt-language"),
            "stt_unload_minutes": s.get_int("stt-unload-minutes"),
            "tts_engine": s.get_string("tts-engine"),
            "gemini_tts_model": s.get_string("gemini-tts-model"),
            "gemini_tts_voice": s.get_string("gemini-tts-voice"),
            "tts_voice": s.get_string("tts-voice"),
            "music_player_preference": s.get_string("music-player-preference"),
            "game_mode": s.get_boolean("game-mode"),
            "tts_rate": s.get_double("tts-rate"),
            "tts_mode": s.get_string("tts-mode"),
            "tts_volume": s.get_double("tts-volume"),
            "personality_preset": s.get_string("personality-preset"),
            "custom_system_prompt": s.get_string("custom-system-prompt"),
            "meme_profanity_mode": s.get_string("meme-profanity-mode"),
            "memes_enabled": s.get_boolean("memes-enabled"),
            "memes_in_fullscreen": s.get_boolean("memes-in-fullscreen"),
            "memes_on_errors": s.get_boolean("memes-on-errors"),
            "memes_on_wait": s.get_boolean("memes-on-wait"),
            "memes_on_success": s.get_boolean("memes-on-success"),
            "memes_on_wallpaper": s.get_boolean("memes-on-wallpaper"),
            "memes_on_window_open": s.get_boolean("memes-on-window-open"),
            "memes_on_weather": s.get_boolean("memes-on-weather"),
            "weather_city": s.get_string("weather-city"),
            "memes_idle_enabled": s.get_boolean("memes-idle-enabled"),
            "memes_idle_interval_min": s.get_int("memes-idle-interval-min"),
            "memes_sfx_enabled": s.get_boolean("memes-sfx-enabled"),
            "memes_sfx_volume": s.get_double("memes-sfx-volume"),
            "enable_night_mode": s.get_boolean("enable-night-mode"),
            "permission_bubble_mode": s.get_string("permission-bubble-mode"),
            "permission_timeout_sec": s.get_int("permission-timeout-sec"),
            "memory_auto_extract": s.get_boolean("memory-auto-extract"),
            "preferred_agy_surface": s.get_string("preferred-agy-surface"),
        }

    def set_string(self, key: str, value: str) -> None:
        if self._settings:
            self._settings.set_string(key, value)

    def set_boolean(self, key: str, value: bool) -> None:
        if self._settings:
            self._settings.set_boolean(key, bool(value))


class AvatarDaemon:
    def __init__(self):
        self.cfg_reader = GSettingsReader(EXT_DIR / "schemas")
        self.memory = MemoryStore(DATA_DIR)
        self.memory.scan_local_antigravity_brains()
        self.router = LocalIntentRouter()
        self.llm = LeanLLMClient(self.memory)
        self.memes = MemeDirector(SCRIPT_DIR / "memes_catalog.json", DATA_DIR / "memes")
        self.speech = SpeechEngine(DATA_DIR)

        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self._bus = None
        self._desktop_state: Dict[str, Any] = {}
        self._pending_permissions: Dict[str, asyncio.Future] = {}
        self._pending_questions: Dict[str, asyncio.Future] = {}
        self._active_tool_started_ts: float = 0.0
        self._wait_meme_sent: bool = False
        self._game_mode: bool = False
        self._busy_bubble_until: float = 0.0
        self._drop_catcher_proc: Optional[subprocess.Popen] = None

    # ---- D-Bus helpers ----
    def _dbus_call(self, method: str, sig: Optional[str] = None, args: tuple = ()) -> Any:
        if method == "Say" and len(args) >= 3:
            try:
                dur_s = max(2.0, float(args[2]) / 1000.0)
                self._busy_bubble_until = max(self._busy_bubble_until, time.time() + dur_s)
            except Exception:
                pass
        elif method == "AskPermission" and len(args) >= 4:
            self._busy_bubble_until = max(self._busy_bubble_until, time.time() + float(args[3]))
        if not self._bus:
            return None
        try:
            from gi.repository import Gio, GLib
            variant = GLib.Variant(sig, args) if sig else None
            res = self._bus.call_sync(
                DBUS_NAME,
                DBUS_PATH,
                DBUS_IFACE,
                method,
                variant,
                None,
                Gio.DBusCallFlags.NONE,
                1500,
                None,
            )
            return res.unpack() if res else None
        except Exception:
            return None

    def _start_glib_dbus_thread(self) -> None:
        def runner():
            import gi
            gi.require_version("Gio", "2.0")
            gi.require_version("GLib", "2.0")
            from gi.repository import Gio, GLib

            self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

            def on_signal(_conn, _sender, _obj, _iface, signal_name, params):
                unpacked = params.unpack() if params else ()
                if self.loop and self.loop.is_running():
                    asyncio.run_coroutine_threadsafe(
                        self._handle_shell_signal(signal_name, unpacked),
                        self.loop,
                    )

            self._bus.signal_subscribe(
                None,
                DBUS_IFACE,
                None,
                DBUS_PATH,
                None,
                Gio.DBusSignalFlags.NONE,
                on_signal,
            )
            GLib.MainLoop().run()

        t = threading.Thread(target=runner, daemon=True)
        t.start()

    # ---- Core Actions ----
    async def _speak_if_allowed(self, text: str, from_voice: bool, force_speak: bool = False) -> None:
        cfg = self.cfg_reader.get_all()
        mode = cfg.get("tts_mode", "voice-only")
        if force_speak or mode == "always" or (mode == "voice-only" and from_voice):
            await self.speech.speak(
                text,
                engine=cfg["tts_engine"],
                voice=cfg["tts_voice"],
                rate=cfg["tts_rate"],
                volume=cfg["tts_volume"],
                compute_pref=cfg["compute_device"],
                api_key=cfg.get("api_key", ""),
                gemini_tts_model=cfg.get("gemini_tts_model", "gemini-3.8-flash-lite-tts"),
                gemini_tts_voice=cfg.get("gemini_tts_voice", "Puck"),
            )

    def _send_drop_catcher_cmd(self, cmd: str) -> None:
        catcher = SCRIPT_DIR / "drop_catcher.py"
        if not catcher.exists():
            return
        if self._drop_catcher_proc is None or self._drop_catcher_proc.poll() is not None:
            if cmd.startswith("HIDE") or cmd.startswith("QUIT"):
                return
            try:
                self._drop_catcher_proc = subprocess.Popen(
                    ["/usr/bin/python3", str(catcher)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    text=True,
                )
            except Exception:
                self._drop_catcher_proc = None
                return
        try:
            if self._drop_catcher_proc and self._drop_catcher_proc.stdin:
                self._drop_catcher_proc.stdin.write(cmd + "\n")
                self._drop_catcher_proc.stdin.flush()
        except Exception:
            self._drop_catcher_proc = None

    def _play_song(self, query: str, pref: str = "spotify") -> str:
        return play_song_smart(query, pref=pref)

    def _capture_temp_vision_screenshot(self) -> Optional[Path]:
        tmp = Path("/tmp") / f"ag_avatar_vision_{int(time.time() * 1000)}.png"
        ok = self._dbus_call("TakeScreenshot", "(s)", (str(tmp),))
        if ok and ok[0] and tmp.exists() and tmp.stat().st_size > 1000:
            return tmp
        tmp.unlink(missing_ok=True)
        return None

    def _take_user_screenshot(self) -> Optional[Path]:
        pics = Path.home() / "Pictures" / "Screenshots"
        if not pics.exists():
            pics = Path.home() / "Изображения"
        pics.mkdir(parents=True, exist_ok=True)
        out = pics / f"avatar_shot_{time.strftime('%Y%m%d_%H%M%S')}.png"
        ok = self._dbus_call("TakeScreenshot", "(s)", (str(out),))
        if ok and ok[0] and out.exists():
            return out
        return None

    def _schedule_timer(self, seconds: int, label: str) -> None:
        sec = max(1, min(86400, int(seconds)))
        async def _fire():
            await asyncio.sleep(sec)
            msg = f"⏰ Таймер: {label}"
            self._dbus_call("Show")
            self._dbus_call("Say", "(ssi)", (msg, "laser_eyes", 10000))
            cfg = self.cfg_reader.get_all()
            if cfg.get("memes_sfx_enabled", True):
                self.speech.play_sfx("win", volume=cfg.get("memes_sfx_volume", 0.6))
            await self._speak_if_allowed(msg, from_voice=True, force_speak=True)
        asyncio.create_task(_fire())

    def _trigger_meme_obj(self, meme: Optional[Dict[str, Any]], cfg: Dict[str, Any]) -> bool:
        if not meme:
            return False
        if self._desktop_state.get("fullscreen") and not cfg.get("memes_in_fullscreen", False):
            return False
        self._dbus_call(
            "TriggerMeme",
            "(sssi)",
            (meme["emotion"], meme["caption"], meme.get("sticker_path", ""), meme.get("duration_ms", 6500)),
        )
        if cfg.get("memes_sfx_enabled", True) and meme.get("sfx"):
            self.speech.play_sfx(meme["sfx"], volume=cfg.get("memes_sfx_volume", 0.6))
        self.memory.record_tokens(zero_token_hit=True)
        return True

    def _launch_or_focus_antigravity(self, workspace: str = "", surface: str = "app") -> None:
        # Try focusing an already open Antigravity window first
        found = self._dbus_call("FocusWindow", "(s)", ("antigravity",))
        if found and found[0]:
            return
        home = Path.home()
        if surface == "ide":
            exe = home / "UserApps" / "Antigravity IDE" / "antigravity-ide"
        elif surface == "cli":
            term = shutil.which("ptyxis") or shutil.which("gnome-terminal") or shutil.which("kitty")
            if term:
                cmd = [term, "--", "agy", "-c"] if "gnome-terminal" in term else [term, "agy", "-c"]
                subprocess.Popen(cmd, cwd=workspace or str(home), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        else:
            exe = home / "UserApps" / "Antigravity" / "Antigravity-x64" / "antigravity"

        if exe.exists():
            args = [str(exe)] + ([workspace] if workspace and Path(workspace).exists() else [])
            subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    async def _handle_user_input(self, text: str, from_voice: bool = False) -> Dict[str, Any]:
        cfg = self.cfg_reader.get_all()
        has_perm = len(self._pending_permissions) > 0

        # 1. Local 0-token router first!
        if cfg.get("enable_local_router", True):
            routed = self.router.route(text, has_active_permission=has_perm)
            if routed:
                self.memory.record_tokens(zero_token_hit=True)
                act = routed["action"]
                if act == "resolve_permission":
                    self._dbus_call("ResolvePermission", "(s)", (routed["decision"],))
                    self._dbus_call("Say", "(ssi)", (routed["say"], routed["emotion"], 3000))
                    await self._speak_if_allowed(routed["say"], from_voice)
                elif act == "remember_fact":
                    self.memory.add_fact(routed["fact"])
                    self._dbus_call("Say", "(ssi)", (routed["say"], routed["emotion"], 4500))
                    await self._speak_if_allowed(routed["say"], from_voice)
                elif act == "resume_last_chat":
                    await self._resume_last_chat(from_voice)
                elif act == "delegate_agy":
                    await self._delegate_to_agy(routed["task"], from_voice, cfg)
                elif act == "set_game_mode":
                    self._dbus_call("Say", "(ssi)", (routed["say"], routed["emotion"], 2000))
                    if routed["active"]:
                        await asyncio.sleep(1.0)
                        self.speech.force_unload_stt()
                    self.cfg_reader.set_boolean("game-mode", routed["active"])
                elif act == "play_song":
                    msg = self._play_song(routed["query"], cfg.get("music_player_preference", "spotify"))
                    self._dbus_call("Say", "(ssi)", (msg, "vibing", 4500))
                    await self._speak_if_allowed(msg, from_voice)
                elif act == "now_playing":
                    np = await asyncio.to_thread(get_now_playing)
                    if np and np.get("title"):
                        art = f"{np['artist']} — " if np.get("artist") else ""
                        msg = f"Сейчас играет: {art}{np['title']} ({np['player']}) 🎵"
                    else:
                        msg = "Сейчас музыка не играет 🔇"
                    self._dbus_call("Say", "(ssi)", (msg, "vibing" if np else "neutral", 5500))
                    await self._speak_if_allowed(msg, from_voice)
                elif act == "sys_stats":
                    cpu = get_cpu_percent()
                    temp = get_cpu_temp_c()
                    used, total = get_ram_gb()
                    ts = f" ({temp}°C)" if temp is not None else ""
                    msg = f"CPU {cpu}%{ts} | RAM {used}/{total} ГБ"
                    self._dbus_call("Say", "(ssi)", (msg, "smart_glasses", 5500))
                    await self._speak_if_allowed(msg, from_voice)
                elif act == "set_volume":
                    msg = set_system_volume(routed["spec"])
                    self._dbus_call("Say", "(ssi)", (msg, "happy", 3000))
                elif act == "set_timer":
                    secs = routed["seconds"]
                    lbl = routed["label"]
                    self._schedule_timer(secs, lbl)
                    msg = f"Поставил таймер на {secs // 60 if secs >= 60 else secs} {'мин' if secs >= 60 else 'сек'}: {lbl} ⏱"
                    self._dbus_call("Say", "(ssi)", (msg, "smart_glasses", 4500))
                    await self._speak_if_allowed(msg, from_voice)
                elif act == "set_power_profile":
                    msg = set_power_profile(routed["mode"])
                    self._dbus_call("Say", "(ssi)", (msg, "happy", 4000))
                    await self._speak_if_allowed(msg, from_voice)
                elif act == "set_brightness":
                    msg = set_brightness(routed["spec"])
                    self._dbus_call("Say", "(ssi)", (msg, "happy", 3000))
                elif act == "set_night_light":
                    msg = set_night_light(routed["enabled"])
                    self._dbus_call("Say", "(ssi)", (msg, "sleepy" if routed["enabled"] else "happy", 3500))
                elif act == "set_dnd":
                    msg = set_dnd(routed["enabled"])
                    self._dbus_call("Say", "(ssi)", (msg, "neutral", 3500))
                elif act == "switch_audio":
                    msg = switch_audio_output(routed.get("target", ""))
                    self._dbus_call("Say", "(ssi)", (msg, "vibing", 3500))
                    await self._speak_if_allowed(msg, from_voice)
                elif act == "route_app_audio":
                    rules = parse_audio_route_spec(routed.get("spec", ""))
                    ok, msg = await asyncio.to_thread(route_app_audio, rules) if rules else (False, "")
                    if ok:
                        self._dbus_call("Say", "(ssi)", (msg, "deal_with_it", 5500))
                        await self._speak_if_allowed(msg, from_voice)
                        return {"ok": True, "zero_token": True}
                    # Fallback to LLM with live `audio` sink-inputs list so it resolves proton/wine/unusual stream names!
                elif act == "take_screenshot":
                    out_png = self._take_user_screenshot()
                    msg = f"Скриншот сохранён: {out_png.name} 📸" if out_png else "Не удалось сделать скриншот."
                    self._dbus_call("Say", "(ssi)", (msg, "happy" if out_png else "skull", 4500))
                elif act == "lock_screen":
                    msg = lock_screen()
                    self._dbus_call("Say", "(ssi)", (msg, "neutral", 2000))
                elif act == "power_action":
                    mode = routed["mode"]
                    labels = {"poweroff": "Выключить компьютер?", "reboot": "Перезагрузить компьютер?", "suspend": "Перевести в спящий режим?"}
                    req_id = str(uuid.uuid4())[:8]
                    fut = self.loop.create_future()
                    self._pending_permissions[req_id] = fut
                    self._dbus_call("AskPermission", "(sssi)", (req_id, labels.get(mode, mode), f"systemctl {mode}", 20))
                    try:
                        decision = await asyncio.wait_for(fut, timeout=22.0)
                    except asyncio.TimeoutError:
                        self._pending_permissions.pop(req_id, None)
                        decision = "deny"
                    if decision == "allow":
                        self._dbus_call("Say", "(ssi)", ("Выполняю! До связи 👋", "sleepy", 2500))
                        await asyncio.sleep(0.8)
                        subprocess.Popen(["systemctl", mode], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    else:
                        self._dbus_call("Say", "(ssi)", ("Отменено!", "happy", 2500))
                elif act == "open_folder":
                    msg = open_folder(routed["target"])
                    self._dbus_call("Say", "(ssi)", (msg, "happy", 3500))
                elif act == "media_control":
                    self._dbus_call("MediaControl", "(s)", (routed["command"],))
                    self._dbus_call("Say", "(ssi)", (routed["say"], routed["emotion"], 3500))
                    await self._speak_if_allowed(routed["say"], from_voice)
                elif act == "switch_workspace":
                    self._dbus_call("SwitchWorkspace", "(s)", (str(routed["target"]),))
                    self._dbus_call("Say", "(ssi)", (routed["say"], routed["emotion"], 3000))
                elif act == "manage_window":
                    ok = self._dbus_call("ManageWindow", "(ss)", (routed["win_action"], routed["query"]))
                    if ok and ok[0]:
                        self._dbus_call("Say", "(ssi)", (routed["say"], routed["emotion"], 3500))
                        await self._speak_if_allowed(routed["say"], from_voice)
                        return {"ok": True, "zero_token": True}
                    # Fallback to lean model with open windows list if Russian/fuzzy name didn't match directly!
                elif act == "launch_app":
                    ok = self._dbus_call("LaunchApp", "(s)", (routed["query"],))
                    if ok and ok[0]:
                        self._dbus_call("Say", "(ssi)", (routed["say"], "happy", 3500))
                        await self._speak_if_allowed(routed["say"], from_voice)
                        return {"ok": True, "zero_token": True}
                    # Fallback to lean model with installed apps list so it can translate Russian name -> English app!
                elif act == "get_weather":
                    msg = await asyncio.to_thread(self.memes.get_weather_summary, cfg)
                    self._dbus_call("Say", "(ssi)", (msg, "smart_glasses", 6500))
                    await self._speak_if_allowed(msg, from_voice)
                    return {"ok": True, "zero_token": True}
                elif act == "open_antigravity":
                    self._launch_or_focus_antigravity(surface=cfg["preferred_agy_surface"])
                    self._dbus_call("Say", "(ssi)", (routed["say"], routed["emotion"], 3500))
                    await self._speak_if_allowed(routed["say"], from_voice)
                elif act == "show_stats":
                    st = self.memory.get_today_stats()
                    msg = f"Сегодня потрачено {st['today_tokens']} токенов. Локально за 0 токенов: {st['zero_token_hits']}!"
                    self._dbus_call("Say", "(ssi)", (msg, "smart_glasses", 6000))
                    await self._speak_if_allowed(msg, from_voice)
                elif act == "trigger_meme":
                    m = (
                        self.memes.pick_by_id(routed["meme_id"], cfg["meme_profanity_mode"])
                        if routed.get("meme_id")
                        else self.memes.pick_meme(routed.get("trigger", "idle"), cfg["meme_profanity_mode"], force=True)
                    )
                    self._trigger_meme_obj(m, cfg)
                elif act == "hide":
                    self._dbus_call("Say", "(ssi)", (routed["say"], routed["emotion"], 1800))
                    await asyncio.sleep(1.2)
                    self._dbus_call("Hide")
                elif act == "peek":
                    self._dbus_call("Peek", "(s)", ("right",))
                    self._dbus_call("Say", "(ssi)", (routed["say"], routed["emotion"], 3500))
                elif act == "perch":
                    self._dbus_call("PerchOnActiveWindow")
                    self._dbus_call("Say", "(ssi)", (routed["say"], routed["emotion"], 3500))
                elif act == "show":
                    self._dbus_call("Show")
                    self._dbus_call("Say", "(ssi)", (routed["say"], routed["emotion"], 3500))
                elif act == "set_tts_mode":
                    self.cfg_reader.set_string("tts-mode", routed["mode"])
                    self._dbus_call("Say", "(ssi)", (routed["say"], routed["emotion"], 3500))
                    return {"ok": True, "zero_token": True}
                else:
                    return {"ok": True, "zero_token": True}
                if act not in ("launch_app", "manage_window", "route_app_audio"):
                    return {"ok": True, "zero_token": True}

        # 2. Lean LLM call (Gemini Flash-Lite) with live desktop context (installed apps & windows when relevant)
        self._dbus_call("SetStatus", "(s)", ("thinking",))
        self.memory.append_message("user", text)

        # Strictly On-Demand context: casual chat sends 0 extra system tokens!
        low = text.lower()
        needed = detect_needed_topics(text)
        ctx_parts = []
        for topic in needed[:3]:
            chunk = await asyncio.to_thread(inspect_topic, topic, self._desktop_state, self._dbus_call)
            if chunk:
                ctx_parts.append(chunk)

        # On-Demand Vision: take temporary screenshot ONLY when user explicitly asks to look at the screen
        vision_path: Optional[Path] = None
        if any(k in low for k in ("посмотри на экран", "глянь на экран", "что на экране", "что тут за ошибка", "видишь экран", "look at my screen")):
            vision_path = self._capture_temp_vision_screenshot()

        extra_ctx = "\n".join(ctx_parts)
        reply = await asyncio.to_thread(self.llm.chat, text, cfg, extra_ctx, vision_path)
        if vision_path:
            vision_path.unlink(missing_ok=True)

        # True model-driven On-Demand Inspect: if model requested a sensor it didn't have, fetch ONLY that and answer!
        if reply.get("action") == "inspect" and reply.get("action_arg"):
            req_topic = str(reply["action_arg"]).strip().lower()
            v2_path: Optional[Path] = None
            if req_topic == "screen":
                v2_path = self._capture_temp_vision_screenshot()
                inspected = "Скриншот экрана прикреплён."
            elif req_topic == "weather":
                inspected = await asyncio.to_thread(self.memes.get_weather_summary, cfg)
            else:
                inspected = await asyncio.to_thread(inspect_topic, req_topic, self._desktop_state, self._dbus_call)
            follow_ctx = f"{extra_ctx}\n{inspected}".strip()
            reply = await asyncio.to_thread(self.llm.chat, text, cfg, follow_ctx, v2_path)
            if v2_path:
                v2_path.unlink(missing_ok=True)

        self._dbus_call("SetStatus", "(s)", ("online",))

        say_text = reply.get("say") or "..."
        emotion = reply.get("emotion") or "happy"
        self.memory.append_message("assistant", say_text)

        if cfg.get("memory_auto_extract", True) and reply.get("fact"):
            self.memory.add_fact(str(reply["fact"]))

        action = reply.get("action")
        action_arg = str(reply.get("action_arg") or "").strip()

        if action == "get_weather":
            w_msg = await asyncio.to_thread(self.memes.get_weather_summary, cfg)
            say_text = w_msg
            emotion = "smart_glasses"

        self._dbus_call("Say", "(ssi)", (say_text, emotion, 7000))
        await self._speak_if_allowed(say_text, from_voice)

        if action == "hide":
            await asyncio.sleep(2.0)
            self._dbus_call("Hide")
        elif action == "peek":
            self._dbus_call("Peek", "(s)", ("right",))
        elif action == "perch":
            self._dbus_call("PerchOnActiveWindow")
        elif action == "resume_last_chat":
            await self._resume_last_chat(from_voice)
        elif action == "delegate_agy":
            await self._delegate_to_agy(action_arg or text, from_voice, cfg)
        elif action == "launch_app" and action_arg:
            self._dbus_call("LaunchApp", "(s)", (action_arg,))
        elif action == "focus_window" and action_arg:
            self._dbus_call("ManageWindow", "(ss)", ("focus", action_arg))
        elif action == "close_window":
            self._dbus_call("ManageWindow", "(ss)", ("close", action_arg))
        elif action == "minimize_window":
            self._dbus_call("ManageWindow", "(ss)", ("minimize", action_arg))
        elif action == "switch_workspace":
            self._dbus_call("SwitchWorkspace", "(s)", (action_arg or "next",))
        elif action == "play_song" and action_arg:
            self._play_song(action_arg, cfg.get("music_player_preference", "spotify"))
        elif action == "set_volume" and action_arg:
            set_system_volume(action_arg)
        elif action == "switch_audio":
            switch_audio_output(action_arg)
        elif action == "route_app_audio" and action_arg:
            rules = parse_audio_route_spec(action_arg)
            if rules:
                await asyncio.to_thread(route_app_audio, rules)
        elif action == "set_power_profile" and action_arg:
            set_power_profile(action_arg)
        elif action == "set_brightness" and action_arg:
            set_brightness(action_arg)
        elif action == "set_night_light":
            set_night_light(action_arg.lower() not in ("false", "0", "off", "выкл"))
        elif action == "set_dnd":
            set_dnd(action_arg.lower() not in ("false", "0", "off", "выкл"))
        elif action == "take_screenshot":
            self._take_user_screenshot()
        elif action == "lock_screen":
            lock_screen()
        elif action == "open_folder":
            open_folder(action_arg)
        elif action == "copy_to_clipboard" and action_arg:
            self._dbus_call("SetClipboard", "(s)", (action_arg,))
        elif action == "set_timer" and action_arg:
            parts = action_arg.split("|", 1)
            try:
                self._schedule_timer(int(parts[0]), parts[1] if len(parts) > 1 else "Время вышло!")
            except Exception:
                pass
        elif action == "media_play":
            self._dbus_call("MediaControl", "(s)", ("Play",))
        elif action == "media_pause":
            self._dbus_call("MediaControl", "(s)", ("Pause",))
        elif action == "media_next":
            self._dbus_call("MediaControl", "(s)", ("Next",))
        elif action == "media_prev":
            self._dbus_call("MediaControl", "(s)", ("Previous",))
        elif action == "ws_next":
            self._dbus_call("SwitchWorkspace", "(s)", ("next",))
        elif action == "ws_prev":
            self._dbus_call("SwitchWorkspace", "(s)", ("prev",))

        return {"ok": True, "reply": reply}

    async def _delegate_to_agy(self, task: str, from_voice: bool, cfg: Dict[str, Any]) -> None:
        if not cfg.get("allow_agy_commands", True):
            self._dbus_call("Say", "(ssi)", ("Выполнение команд через agy отключено в настройках ⚙", "sus", 4500))
            return
        self._dbus_call("SetStatus", "(s)", ("thinking",))
        self._dbus_call("Say", "(ssi)", ("Передал задачу в agy, выполняю... ⚡", "thinking", 15000))
        last_agy = self.memory.get_last_antigravity_session()
        cwd = last_agy.get("workspace_path") if (last_agy and last_agy.get("workspace_path") and Path(last_agy["workspace_path"]).exists()) else str(Path.home())

        def run_agy():
            agy_prompt = (
                "[Системная инструкция: ты выполняешь поручение от десктопного аватара Antigravity. "
                "Отвечай строго на русском языке, максимально кратко (1-2 предложения без markdown), сразу по сути. "
                "Если указан путь к файлу — открой/прочитай его и кратко опиши содержимое или сделай что просят.]\n"
                f"Задача: {task}"
            )
            try:
                proc = subprocess.run(
                    ["agy", "-p", agy_prompt, "--effort", "low", "--output-format", "text"],
                    cwd=cwd,
                    capture_output=True,
                    text=True,
                    timeout=90,
                    check=False,
                )
                return proc.returncode, (proc.stdout or proc.stderr or "").strip()
            except Exception as e:
                return 1, str(e)

        code, out = await asyncio.to_thread(run_agy)
        self._dbus_call("SetStatus", "(s)", ("online",))
        if code == 0 and out:
            non_empty = [ln.strip() for ln in out.splitlines() if ln.strip()]
            short = " ".join(non_empty[:3])[:220]
            self._dbus_call("Say", "(ssi)", (short, "deal_with_it", 8000))
            await self._speak_if_allowed(short, from_voice)
        else:
            non_empty = [ln.strip() for ln in out.splitlines() if ln.strip()]
            err = (non_empty[0][:120] if non_empty else "Не удалось выполнить через agy (проверь вход в agy CLI).")
            self._dbus_call("Say", "(ssi)", (err, "skull", 6000))

    async def _resume_last_chat(self, from_voice: bool = False) -> None:
        cfg = self.cfg_reader.get_all()
        self.memory.scan_local_antigravity_brains()
        last_agy = self.memory.get_last_antigravity_session()
        avatar_summary = self.memory.get_chat_summary()

        if last_agy:
            topic = last_agy.get("last_user_input") or Path(last_agy.get("workspace_path") or "").name or "прошлая задача"
            msg = f"Продолжаем! В прошлый раз остановились на: «{topic[:70]}»."
            self._dbus_call("Say", "(ssi)", (msg, "smart_glasses", 6500))
            await self._speak_if_allowed(msg, from_voice)
            self._launch_or_focus_antigravity(
                workspace=last_agy.get("workspace_path") or "",
                surface=last_agy.get("surface") or cfg["preferred_agy_surface"],
            )
        elif avatar_summary:
            msg = f"В прошлый раз мы болтали про: {avatar_summary[:90]}. Продолжаем!"
            self._dbus_call("Say", "(ssi)", (msg, "happy", 6500))
            await self._speak_if_allowed(msg, from_voice)
        else:
            msg = "История пока чистая — начинаем с чистого листа!"
            self._dbus_call("Say", "(ssi)", (msg, "happy", 4500))
            await self._speak_if_allowed(msg, from_voice)

    # ---- Shell D-Bus signal handler ----
    async def _handle_shell_signal(self, name: str, args: tuple) -> None:
        cfg = self.cfg_reader.get_all()

        if name == "VoiceTriggerPressed":
            if self.speech.is_recording():
                self._dbus_call("SetStatus", "(s)", ("thinking",))
                wav, peak = self.speech.stop_recording()
                if not wav:
                    self._dbus_call("SetStatus", "(s)", ("online",))
                    self._dbus_call("Say", "(ssi)", ("Слишком короткая запись, зажми/поговори чуть дольше 🎙", "confused", 3200))
                    return
                if peak < 0.008:
                    wav.unlink(missing_ok=True)
                    self._dbus_call("SetStatus", "(s)", ("online",))
                    self._dbus_call("Say", "(ssi)", ("Микрофон молчит (тишина). Проверь вход звука в GNOME 🎙", "sus", 4000))
                    return
                if cfg.get("stt_engine") == "gemini-api" and cfg.get("api_key"):
                    text, pt, ot = await asyncio.to_thread(
                        self.speech.transcribe_gemini_api,
                        wav,
                        cfg["api_key"],
                        cfg.get("ai_model") or "gemini-2.5-flash-lite",
                        cfg["stt_language"],
                    )
                    if pt or ot:
                        self.memory.record_tokens(prompt_tokens=pt, output_tokens=ot)
                else:
                    text = await asyncio.to_thread(
                        self.speech.transcribe,
                        wav,
                        cfg["stt_model"],
                        cfg["stt_language"],
                        cfg["compute_device"],
                    )
                self._dbus_call("SetStatus", "(s)", ("online",))
                if text:
                    await self._handle_user_input(text, from_voice=True)
                else:
                    self._dbus_call("Say", "(ssi)", ("Не расслышал слова, повтори чуть чётче 🎙", "confused", 3200))
            else:
                if self.speech.start_recording():
                    self._dbus_call("SetStatus", "(s)", ("listening",))
                    self._dbus_call("Say", "(ssi)", ("Слушаю... нажми ещё раз чтобы отправить 🎙", "happy", 15000))
                else:
                    self._dbus_call("Say", "(ssi)", ("Не найден parec / pw-record для микрофона", "skull", 4000))

        elif name == "TextSubmitted":
            text = args[0] if args else ""
            if text:
                await self._handle_user_input(text, from_voice=False)

        elif name == "PermissionResolved":
            req_id, decision = args[0], args[1]
            fut = self._pending_permissions.pop(req_id, None)
            if fut and not fut.done():
                fut.set_result(decision)

        elif name == "QuestionAnswered":
            req_id, answer = args[0], args[1]
            fut = self._pending_questions.pop(req_id, None)
            if fut and not fut.done():
                fut.set_result(answer)

        elif name == "ResumeSessionRequested":
            sess_id, source = args[0], args[1]
            if source == "avatar":
                self.memory.current_chat_id = sess_id
                summary = self.memory.get_chat_summary(sess_id)
                self._dbus_call("Say", "(ssi)", (f"Переключился на чат: {summary[:85] or sess_id}", "happy", 5000))
            else:
                self._launch_or_focus_antigravity(surface=source)

        elif name == "DesktopEvent":
            evt = args[0]
            payload = {}
            try:
                payload = json.loads(args[1]) if len(args) > 1 else {}
            except Exception:
                pass
            if evt == "context_changed":
                self._desktop_state = payload
            elif evt == "game_mode":
                self._game_mode = bool(payload.get("active", False))
                if self._game_mode:
                    self.speech.force_unload_stt()
            elif evt == "rapid_poke":
                m = self.memes.pick_meme("rapid_poke", cfg["meme_profanity_mode"], force=True)
                self._trigger_meme_obj(m, cfg)
            elif evt == "avatar_shaken":
                m = self.memes.on_shaken(cfg)
                self._trigger_meme_obj(m, cfg)
            elif evt == "wallpaper_changed":
                m = self.memes.on_wallpaper_changed(cfg)
                self._trigger_meme_obj(m, cfg)
            elif evt == "window_opened":
                async def _delayed_window_meme(info_copy):
                    await asyncio.sleep(2.2)
                    # Never overwrite an active reply/permission bubble (e.g. when avatar itself just launched the window!)
                    if self._game_mode or time.time() < self._busy_bubble_until:
                        return
                    cur_cfg = self.cfg_reader.get_all()
                    m = self.memes.on_window_opened(info_copy, cur_cfg)
                    self._trigger_meme_obj(m, cur_cfg)

                asyncio.create_task(_delayed_window_meme(dict(payload)))
            elif evt == "open_dropzone":
                dz = SCRIPT_DIR / "drop_zone.py"
                if dz.exists():
                    subprocess.Popen(["/usr/bin/python3", str(dz)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif evt == "dnd_state":
                if payload.get("active"):
                    w = int(payload.get("width", 144))
                    h = int(payload.get("height", 144))
                    self._send_drop_catcher_cmd(f"SHOW {w} {h}")
                else:
                    self._send_drop_catcher_cmd("HIDE")
            elif evt == "manual_meme":
                m = self.memes.pick_meme("idle", cfg["meme_profanity_mode"], force=True)
                self._trigger_meme_obj(m, cfg)
            elif evt == "mpris_changed" and payload.get("playing"):
                m = self.memes.pick_meme("music", cfg["meme_profanity_mode"], min_cooldown_sec=90.0)
                self._trigger_meme_obj(m, cfg)

    # ---- Unix Socket API for Antigravity Plugin (MCP + Hooks) ----
    async def _handle_socket_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            raw = await asyncio.wait_for(reader.readline(), timeout=100.0)
            if not raw:
                return
            req = json.loads(raw.decode("utf-8"))
            resp = await self._dispatch_rpc(req)
            writer.write((json.dumps(resp, ensure_ascii=False) + "\n").encode("utf-8"))
            await writer.drain()
        except Exception as e:
            try:
                writer.write((json.dumps({"ok": False, "error": str(e)}) + "\n").encode("utf-8"))
                await writer.drain()
            except Exception:
                pass
        finally:
            writer.close()

    async def _dispatch_rpc(self, req: Dict[str, Any]) -> Dict[str, Any]:
        cfg = self.cfg_reader.get_all()
        op = req.get("op", "")

        if op == "express":
            text = req.get("text", "")
            emotion = req.get("emotion", "happy")
            meme_id = req.get("meme_id")
            if meme_id:
                m = self.memes.pick_by_id(meme_id, cfg["meme_profanity_mode"])
                if m:
                    if text:
                        m["caption"] = text
                    self._trigger_meme_obj(m, cfg)
                    return {"ok": True}
            self._dbus_call("Say", "(ssi)", (text, emotion, int(req.get("duration_ms", 6500))))
            if req.get("speak"):
                await self._speak_if_allowed(text, from_voice=False, force_speak=True)
            return {"ok": True}

        if op == "move":
            mode = req.get("mode", "show")
            if mode == "show":
                self._dbus_call("Show")
            elif mode == "hide":
                self._dbus_call("Hide")
            elif mode == "peek":
                self._dbus_call("Peek", "(s)", (req.get("side", "right"),))
            elif mode == "perch":
                self._dbus_call("PerchOnActiveWindow")
            elif mode == "move_to":
                self._dbus_call("MoveTo", "(ii)", (int(req.get("x", 300)), int(req.get("y", 300))))
            elif mode == "point_at":
                label = req.get("label", "")
                if req.get("ui_element_query"):
                    found = await asyncio.to_thread(find_ui_element, req["ui_element_query"])
                    if found:
                        self._dbus_call("PointAt", "(iisi)", (found["x"], found["y"], label or found["name"], 6500))
                        return {"ok": True, "located": found}
                if req.get("window_title"):
                    ok = self._dbus_call("PointAtWindow", "(ss)", (req["window_title"], label))
                    return {"ok": bool(ok and ok[0])}
                if req.get("x") is not None and req.get("y") is not None:
                    self._dbus_call("PointAt", "(iisi)", (int(req["x"]), int(req["y"]), label, 6500))
                    return {"ok": True}
                return {"ok": False, "error": "Target not found"}
            return {"ok": True}

        if op == "ask_choice":
            req_id = str(uuid.uuid4())[:8]
            fut = self.loop.create_future()
            self._pending_questions[req_id] = fut
            opts = req.get("options") or ["Да", "Нет"]
            self._dbus_call("AskQuestion", "(sss)", (req_id, req.get("question", ""), json.dumps(opts, ensure_ascii=False)))
            if req.get("speak"):
                await self._speak_if_allowed(req.get("question", ""), from_voice=False, force_speak=True)
            try:
                ans = await asyncio.wait_for(fut, timeout=float(req.get("timeout_sec", 45)))
                return {"ok": True, "answer": ans}
            except asyncio.TimeoutError:
                self._pending_questions.pop(req_id, None)
                return {"ok": False, "answer": "timeout"}

        if op == "memory":
            action = req.get("action", "read")
            if action == "save" and req.get("content"):
                self.memory.add_fact(req["content"])
                return {"ok": True}
            return {
                "ok": True,
                "facts": self.memory.get_facts(10),
                "recent_sessions": self.memory.list_recent_sessions(6),
                "token_stats": self.memory.get_today_stats(),
            }

        if op == "drop_payload":
            paths = list(req.get("paths") or [])
            drop_text = (req.get("text") or "").strip()

            # If drop_text is actually a file:// URI or local file path (common when Nautilus drops as text), convert to Path!
            if not paths and drop_text:
                first_line = drop_text.splitlines()[0].strip()
                if first_line.startswith("file://"):
                    cand = Path(urllib.parse.unquote(first_line[7:]))
                    if cand.exists():
                        paths.append(str(cand))
                elif first_line.startswith("/") and Path(first_line).exists():
                    paths.append(first_line)

            if paths:
                p = Path(paths[0])
                is_temp = bool(req.get("temp_file", False))
                ext = p.suffix.lower()
                if p.exists() and (ext in (".png", ".jpg", ".jpeg", ".webp", ".gif") or (ext == ".pdf" and p.stat().st_size < 4 * 1024 * 1024)):
                    self._dbus_call("SetStatus", "(s)", ("thinking",))
                    kind_word = "PDF-документ" if ext == ".pdf" else "картинку"
                    reply = await asyncio.to_thread(
                        self.llm.chat,
                        f"Пользователь перетащил {kind_word} {p.name}. Коротко опиши на русском, что там, или помоги.",
                        cfg,
                        "",
                        p,
                    )
                    if is_temp:
                        p.unlink(missing_ok=True)
                    self._dbus_call("SetStatus", "(s)", ("online",))
                    say_t = reply.get("say") or "Классный файл!"
                    self._dbus_call("Say", "(ssi)", (say_t, reply.get("emotion") or "smart_glasses", 8000))
                    await self._speak_if_allowed(say_t, from_voice=False)
                    return {"ok": True}
                if p.exists():
                    raw_bytes = p.read_bytes()[:4096]
                    is_binary = b"\x00" in raw_bytes
                    if is_binary:
                        size_kb = round(p.stat().st_size / 1024, 1)
                        prompt = f"Пользователь перетащил бинарный файл {p.name} ({size_kb} КБ, путь: {p}). Скажи кратко что это за формат и чем помочь."
                    else:
                        snippet = raw_bytes.decode("utf-8", errors="ignore")[:1200]
                        prompt = f"Пользователь перетащил файл {p.name} ({p}). Начало содержимого:\n{snippet}\nКратко опиши на русском, что в этом файле."
                    await self._handle_user_input(prompt, from_voice=False)
                    return {"ok": True}
            if drop_text:
                await self._handle_user_input(f"Глянь вот это: {drop_text[:500]}", from_voice=False)
                return {"ok": True}
            return {"ok": False}

        if op == "desktop_control":
            sub = req.get("action", "")
            target = str(req.get("target") or "")
            if sub == "switch_workspace":
                ok = self._dbus_call("SwitchWorkspace", "(s)", (target or "next",))
                return {"ok": bool(ok and ok[0])}
            if sub == "launch_app":
                ok = self._dbus_call("LaunchApp", "(s)", (target,))
                return {"ok": bool(ok and ok[0])}
            if sub == "media":
                ok = self._dbus_call("MediaControl", "(s)", (target or "PlayPause",))
                return {"ok": bool(ok and ok[0])}
            if sub in ("focus", "minimize", "maximize", "close"):
                ok = self._dbus_call("ManageWindow", "(ss)", (sub, target))
                return {"ok": bool(ok and ok[0])}
            return {"ok": False, "error": f"Unknown desktop_control action: {sub}"}

        if op == "screenshot":
            out = Path("/tmp/ag_avatar_mcp_shot.png")
            ok = self._dbus_call("TakeScreenshot", "(s)", (str(out),))
            if ok and ok[0] and out.exists():
                raw_state = self._dbus_call("GetDesktopState")
                st = json.loads(raw_state[0]) if raw_state and raw_state[0] else self._desktop_state
                return {
                    "ok": True,
                    "path": str(out),
                    "stage_width": st.get("stage_width"),
                    "stage_height": st.get("stage_height"),
                    "monitors": st.get("monitors", []),
                }
            return {"ok": False, "error": "Failed to capture screenshot via Shell.Screenshot"}

        if op == "state":
            raw_state = self._dbus_call("GetDesktopState")
            st = json.loads(raw_state[0]) if raw_state and raw_state[0] else self._desktop_state
            return {"ok": True, "desktop": st, "token_stats": self.memory.get_today_stats()}

        # ---- 0-Token Antigravity Hooks ----
        if op == "hook_session_start":
            self.memory.upsert_antigravity_session(
                conversation_id=req.get("conversation_id", ""),
                workspace_path=req.get("workspace", ""),
                last_user_input=req.get("last_user_input", ""),
                status="active",
            )
            self.memory.record_tokens(zero_token_hit=True)
            return {"ok": True}

        if op == "hook_pre_tool":
            self._active_tool_started_ts = time.time()
            self._wait_meme_sent = False
            mode = cfg.get("permission_bubble_mode", "risky")
            if mode == "off":
                return {"decision": "ask"}

            tool_name = req.get("tool_name", "")
            summary = req.get("summary", tool_name)
            detail = req.get("detail", "")
            is_risky = bool(req.get("is_risky", False))

            if mode == "risky" and not is_risky:
                return {"decision": "ask"}

            if mode == "notify-only":
                self._dbus_call("Say", "(ssi)", (f"Нужно разрешение: {summary[:80]} 👀", "permission", 6000))
                self.memory.record_tokens(zero_token_hit=True)
                return {"decision": "ask"}

            # Interactive permission bubble!
            timeout_sec = int(cfg.get("permission_timeout_sec", 25))
            req_id = str(uuid.uuid4())[:8]
            fut = self.loop.create_future()
            self._pending_permissions[req_id] = fut
            self._dbus_call("AskPermission", "(sssi)", (req_id, summary[:110], detail[:160], timeout_sec))
            self.memory.record_tokens(zero_token_hit=True)
            try:
                decision = await asyncio.wait_for(fut, timeout=timeout_sec + 2)
                return {"decision": decision}
            except asyncio.TimeoutError:
                self._pending_permissions.pop(req_id, None)
                return {"decision": "ask"}

        if op == "hook_post_tool":
            self._active_tool_started_ts = 0.0
            self._wait_meme_sent = False
            is_err = bool(req.get("error"))
            cmd = req.get("command", "")
            m = self.memes.on_tool_result(is_err, cmd, cfg)
            self._trigger_meme_obj(m, cfg)
            return {"ok": True}

        if op == "hook_stop":
            self._active_tool_started_ts = 0.0
            self._wait_meme_sent = False
            self.memory.upsert_antigravity_session(
                conversation_id=req.get("conversation_id", ""),
                workspace_path=req.get("workspace", ""),
                last_user_input=req.get("last_user_input", ""),
                status=req.get("reason", "done"),
            )
            if req.get("error"):
                m = self.memes.pick_meme("error", cfg["meme_profanity_mode"], min_cooldown_sec=10.0)
                self._trigger_meme_obj(m, cfg)
            elif cfg.get("memes_on_success", True) and req.get("reason") == "NO_TOOL_CALL":
                m = self.memes.pick_meme("success", cfg["meme_profanity_mode"], min_cooldown_sec=20.0)
                self._trigger_meme_obj(m, cfg)
            return {"ok": True}

        return {"ok": False, "error": f"Unknown op: {op}"}

    async def _background_maintenance_loop(self) -> None:
        while True:
            await asyncio.sleep(5)
            if self._game_mode:
                continue
            cfg = self.cfg_reader.get_all()

            # 1. Unload Whisper model from RAM/VRAM when idle
            self.speech.maybe_unload_stt(cfg.get("stt_unload_minutes", 5))

            # 2. Zhdun waiting meme if a tool has been running >15s
            if (
                self._active_tool_started_ts > 0
                and not self._wait_meme_sent
                and cfg.get("memes_on_wait", True)
                and (time.time() - self._active_tool_started_ts) > 15.0
            ):
                self._wait_meme_sent = True
                m = self.memes.pick_meme("wait", cfg["meme_profanity_mode"], min_cooldown_sec=15.0)
                self._trigger_meme_obj(m, cfg)

            # 3. Hourly 0-token weather reaction
            if self._desktop_state.get("visible", False):
                wm = await asyncio.to_thread(self.memes.check_weather_meme, cfg)
                if wm:
                    self._trigger_meme_obj(wm, cfg)

            # 4. Idle random/contextual meme (0 tokens!) — never interrupt an active reply bubble
            if time.time() >= self._busy_bubble_until:
                m = self.memes.maybe_idle_meme(self._desktop_state, cfg)
                if m:
                    self._trigger_meme_obj(m, cfg)

    async def run(self) -> None:
        self.loop = asyncio.get_running_loop()
        self._start_glib_dbus_thread()

        if SOCKET_PATH.exists():
            try:
                SOCKET_PATH.unlink()
            except Exception:
                pass

        server = await asyncio.start_unix_server(self._handle_socket_client, path=str(SOCKET_PATH))
        os.chmod(SOCKET_PATH, 0o600)
        maint_task = asyncio.create_task(self._background_maintenance_loop())

        stop_event = asyncio.Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                self.loop.add_signal_handler(sig, stop_event.set)
            except NotImplementedError:
                pass

        async with server:
            await stop_event.wait()

        maint_task.cancel()
        if self._drop_catcher_proc:
            try:
                self._send_drop_catcher_cmd("QUIT")
                self._drop_catcher_proc.terminate()
            except Exception:
                pass
        try:
            SOCKET_PATH.unlink(missing_ok=True)
        except Exception:
            pass


if __name__ == "__main__":
    asyncio.run(AvatarDaemon().run())
