#!/usr/bin/env python3
"""On-demand zero-token system telemetry, controls, MPRIS metadata, audio routing, and smart playback."""

import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import urllib.parse
from typing import Any, Callable, Dict, List, Optional, Tuple


_prev_cpu: Optional[Tuple[int, int]] = None


def get_cpu_percent() -> int:
    global _prev_cpu
    try:
        parts = Path("/proc/stat").read_text().splitlines()[0].split()[1:]
        vals = [int(x) for x in parts[:8]]
        idle = vals[3] + vals[4]
        total = sum(vals)
        if _prev_cpu is None:
            _prev_cpu = (idle, total)
            load1 = os.getloadavg()[0]
            cpus = os.cpu_count() or 1
            return min(100, int(round((load1 / cpus) * 100)))
        prev_idle, prev_total = _prev_cpu
        _prev_cpu = (idle, total)
        dt = total - prev_total
        if dt <= 0:
            return 0
        return max(0, min(100, int(round((1.0 - (idle - prev_idle) / dt) * 100))))
    except Exception:
        return 0


def get_cpu_temp_c() -> Optional[int]:
    try:
        for hw in Path("/sys/class/hwmon").iterdir():
            name_f = hw / "name"
            name = name_f.read_text().strip().lower() if name_f.exists() else ""
            if any(k in name for k in ("k10temp", "coretemp", "zenpower", "acpitz")):
                t_file = hw / "temp1_input"
                if t_file.exists():
                    val = int(t_file.read_text().strip())
                    if val > 1000:
                        return val // 1000
    except Exception:
        pass
    return None


def get_ram_gb() -> Tuple[float, float]:
    try:
        mem = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                mem[k.strip()] = int(v.strip().split()[0])
        total = mem.get("MemTotal", 0) / (1024 * 1024)
        avail = mem.get("MemAvailable", 0) / (1024 * 1024)
        return (round(total - avail, 1), round(total, 1))
    except Exception:
        return (0.0, 0.0)


