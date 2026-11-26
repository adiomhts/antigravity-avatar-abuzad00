#!/usr/bin/env python3
"""Zero-token local intent router for Russian and English desktop avatar commands."""

import re
from typing import Any, Dict, Optional


class LocalIntentRouter:
    """Matches common commands locally in <1ms without spending any LLM tokens."""

    ALLOW_RE = re.compile(r"^(да|давай|разрешаю|разрешить|ок|окей|подтверждаю|allow|yes|approve)\b", re.I)
    DENY_RE = re.compile(r"^(нет|отмена|отклони|отклонить|запрети|стой|не надо|deny|no|cancel|reject)\b", re.I)

    # Music / MPRIS
    MUSIC_PLAY_RE = re.compile(r"(включи музыку|поставь музыку|продолжи музыку|играй музыку|play music)", re.I)
    MUSIC_PAUSE_RE = re.compile(r"(пауза|поставь на паузу|выключи музыку|останови музыку|стоп музыка|pause music)", re.I)
    MUSIC_NEXT_RE = re.compile(r"(следующий трек|дальше трек|скипни трек|переключи трек|next track)", re.I)
    MUSIC_PREV_RE = re.compile(r"(предыдущий трек|назад трек|верни трек|previous track)", re.I)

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

        # 5. Music / MPRIS control (0 tokens!)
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
