#!/usr/bin/env python3
"""Zero-token local intent router for Russian and English desktop avatar commands."""

import re
from typing import Any, Dict, Optional


class LocalIntentRouter:
    """Matches common commands locally in <1ms without spending any LLM tokens."""

    ALLOW_RE = re.compile(r"^(да|давай|разрешаю|разрешить|ок|окей|подтверждаю|allow|yes|approve)\b", re.I)
    DENY_RE = re.compile(r"^(нет|отмена|отклони|отклонить|запрети|стой|не надо|deny|no|cancel|reject)\b", re.I)

    # Music / MPRIS + Specific Song + Volume + System Telemetry + Timer
    PLAY_SONG_RE = re.compile(r"^(?:включи|поставь|найди|play)\s+(?:песню|трек|музыку|композицию|song|track)\s+(.+)", re.I)
    CONTEXT_REF_RE = re.compile(r"(этой группы|этого исполнителя|от них|их песню|похож|как эта|эту же)", re.I)
    NOW_PLAYING_RE = re.compile(r"^(?:что сейчас играет|что играет|какой трек|что за трек|что за песня|какая песня|what(?:'s| is) playing)\??$", re.I)
    SYS_STATS_RE = re.compile(r"(состояние системы|загрузка цп|сколько памяти|сколько озу|температура проца|cpu|ram)", re.I)
    VOL_UP_RE = re.compile(r"^(?:сделай погромче|погромче|громче|прибавь звук|volume up)$", re.I)
    VOL_DOWN_RE = re.compile(r"^(?:сделай потише|потише|убавь звук|volume down)$", re.I)
    VOL_SET_RE = re.compile(r"^(?:громкость|звук|volume)\s+(\d{1,3})\s*%?$", re.I)
    TIMER_RE = re.compile(r"(?:поставь таймер|таймер|напомни)\s+(?:на|через)\s+(\d+)\s*(сек\w*|мин\w*|час\w*)?\s*(.*)", re.I)
    # System controls (power, brightness, night light, DND, audio output, screenshot, lock, folders)
    POWER_PROF_RE = re.compile(r"(?:включи|поставь|режим)\s+(тих\w*|энергосбережен\w*|баланс\w*|производител\w*|турбо)", re.I)
    BRIGHT_UP_RE = re.compile(r"(сделай экран поярче|экран поярче|поярче|прибавь яркость|brightness up)", re.I)
    BRIGHT_DOWN_RE = re.compile(r"(сделай экран потемнее|экран потемнее|потемнее|убавь яркость|brightness down)", re.I)
    BRIGHT_SET_RE = re.compile(r"^(?:яркость|brightness)\s+(\d{1,3})\s*%?$", re.I)
    NIGHT_ON_RE = re.compile(r"(включи ночной свет|ночной свет включи|night light on)", re.I)
    NIGHT_OFF_RE = re.compile(r"(выключи ночной свет|отключи ночной свет|night light off)", re.I)
    DND_ON_RE = re.compile(r"(включи не беспокоить|режим не беспокоить|не беспокоить включи|dnd on)", re.I)
    DND_OFF_RE = re.compile(r"(выключи не беспокоить|отключи не беспокоить|включи уведомления|dnd off)", re.I)
    APP_AUDIO_ROUTE_RE = re.compile(
        r"(?:подключи|перекинь|переведи|выведи|отправь|пусти)\s+.+\s+(?:к|на|через)\s+(?:наушник|динамик|колонк|ноут|hdmi|монитор|уши|блютуз|freebuds|headphone|speaker)",
        re.I,
    )
    AUDIO_SWITCH_RE = re.compile(r"(?:переключи звук|переключи аудио|вывод звука)\s*(?:на\s+)?(.*)", re.I)
    SCREENSHOT_RE = re.compile(r"^(?:сделай скриншот|скриншот|скринь экран|take screenshot)$", re.I)
    LOCK_RE = re.compile(r"^(?:заблокируй экран|заблокируй ноут|лок скрин|lock screen)$", re.I)
    POWEROFF_RE = re.compile(r"^(?:выключи комп|выключи компьютер|выключи ноутбук|выключи ноут|shutdown|poweroff)$", re.I)
    REBOOT_RE = re.compile(r"^(?:перезагрузи комп|перезагрузи компьютер|перезагрузи ноут|reboot|restart pc)$", re.I)
    SUSPEND_RE = re.compile(r"^(?:спящий режим|усыпи комп|усыпи ноут|сон|suspend|sleep pc)$", re.I)
    FOLDER_RE = re.compile(r"^(?:открой)\s+(?:папку\s+)?(загруз\w*|последн\w*\s+скачан\w*.*|документ\w*|картинк\w*|скриншот\w*)$", re.I)
    MUSIC_PLAY_RE = re.compile(r"(включи музыку|поставь музыку|продолжи музыку|играй музыку|play music)", re.I)
    MUSIC_PAUSE_RE = re.compile(r"(пауза|поставь на паузу|выключи музыку|останови музыку|стоп музыка|pause music)", re.I)
    MUSIC_NEXT_RE = re.compile(r"(следующий трек|дальше трек|скипни трек|переключи трек|next track)", re.I)
    MUSIC_PREV_RE = re.compile(r"(предыдущий трек|назад трек|верни трек|previous track)", re.I)
    GAME_MODE_ON_RE = re.compile(r"(включи игровой режим|игровой режим|я пошел играть|game mode on)", re.I)
    GAME_MODE_OFF_RE = re.compile(r"(выключи игровой режим|выход из игрового режима|game mode off)", re.I)

    # Workspaces & Windows & Apps
    WS_NEXT_RE = re.compile(r"(следующий рабочий стол|рабочий стол вправо|переключи стол вправо|next workspace)", re.I)
    WS_PREV_RE = re.compile(r"(предыдущий рабочий стол|рабочий стол влево|переключи стол влево|prev(?:ious)? workspace)", re.I)
    WS_NUM_RE = re.compile(r"(?:рабочий стол|workspace)\s*(?:номер\s*)?(\d+)", re.I)
    LAUNCH_RE = re.compile(r"^(?:открой|запусти|open|launch)\s+(.+)", re.I)
    FOCUS_RE = re.compile(r"^(?:переключись на|сфокусируй|покажи окно|focus)\s+(.+)", re.I)
    MINIMIZE_RE = re.compile(r"^(?:сверни|minimize)\s*(.*)", re.I)
    MAXIMIZE_RE = re.compile(r"^(?:разверни|maximize)\s*(.*)", re.I)
    CLOSE_WIN_RE = re.compile(r"^(?:закрой окно|закрой|close window)\s*(.*)", re.I)

    # Delegate file / shell task to agy CLI
    AGY_TASK_RE = re.compile(
        r"^(?:через agy|агент|выполни|сделай скрипт|создай файл|поправь файл|удали файл|запусти команду|run command)\s+(.+)",
        re.I,
    )

    HIDE_RE = re.compile(r"(спрячься|скройся|исчезни|уйди|уберись|hide|disappear)", re.I)
    PEEK_RE = re.compile(r"(выгляни|подглядывай|на край|за край|peek)", re.I)
    SHOW_RE = re.compile(r"(покажись|вернись|выходи|сюда|иди сюда|show up|come back)", re.I)
    PERCH_RE = re.compile(r"(сядь на окно|посиди на окне|на окно|perch)", re.I)
    MUTE_RE = re.compile(r"(замолчи|тихо|тише|выключи звук|без звука|mute|quiet)", re.I)
    UNMUTE_RE = re.compile(r"(включи звук|говори|голос включи|unmute|speak)", re.I)
    MEME_RE = re.compile(r"(кинь мем|покажи мем|давай мем|мемчик|пошути|рикролл|rickroll|meme)", re.I)
    RESUME_RE = re.compile(
        r"(продолжим|продолжить|прошлый чат|предыдущий чат|где мы закончили|на чем остановились|открой прошлый|resume|last chat)",
        re.I,
    )
    OPEN_AGY_RE = re.compile(r"(открой антигравити|запусти антигравити|open antigravity)", re.I)
    STATS_RE = re.compile(r"(сколько токенов|статистика токенов|потрачено токенов|token stats)", re.I)
    WEATHER_RE = re.compile(r"(какая погода|погода на улице|что с погодой|weather)", re.I)
    REMEMBER_RE = re.compile(r"^(?:запомни|remember)\s+(?:что\s+)?(.+)", re.I)

    def route(self, text: str, has_active_permission: bool = False) -> Optional[Dict[str, Any]]:
        clean = (text or "").strip()
        if not clean:
            return None

        # 1. Voice confirmation for active permission bubble
        if has_active_permission:
            if self.ALLOW_RE.search(clean):
                return {"action": "resolve_permission", "decision": "allow", "say": "Принял, разрешаю! ✅", "emotion": "happy"}
            if self.DENY_RE.search(clean):
                return {"action": "resolve_permission", "decision": "deny", "say": "Отменил! ❌", "emotion": "sus"}

        # 2. Remember fact
        m_rem = self.REMEMBER_RE.match(clean)
        if m_rem:
            fact = m_rem.group(1).strip()
            return {"action": "remember_fact", "fact": fact, "say": f"Запомнил: {fact[:80]}", "emotion": "smart_glasses"}

        # 3. Resume previous chat
        if self.RESUME_RE.search(clean):
            return {"action": "resume_last_chat"}

        # 4. Delegate file/command task to agy CLI
        m_agy = self.AGY_TASK_RE.match(clean)
        if m_agy:
            return {"action": "delegate_agy", "task": clean}

        # 5. Specific Song / Music / MPRIS / Game Mode (0 tokens!)
        if self.GAME_MODE_OFF_RE.search(clean):
            return {"action": "set_game_mode", "active": False, "say": "Вышел из игрового режима!", "emotion": "happy"}
        if self.GAME_MODE_ON_RE.search(clean):
            return {"action": "set_game_mode", "active": True, "say": "Игровой режим: ухожу в сон, 0% GPU! 🎮", "emotion": "sleepy"}

        m_song = self.PLAY_SONG_RE.match(clean)
        if m_song and not self.CONTEXT_REF_RE.search(clean):
            q = m_song.group(1).strip()
            return {"action": "play_song", "query": q, "say": f"Включаю «{q[:45]}» 🎵", "emotion": "vibing"}

        if self.NOW_PLAYING_RE.match(clean):
            return {"action": "now_playing"}

        if self.SYS_STATS_RE.search(clean) and len(clean) < 48:
            return {"action": "sys_stats"}

        if self.VOL_UP_RE.match(clean):
            return {"action": "set_volume", "spec": "up"}
        if self.VOL_DOWN_RE.match(clean):
            return {"action": "set_volume", "spec": "down"}
        m_vol = self.VOL_SET_RE.match(clean)
        if m_vol:
            return {"action": "set_volume", "spec": m_vol.group(1)}

        m_timer = self.TIMER_RE.search(clean)
        if m_timer:
            amount = int(m_timer.group(1))
            unit = (m_timer.group(2) or "мин").lower()
            label = (m_timer.group(3) or "Таймер вышел!").strip()
            mult = 1 if unit.startswith("сек") else (3600 if unit.startswith("час") else 60)
            return {"action": "set_timer", "seconds": amount * mult, "label": label}

        # Power, Brightness, Night Light, DND, Audio Switch, Screenshot, Lock, Folders (0 tokens!)
        m_pow = self.POWER_PROF_RE.search(clean)
        if m_pow and len(clean) < 48:
            return {"action": "set_power_profile", "mode": m_pow.group(1)}
        if self.BRIGHT_UP_RE.search(clean) and len(clean) < 40:
            return {"action": "set_brightness", "spec": "up"}
        if self.BRIGHT_DOWN_RE.search(clean) and len(clean) < 40:
            return {"action": "set_brightness", "spec": "down"}
        m_br = self.BRIGHT_SET_RE.match(clean)
        if m_br:
            return {"action": "set_brightness", "spec": m_br.group(1)}
        if self.NIGHT_ON_RE.search(clean):
            return {"action": "set_night_light", "enabled": True}
        if self.NIGHT_OFF_RE.search(clean):
            return {"action": "set_night_light", "enabled": False}
        if self.DND_ON_RE.search(clean):
            return {"action": "set_dnd", "enabled": True}
        if self.DND_OFF_RE.search(clean):
            return {"action": "set_dnd", "enabled": False}
        if self.APP_AUDIO_ROUTE_RE.search(clean):
            return {"action": "route_app_audio", "spec": clean}
        m_aud = self.AUDIO_SWITCH_RE.search(clean)
        if m_aud and len(clean) < 50:
            return {"action": "switch_audio", "target": m_aud.group(1).strip()}
        if self.SCREENSHOT_RE.match(clean):
            return {"action": "take_screenshot"}
        if self.LOCK_RE.match(clean):
            return {"action": "lock_screen"}
        if self.POWEROFF_RE.match(clean):
            return {"action": "power_action", "mode": "poweroff"}
        if self.REBOOT_RE.match(clean):
            return {"action": "power_action", "mode": "reboot"}
        if self.SUSPEND_RE.match(clean):
            return {"action": "power_action", "mode": "suspend"}
        m_fld = self.FOLDER_RE.match(clean)
        if m_fld:
            return {"action": "open_folder", "target": m_fld.group(1).strip()}

        if self.MUSIC_PLAY_RE.search(clean):
            return {"action": "media_control", "command": "Play", "say": "Включаю музон 🎧", "emotion": "vibing"}
        if self.MUSIC_PAUSE_RE.search(clean):
            return {"action": "media_control", "command": "Pause", "say": "Поставил на паузу ⏸", "emotion": "neutral"}
        if self.MUSIC_NEXT_RE.search(clean):
            return {"action": "media_control", "command": "Next", "say": "Следующий трек ⏭", "emotion": "vibing"}
        if self.MUSIC_PREV_RE.search(clean):
            return {"action": "media_control", "command": "Previous", "say": "Вернул прошлый трек ⏮", "emotion": "vibing"}

        # 6. Workspace switching (0 tokens!)
        if self.WS_NEXT_RE.search(clean):
            return {"action": "switch_workspace", "target": "next", "say": "Следующий рабочий стол →", "emotion": "happy"}
        if self.WS_PREV_RE.search(clean):
            return {"action": "switch_workspace", "target": "prev", "say": "← Предыдущий рабочий стол", "emotion": "happy"}
        m_ws = self.WS_NUM_RE.search(clean)
        if m_ws:
            num = m_ws.group(1)
            return {"action": "switch_workspace", "target": num, "say": f"Переключил на стол #{num}", "emotion": "happy"}

        # 7. Open Antigravity / Launch app / Window management (0 tokens!)
        if self.OPEN_AGY_RE.search(clean):
            return {"action": "open_antigravity", "say": "Открываю Antigravity!", "emotion": "happy"}

        m_focus = self.FOCUS_RE.match(clean)
        if m_focus:
            q = m_focus.group(1).strip()
            return {"action": "manage_window", "win_action": "focus", "query": q, "say": f"Фокус на {q[:40]}", "emotion": "happy"}

        m_min = self.MINIMIZE_RE.match(clean)
        if m_min and len(clean) < 40:
            q = m_min.group(1).strip()
            return {"action": "manage_window", "win_action": "minimize", "query": q, "say": "Свернул окно!", "emotion": "neutral"}

        m_max = self.MAXIMIZE_RE.match(clean)
        if m_max and len(clean) < 40:
            q = m_max.group(1).strip()
            return {"action": "manage_window", "win_action": "maximize", "query": q, "say": "Развернул окно!", "emotion": "happy"}

        m_close = self.CLOSE_WIN_RE.match(clean)
        if m_close and len(clean) < 45:
            q = m_close.group(1).strip()
            return {"action": "manage_window", "win_action": "close", "query": q, "say": "Закрыл окно!", "emotion": "deal_with_it"}

        m_launch = self.LAUNCH_RE.match(clean)
        if m_launch and len(clean) < 45:
            q = m_launch.group(1).strip()
            return {"action": "launch_app", "query": q, "say": f"Запускаю {q[:40]} 🚀", "emotion": "happy"}

        # 8. Weather, Token stats & Memes
        if self.WEATHER_RE.search(clean) and len(clean) < 45:
            return {"action": "get_weather"}

        if self.STATS_RE.search(clean):
            return {"action": "show_stats"}

        if self.MEME_RE.search(clean):
            if "рикролл" in clean.lower() or "rickroll" in clean.lower():
                return {"action": "trigger_meme", "meme_id": "rickroll"}
            return {"action": "trigger_meme", "trigger": "idle"}

        # 9. Avatar physical visibility/placement
        if self.HIDE_RE.search(clean) and len(clean) < 40:
            return {"action": "hide", "say": "Я устал, я ухожу...", "emotion": "sleepy"}
        if self.PEEK_RE.search(clean) and len(clean) < 40:
            return {"action": "peek", "say": "Подглядываю 👀", "emotion": "sus"}
        if self.PERCH_RE.search(clean) and len(clean) < 40:
            return {"action": "perch", "say": "Уселся поудобнее!", "emotion": "happy"}
        if self.SHOW_RE.search(clean) and len(clean) < 40:
            return {"action": "show", "say": "Тут я, на месте!", "emotion": "happy"}

        # 10. Audio mute/unmute
        if self.MUTE_RE.search(clean) and len(clean) < 35:
            return {"action": "set_tts_mode", "mode": "off", "say": "Молчу, только текст 🤐", "emotion": "neutral"}
        if self.UNMUTE_RE.search(clean) and len(clean) < 35:
            return {"action": "set_tts_mode", "mode": "voice-only", "say": "Голос включён!", "emotion": "happy"}

        return None