def get_top_ram_processes(limit: int = 3) -> str:
    try:
        out = subprocess.run(
            ["ps", "-eo", "comm,%mem,%cpu", "--sort=-%mem"],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
        lines = [l.strip() for l in (out.stdout or "").splitlines()[1 : limit + 1] if l.strip()]
        return ", ".join(lines)
    except Exception:
        return ""


def get_battery_str() -> str:
    try:
        for bat in Path("/sys/class/power_supply").glob("BAT*"):
            cap = (bat / "capacity").read_text().strip()
            status = (bat / "status").read_text().strip()
            tag = "⚡" if status.lower() in ("charging", "full") else "🔋"
            return f"{tag}{cap}%"
    except Exception:
        pass
    return ""


def get_gpu_and_power_str() -> str:
    parts = []
    if shutil.which("powerprofilesctl"):
        try:
            p = subprocess.run(["powerprofilesctl", "get"], capture_output=True, text=True, timeout=1.2, check=False).stdout.strip()
            if p:
                parts.append(f"Профиль: {p}")
        except Exception:
            pass
    if shutil.which("supergfxctl"):
        try:
            g = subprocess.run(["supergfxctl", "-g"], capture_output=True, text=True, timeout=1.2, check=False).stdout.strip()
            if g:
                parts.append(f"GPU: {g}")
        except Exception:
            pass
    return ", ".join(parts)


def get_disk_str() -> str:
    try:
        u = shutil.disk_usage(str(Path.home()))
        free_gb = round(u.free / (1024**3), 1)
        total_gb = round(u.total / (1024**3), 1)
        pct = int(round((u.used / u.total) * 100))
        return f"Диск: свободно {free_gb} ГБ из {total_gb} ГБ (занято {pct}%)"
    except Exception:
        return "Не удалось прочитать диск."


def get_network_str() -> str:
    ping_ms = "нет ответа"
    try:
        out = subprocess.run(["ping", "-c", "1", "-W", "1", "1.1.1.1"], capture_output=True, text=True, timeout=2.0, check=False)
        m = re.search(r"time=([0-9.]+)\s*ms", out.stdout or "")
        if m:
            ping_ms = f"{m.group(1)} мс"
    except Exception:
        pass
    return f"Сеть: пинг до 1.1.1.1 = {ping_ms}"


def get_bluetooth_batteries() -> str:
    if not shutil.which("upower"):
        return "upower не найден."
    try:
        out = subprocess.run(["upower", "-d"], capture_output=True, text=True, timeout=2.0, check=False).stdout or ""
        devices = []
        model = ""
        pct = ""
        for line in out.splitlines():
            s = line.strip()
            if s.startswith("Device:"):
                if model and pct:
                    devices.append(f"{model}: {pct}")
                model, pct = "", ""
            elif s.startswith("model:"):
                model = s.split(":", 1)[1].strip()
            elif s.startswith("percentage:"):
                pct = s.split(":", 1)[1].strip()
        if model and pct:
            devices.append(f"{model}: {pct}")
        return "Устройства: " + (", ".join(devices[:5]) if devices else "нет данных")
    except Exception:
        return "Не удалось прочитать заряд устройств."


def get_recent_downloads(limit: int = 3) -> Tuple[str, Optional[Path]]:
    for cand in (Path.home() / "Downloads", Path.home() / "Загрузки"):
        if cand.exists():
            files = sorted([p for p in cand.iterdir() if p.is_file()], key=lambda p: p.stat().st_mtime, reverse=True)
            if files:
                names = ", ".join(f.name for f in files[:limit])
                return (f"Последние загрузки ({cand.name}): {names}", files[0])
            return (f"Папка {cand.name} пуста.", None)
    return ("Папка загрузок не найдена.", None)


def get_volume_str() -> str:
    if not shutil.which("wpctl"):
        return ""
    try:
        out = subprocess.run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], capture_output=True, text=True, timeout=1.0, check=False)
        txt = (out.stdout or "").strip()
        m = re.search(r"Volume:\s*([0-9.]+)", txt)
        if m:
            pct = int(round(float(m.group(1)) * 100))
            muted = " (mute)" if "MUTED" in txt else ""
            return f"{pct}%{muted}"
    except Exception:
        pass
    return ""


def set_system_volume(spec: str) -> str:
    if not shutil.which("wpctl"):
        return "Не найден wpctl для управления звуком."
    s = (spec or "").strip().lower()
    if s in ("up", "louder", "громче", "+"):
        subprocess.run(["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "10%+"], check=False)
    elif s in ("down", "quieter", "тише", "-"):
        subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "10%-"], check=False)
    elif s in ("mute", "unmute", "toggle"):
        subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"], check=False)
    else:
        m = re.search(r"(\d+)", s)
        if m:
            pct = max(0, min(100, int(m.group(1))))
            subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{pct}%"], check=False)
            subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"], check=False)
    vol = get_volume_str()
    return f"Громкость: {vol or 'обновлена'} 🔊"


def _get_sinks_detailed() -> List[Dict[str, str]]:
    """Parse PipeWire/PulseAudio output sinks with human-readable descriptions."""
    if not shutil.which("pactl"):
        return []
    try:
        out = subprocess.run(["pactl", "list", "sinks"], capture_output=True, text=True, timeout=1.5, check=False).stdout or ""
    except Exception:
        return []
    sinks: List[Dict[str, str]] = []
    cur: Dict[str, str] = {}
    for line in out.splitlines():
        s = line.strip()
        if s.startswith("Sink #"):
            if cur.get("name"):
                sinks.append(cur)
            cur = {"id": s.split("#", 1)[1].strip(), "name": "", "description": ""}
        elif s.startswith("Name:"):
            cur["name"] = s.split(":", 1)[1].strip()
        elif s.startswith("Description:"):
            cur["description"] = s.split(":", 1)[1].strip()
    if cur.get("name"):
        sinks.append(cur)
    return sinks


