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
                "stt_model": "base",
                "stt_language": "ru",
                "stt_unload_minutes": 5,
                "tts_engine": "edge-tts",
                "tts_voice": "ru-RU-DmitryNeural",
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
            "stt_model": s.get_string("stt-model"),
            "stt_language": s.get_string("stt-language"),
            "stt_unload_minutes": s.get_int("stt-unload-minutes"),
            "tts_engine": s.get_string("tts-engine"),
            "tts_voice": s.get_string("tts-voice"),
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

    # ---- D-Bus helpers ----
    def _dbus_call(self, method: str, sig: Optional[str] = None, args: tuple = ()) -> Any:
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
            )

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
                if act not in ("launch_app", "manage_window"):
                    return {"ok": True, "zero_token": True}

        # 2. Lean LLM call (Gemini Flash-Lite) with live desktop context (installed apps & windows when relevant)
        self._dbus_call("SetStatus", "(s)", ("thinking",))
        self.memory.append_message("user", text)

        extra_ctx = ""
        low = text.lower()
        if any(k in low for k in ("открой", "запусти", "прилож", "программ", "окн", "переключ", "закрой", "сверни", "open", "launch", "app")):
            apps_raw = self._dbus_call("ListApps")
            wins_raw = self._dbus_call("ListWindows")
            apps_list = json.loads(apps_raw[0]) if (apps_raw and apps_raw[0]) else []
            wins_list = json.loads(wins_raw[0]) if (wins_raw and wins_raw[0]) else []
            win_titles = [w.get("wm_class") or w.get("title") for w in wins_list if w.get("wm_class") or w.get("title")]
            extra_ctx = f"Установленные приложения: {', '.join(apps_list[:35])}. Открытые окна: {', '.join(win_titles[:12])}."

        reply = await asyncio.to_thread(self.llm.chat, text, cfg, extra_ctx)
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
            try:
                proc = subprocess.run(
                    ["agy", "-p", task, "--effort", "low", "--output-format", "text"],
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
            short = out.splitlines()[0][:130]
            self._dbus_call("Say", "(ssi)", (short, "deal_with_it", 7500))
            await self._speak_if_allowed(short, from_voice)
        else:
            err = (out.splitlines()[0][:110] if out else "Не удалось выполнить через agy (проверь вход в agy CLI).")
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
                m = self.memes.on_window_opened(payload, cfg)
                self._trigger_meme_obj(m, cfg)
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

            # 4. Idle random/contextual meme (0 tokens!)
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
        try:
            SOCKET_PATH.unlink(missing_ok=True)
        except Exception:
            pass


if __name__ == "__main__":
    asyncio.run(AvatarDaemon().run())