def _get_sink_inputs_detailed() -> List[Dict[str, str]]:
    """Parse active per-application audio streams (sink-inputs)."""
    if not shutil.which("pactl"):
        return []
    try:
        out = subprocess.run(["pactl", "list", "sink-inputs"], capture_output=True, text=True, timeout=1.5, check=False).stdout or ""
    except Exception:
        return []
    inputs: List[Dict[str, str]] = []
    cur: Dict[str, str] = {}
    for line in out.splitlines():
        s = line.strip()
        if s.startswith("Sink Input #"):
            if cur.get("id"):
                inputs.append(cur)
            cur = {"id": s.split("#", 1)[1].strip(), "sink": "", "app_name": "", "binary": "", "media": ""}
        elif s.startswith("Sink:"):
            cur["sink"] = s.split(":", 1)[1].strip()
        elif "application.name =" in s:
            cur["app_name"] = s.split("=", 1)[1].strip().strip('"')
        elif "application.process.binary =" in s:
            cur["binary"] = s.split("=", 1)[1].strip().strip('"')
        elif "media.name =" in s:
            cur["media"] = s.split("=", 1)[1].strip().strip('"')
    if cur.get("id"):
        inputs.append(cur)
    return inputs


def _match_sink(target: str, sinks: List[Dict[str, str]]) -> Optional[Dict[str, str]]:
    t = (target or "").strip().lower()
    if not t or not sinks:
        return None
    if any(k in t for k in ("наушник", "уши", "ушам", "freebuds", "buds", "bluetooth", "блютуз", "headphone", "headset")):
        for s in sinks:
            hay = f"{s['name']} {s['description']}".lower()
            if any(k in hay for k in ("bluez", "headphone", "headset", "buds", "freebuds", "usb")):
                return s
    if any(k in t for k in ("динамик", "колонк", "ноут", "встроен", "speaker", "laptop")):
        for s in sinks:
            hay = f"{s['name']} {s['description']}".lower()
            if "bluez" not in hay and "hdmi" not in hay and any(k in hay for k in ("pci", "analog", "speaker", "built-in", "family", "ryzen", "alc")):
                return s
        for s in sinks:
            if "bluez" not in s["name"].lower() and "hdmi" not in s["name"].lower():
                return s
    if any(k in t for k in ("hdmi", "монитор", "телевизор", "тв", "tv")):
        for s in sinks:
            if "hdmi" in f"{s['name']} {s['description']}".lower():
                return s
    for s in sinks:
        if t in f"{s['name']} {s['description']}".lower():
            return s
    return None


APP_AUDIO_ALIASES = {
    "хром": ["chrome", "chromium"],
    "браузер": ["chrome", "chromium", "firefox", "zen", "brave"],
    "фаерфокс": ["firefox"],
    "лису": ["firefox"],
    "скайрим": ["skyrim", "tesv", "wine", "proton"],
    "спотифай": ["spotify"],
    "телеграм": ["telegram", "ayugram"],
    "телегу": ["telegram", "ayugram"],
    "дискорд": ["discord", "vesktop", "webrtc"],
    "стим": ["steam"],
    "влц": ["vlc"],
}


def list_audio_routing() -> str:
    sinks = _get_sinks_detailed()
    inputs = _get_sink_inputs_detailed()
    sink_str = ", ".join(f"{s['description'] or s['name']} ({s['id']})" for s in sinks) or "нет"
    in_str = ", ".join(
        f"#{i['id']} {i['app_name'] or i['binary']} [{i['media'][:25]}]" for i in inputs
    ) or "нет активных потоков"
    return f"Аудиовыходы: {sink_str}. Активные потоки приложений: {in_str}."


def route_app_audio(rules: List[Tuple[str, str]]) -> Tuple[bool, str]:
    """Move one or more applications to specific audio outputs via pactl move-sink-input."""
    sinks = _get_sinks_detailed()
    inputs = _get_sink_inputs_detailed()
    if not sinks:
        return (False, "Не удалось получить список аудиовыходов (pactl).")
    if not inputs:
        return (False, "Сейчас нет активных аудиопотоков — включи звук в приложениях.")

    moved_msgs: List[str] = []
    missed_apps: List[str] = []

    for app_q, dev_q in rules:
        sink = _match_sink(dev_q, sinks)
        if not sink:
            missed_apps.append(f"выход «{dev_q}» не найден")
            continue

        aq = app_q.strip().lower()
        needles = [aq]
        for ru_k, al_list in APP_AUDIO_ALIASES.items():
            if ru_k in aq:
                needles.extend(al_list)

        matched_inputs = []
        for inp in inputs:
            hay = f"{inp['app_name']} {inp['binary']} {inp['media']}".lower()
            if any(n in hay for n in needles if n):
                matched_inputs.append(inp)

        if not matched_inputs:
            missed_apps.append(app_q.strip())
            continue

        for inp in matched_inputs:
            subprocess.run(["pactl", "move-sink-input", inp["id"], sink["name"]], check=False)

        sink_label = "Наушники 🎧" if "bluez" in sink["name"].lower() else (sink["description"][:26] or "Динамики 🔊")
        moved_msgs.append(f"{app_q.strip()} → {sink_label}")

    if moved_msgs and not missed_apps:
        return (True, "Готово! " + ", ".join(moved_msgs))
    if moved_msgs and missed_apps:
        return (True, "Переключил: " + ", ".join(moved_msgs) + f" (не нашёл поток: {', '.join(missed_apps)})")
    return (False, f"Не нашёл активный звук для: {', '.join(missed_apps)}")


def parse_audio_route_spec(spec: str) -> List[Tuple[str, str]]:
    """Parse 'Skyrim->headphones; Chrome->speakers' or natural Russian 'Skyrim к наушникам, а Chrome к динамикам'."""
    rules: List[Tuple[str, str]] = []
    if "->" in spec:
        for part in re.split(r"[;\n]+", spec):
            if "->" in part:
                a, d = part.split("->", 1)
                if a.strip() and d.strip():
                    rules.append((a.strip(), d.strip()))
        return rules

    # Natural Russian splitting: "... к наушникам, а ... к динамикам"
    chunks = re.split(r"(?:,\s*а\s+|\s+а\s+|,\s*и\s+|;\s*)", spec, flags=re.I)
    for ch in chunks:
        m = re.search(
            r"(?:подключи|перекинь|переведи|выведи|отправь|пусти|переключи)?\s*(.+?)\s+(?:к|на|в|через)\s+(.+)",
            ch.strip(),
            re.I,
        )
        if m:
            app_part = re.sub(r"^(?:звук\s+|аудио\s+|приложение\s+|игру\s+)", "", m.group(1).strip(), flags=re.I)
            dev_part = m.group(2).strip().rstrip(".!?")
            if app_part and dev_part:
                rules.append((app_part, dev_part))
    return rules


def switch_audio_output(target: str = "") -> str:
    """Switch PipeWire/PulseAudio default output sink (speakers <-> headphones/bluetooth)."""
    if not shutil.which("pactl"):
        return "Не найден pactl."
    try:
        cur = subprocess.run(["pactl", "get-default-sink"], capture_output=True, text=True, timeout=1.2, check=False).stdout.strip()
        out = subprocess.run(["pactl", "list", "short", "sinks"], capture_output=True, text=True, timeout=1.2, check=False).stdout or ""
        sinks = [line.split("\t")[1].strip() for line in out.splitlines() if "\t" in line]
        if not sinks:
            return "Аудиовыходы не найдены."
        t = (target or "").lower()
        chosen = None
        if any(k in t for k in ("наушник", "headphone", "bluez", "buds", "bluetooth")):
            chosen = next((s for s in sinks if any(k in s.lower() for k in ("bluez", "headphone", "usb", "buds"))), None)
        elif any(k in t for k in ("динамик", "speaker", "ноут", "встроен")):
            chosen = next((s for s in sinks if "pci" in s.lower() and "bluez" not in s.lower()), None)
        if not chosen:
            idx = sinks.index(cur) if cur in sinks else -1
            chosen = sinks[(idx + 1) % len(sinks)]
        subprocess.run(["pactl", "set-default-sink", chosen], check=False)
        short = "Наушники / BT 🎧" if "bluez" in chosen.lower() else "Динамики / PCI 🔊"
        return f"Переключил звук на: {short}"
    except Exception:
        return "Не удалось переключить аудиовыход."


def set_power_profile(mode: str) -> str:
    m = (mode or "").lower()
    if any(k in m for k in ("тих", "quiet", "saver", "эконом")):
        prof, label = "power-saver", "Тихий / Энергосбережение 🍃"
    elif any(k in m for k in ("производ", "perf", "турбо", "мощн", "игр")):
        prof, label = "performance", "Производительность ⚡"
    else:
        prof, label = "balanced", "Сбалансированный ⚖"
    if shutil.which("powerprofilesctl"):
        subprocess.run(["powerprofilesctl", "set", prof], check=False)
        return f"Профиль питания: {label}"
    if shutil.which("asusctl"):
        asus_map = {"power-saver": "Quiet", "balanced": "Balanced", "performance": "Performance"}
        subprocess.run(["asusctl", "profile", "-P", asus_map[prof]], check=False)
        return f"Профиль ASUS: {label}"
    return "Не найден powerprofilesctl / asusctl."


def set_brightness(spec: str) -> str:
    """Control GNOME screen brightness via org.gnome.SettingsDaemon.Power D-Bus."""
    try:
        import gi
        gi.require_version("Gio", "2.0")
        gi.require_version("GLib", "2.0")
        from gi.repository import Gio, GLib

        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        cur_var = bus.call_sync(
            "org.gnome.SettingsDaemon.Power",
            "/org/gnome/SettingsDaemon/Power",
            "org.freedesktop.DBus.Properties",
            "Get",
            GLib.Variant("(ss)", ("org.gnome.SettingsDaemon.Power.Screen", "Brightness")),
            None,
            Gio.DBusCallFlags.NONE,
            1000,
            None,
        )
        cur = int(cur_var.unpack()[0])
        s = (spec or "").strip().lower()
        if s in ("up", "brighter", "ярче", "+"):
            target = min(100, cur + 15)
        elif s in ("down", "dimmer", "темнее", "-"):
            target = max(5, cur - 15)
        else:
            m = re.search(r"(\d+)", s)
            target = max(5, min(100, int(m.group(1)))) if m else cur
        bus.call_sync(
            "org.gnome.SettingsDaemon.Power",
            "/org/gnome/SettingsDaemon/Power",
            "org.freedesktop.DBus.Properties",
            "Set",
            GLib.Variant("(ssv)", ("org.gnome.SettingsDaemon.Power.Screen", "Brightness", GLib.Variant("i", target))),
            None,
            Gio.DBusCallFlags.NONE,
            1000,
            None,
        )
        return f"Яркость экрана: {target}% 💡"
    except Exception:
        return "Не удалось изменить яркость экрана."


def set_night_light(enabled: bool) -> str:
    subprocess.run(
        ["gsettings", "set", "org.gnome.settings-daemon.plugins.color", "night-light-enabled", "true" if enabled else "false"],
        check=False,
    )
    return "Ночной свет включён 🌙" if enabled else "Ночной свет выключен ☀️"


def set_dnd(enabled: bool) -> str:
    subprocess.run(
        ["gsettings", "set", "org.gnome.desktop.notifications", "show-banners", "false" if enabled else "true"],
        check=False,
    )
    return "Режим «Не беспокоить» включён 🔕" if enabled else "Уведомления снова включены 🔔"


def lock_screen() -> str:
    subprocess.Popen(
        [
            "gdbus", "call", "--session",
            "--dest", "org.gnome.ScreenSaver",
            "--object-path", "/org/gnome/ScreenSaver",
            "--method", "org.gnome.ScreenSaver.Lock",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return "Блокирую экран 🔒"


def open_folder(target: str) -> str:
    t = (target or "").lower()
    if any(k in t for k in ("последн", "скачан", "latest")):
        desc, latest = get_recent_downloads(1)
        if latest:
            subprocess.Popen(["xdg-open", str(latest)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return f"Открываю последний файл: {latest.name} 📄"
        return desc
    folder_map = {
        "загруз": [Path.home() / "Downloads", Path.home() / "Загрузки"],
        "download": [Path.home() / "Downloads", Path.home() / "Загрузки"],
        "документ": [Path.home() / "Documents", Path.home() / "Документы"],
        "картинк": [Path.home() / "Pictures", Path.home() / "Изображения"],
        "скриншот": [Path.home() / "Pictures" / "Screenshots", Path.home() / "Изображения" / "Снимки экрана"],
        "рабочий": [Path.home() / "Desktop", Path.home() / "Рабочий стол"],
    }
    for key, cands in folder_map.items():
        if key in t:
            for p in cands:
                if p.exists():
                    subprocess.Popen(["xdg-open", str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return f"Открыл папку {p.name} 📁"
    subprocess.Popen(["xdg-open", str(Path.home())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return "Открыл домашнюю папку 📁"


def get_now_playing() -> Optional[Dict[str, str]]:
    try:
        import gi
        gi.require_version("Gio", "2.0")
        gi.require_version("GLib", "2.0")
        from gi.repository import Gio, GLib

        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        names_var = bus.call_sync(
            "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames",
            None, None, Gio.DBusCallFlags.NONE, 800, None,
        )
        names = [n for n in names_var.unpack()[0] if n.startswith("org.mpris.MediaPlayer2.")]
        if not names:
            return None

        best: Optional[Dict[str, str]] = None
        for svc in names:
            try:
                st_var = bus.call_sync(
                    svc, "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties", "Get",
                    GLib.Variant("(ss)", ("org.mpris.MediaPlayer2.Player", "PlaybackStatus")),
                    None, Gio.DBusCallFlags.NONE, 600, None,
                )
                status = str(st_var.unpack()[0])
                md_var = bus.call_sync(
                    svc, "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties", "Get",
                    GLib.Variant("(ss)", ("org.mpris.MediaPlayer2.Player", "Metadata")),
                    None, Gio.DBusCallFlags.NONE, 600, None,
                )
                md = md_var.unpack()[0]
                title = str(md.get("xesam:title") or "").strip()
                artists_raw = md.get("xesam:artist") or []
                artist = ", ".join(str(a) for a in artists_raw) if isinstance(artists_raw, (list, tuple)) else str(artists_raw)
                album = str(md.get("xesam:album") or "").strip()
                player = svc.split("org.mpris.MediaPlayer2.")[-1].split(".")[0]
                info = {"service": svc, "player": player, "status": status, "artist": artist.strip(), "title": title, "album": album}
                if status == "Playing" and title:
                    return info
                if best is None and title:
                    best = info
            except Exception:
                continue
        return best
    except Exception:
        return None


def play_song_smart(query: str, pref: str = "spotify") -> str:
    clean_q = re.sub(r"[.,!?]+$", "", (query or "").strip())
    if not clean_q:
        return "Не понял название трека."
    enc_space = urllib.parse.quote(clean_q, safe="")
    if pref == "spotify":
        has_spotify = bool(shutil.which("spotify") or Path("/var/lib/flatpak/exports/bin/com.spotify.Client").exists())
        uri = f"spotify:search:{enc_space}" if has_spotify else f"https://open.spotify.com/search/{enc_space}"
        subprocess.Popen(["xdg-open", uri], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"Ищу в Spotify: «{clean_q[:50]}» 🎵"
    if pref == "ytmusic":
        uri = f"https://music.youtube.com/search?q={enc_space}"
        subprocess.Popen(["xdg-open", uri], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"Открыл в YouTube Music: «{clean_q[:50]}» 🎵"
    uri = f"https://www.youtube.com/results?search_query={enc_space}"
    subprocess.Popen(["xdg-open", uri], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"Открыл в YouTube: «{clean_q[:50]}» 🎵"


def inspect_topic(
    topic: str,
    desktop_state: Dict[str, Any],
    dbus_call: Optional[Callable] = None,
) -> str:
    """Strictly On-Demand sensor reader: fetches ONLY the requested topic (0 wasted tokens!)."""
    t = (topic or "").strip().lower()
    if t == "hardware":
        cpu = get_cpu_percent()
        temp = get_cpu_temp_c()
        ts = f" {temp}°C" if temp is not None else ""
        used, total = get_ram_gb()
        bat = get_battery_str()
        gp = get_gpu_and_power_str()
        procs = get_top_ram_processes(3)
        return f"Железо: CPU {cpu}%{ts}, RAM {used}/{total}ГБ, {bat}, {gp}. Топ RAM: {procs}."
    if t == "music":
        np = get_now_playing()
        if np and np.get("title"):
            art = f"{np['artist']} — " if np.get("artist") else ""
            return f"Музыка ({np['status']}, {np['player']}): {art}{np['title']} (альбом: {np.get('album', '')})."
        return "Музыка: сейчас ничего не играет."
    if t == "disk":
        return get_disk_str()
    if t == "network":
        return get_network_str()
    if t == "bluetooth":
        return get_bluetooth_batteries()
    if t == "audio":
        return list_audio_routing()
    if t == "downloads":
        desc, _ = get_recent_downloads(3)
        return desc
    if t == "clipboard":
        if dbus_call:
            res = dbus_call("GetClipboard")
            txt = (res[0] if res else "").strip()[:320]
            return f"Буфер обмена: «{txt}»" if txt else "Буфер обмена пуст."
        return "Буфер обмена недоступен."
    if t == "windows":
        apps = []
        wins = []
        if dbus_call:
            ar = dbus_call("ListApps")
            wr = dbus_call("ListWindows")
            apps = json.loads(ar[0]) if (ar and ar[0]) else []
            wins = json.loads(wr[0]) if (wr and wr[0]) else []
        win_titles = [w.get("wm_class") or w.get("title") for w in wins if w.get("wm_class") or w.get("title")]
        cur_w = desktop_state.get("active_window_title") or ""
        return f"Активное окно: {cur_w}. Открытые окна: {', '.join(win_titles[:12])}. Приложения: {', '.join(apps[:35])}."
    if t == "time":
        return f"Сейчас: {datetime.datetime.now().strftime('%H:%M, %A %d.%m.%Y')}."
    return ""


def detect_needed_topics(text: str) -> List[str]:
    """Lightweight keyword pre-fetcher so obvious queries resolve in 1 API call while casual chat stays 0 extra tokens."""
    low = (text or "").lower()
    topics: List[str] = []
    if any(k in low for k in ("трек", "песн", "музык", "групп", "исполнител", "спотифай", "spotify", "играет", "shazam")):
        topics.append("music")
    if any(k in low for k in ("проц", "cpu", "ram", "озу", "память", "температур", "греет", "шумит", "тормоз", "жрёт", "жрет", "батаре", "заряд", "gpu", "видюх", "профиль")):
        topics.append("hardware")
    if any(k in low for k in ("диск", "мест", "ssd", "памяти на диске")):
        topics.append("disk")
    if any(k in low for k in ("инет", "интернет", "пинг", "сеть", "wifi")):
        topics.append("network")
    if any(k in low for k in ("наушник", "блютуз", "bluetooth", "мышь", "мышк")):
        topics.append("bluetooth")
    if any(k in low for k in ("аудиовыход", "динамик", "наушник", "перекинь звук", "подключи", "вывод звука")):
        topics.append("audio")
    if any(k in low for k in ("загрузк", "скачал", "скачан")):
        topics.append("downloads")
    if any(k in low for k in ("буфер", "скопир", "clipboard", "перевед")):
        topics.append("clipboard")
    if any(k in low for k in ("открой", "запусти", "прилож", "окн", "переключ", "закрой", "сверни", "open", "launch")):
        topics.append("windows")
    if any(k in low for k in ("сколько времени", "который час", "какое сегодня число")):
        topics.append("time")
    return topics
