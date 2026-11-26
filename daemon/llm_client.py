#!/usr/bin/env python3
"""Ultra-lean LLM client for Antigravity Desktop Avatar (Gemini Flash-Lite / OpenAI-compat / agy CLI)."""

import base64
import json
import mimetypes
from pathlib import Path
import subprocess
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple


PERSONA_PROMPTS = {
    "meme-bro": (
        "Ты компактный десктопный аватар Antigravity в GNOME. Отвечай по-русски, очень коротко (1-2 фразы, до 120 символов), "
        "живо, с лёгким мемом и юмором."
    ),
    "friendly": (
        "Ты компактный десктопный аватар Antigravity в GNOME. Отвечай по-русски, дружелюбно и максимально кратко (1-2 фразы, до 120 символов)."
    ),
    "sarcastic-senior": (
        "Ты компактный аватар Antigravity с характером саркастичного сеньора. Отвечай по-русски, остроумно и ультра-коротко (1-2 фразы, до 120 символов)."
    ),
}

JSON_CONTRACT = (
    'Доступ к системе по запросу (On-Demand): если тебе нужны живые данные, верни action="inspect" и action_arg из '
    '[hardware,music,audio,disk,network,bluetooth,downloads,clipboard,windows,screen,weather]. '
    'Также доступны действия: launch_app, focus_window, close_window, minimize_window, switch_workspace, play_song (чистый запрос "Исполнитель Песня"), '
    'media_play, media_pause, media_next, media_prev, set_volume, switch_audio, route_app_audio ("App1->headphones; App2->speakers"), '
    'set_power_profile, set_brightness, set_night_light, set_dnd, '
    'take_screenshot, lock_screen, open_folder, copy_to_clipboard, set_timer ("сек|текст"), delegate_agy, hide, peek, perch, resume_last_chat. '
    'Верни СТРОГО JSON без markdown: '
    '{"say":"текст","emotion":"neutral|happy|thinking|sus|deal_with_it|smart_glasses|skull|clown|this_is_fine|laser_eyes|pepe_sad|pepe_smug|zhdun|sleepy|dizzy",'
    '"action":null|"...","action_arg":null|"...","fact":null|"факт"}.'
)


class LeanLLMClient:
    def __init__(self, memory_store):
        self.memory = memory_store

    def _build_system_prompt(self, cfg: Dict[str, Any], extra_context: str = "") -> str:
        preset = cfg.get("personality_preset", "meme-bro")
        if preset == "custom" and cfg.get("custom_system_prompt"):
            base = cfg["custom_system_prompt"].strip()[:240]
        else:
            base = PERSONA_PROMPTS.get(preset, PERSONA_PROMPTS["meme-bro"])

        facts = self.memory.get_facts(limit=5)
        summary = self.memory.get_chat_summary()
        parts = [base, JSON_CONTRACT]
        if facts:
            parts.append("Факты: " + "; ".join(facts)[:260])
        if summary:
            parts.append("Контекст: " + summary[:220])
        if extra_context:
            parts.append(extra_context[:420])
        return "\n".join(parts)

    def _parse_reply_json(self, raw_text: str) -> Dict[str, Any]:
        cleaned = (raw_text or "").strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if len(lines) >= 2:
                cleaned = "\n".join(lines[1:-1] if lines[-1].strip().startswith("```") else lines[1:]).strip()
        try:
            data = json.loads(cleaned)
            if isinstance(data, dict) and "say" in data:
                return data
        except Exception:
            pass
        return {"say": cleaned[:160] or "Хм, задумался...", "emotion": "thinking", "action": None, "fact": None}

    def chat(
        self,
        user_text: str,
        cfg: Dict[str, Any],
        extra_context: str = "",
        image_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        provider = cfg.get("ai_provider", "gemini-api")
        api_key = (cfg.get("api_key") or "").strip()
        model = (cfg.get("ai_model") or "gemini-2.5-flash-lite").strip()
        max_tokens = int(cfg.get("max_output_tokens", 90))
        history_win = int(cfg.get("history_window", 4))

        sys_prompt = self._build_system_prompt(cfg, extra_context=extra_context)
        recent = self.memory.get_recent_messages(limit=history_win)

        if provider == "gemini-api" and api_key:
            return self._call_gemini(api_key, model, sys_prompt, recent, user_text, max_tokens, image_path=image_path)
        if provider == "openai-compat" and api_key:
            base_url = (cfg.get("api_base_url") or "https://api.openai.com/v1").rstrip("/")
            return self._call_openai_compat(api_key, base_url, model, sys_prompt, recent, user_text, max_tokens)
        return self._call_agy_cli(sys_prompt, user_text)

    def _call_gemini(
        self,
        api_key: str,
        model: str,
        sys_prompt: str,
        recent: List[Dict[str, str]],
        user_text: str,
        max_tokens: int,
        image_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        contents = []
        for m in recent:
            role = "user" if m["role"] == "user" else "model"
            contents.append({"role": role, "parts": [{"text": m["content"][:220]}]})

        user_parts: List[Dict[str, Any]] = [{"text": user_text[:400]}]
        if image_path and image_path.exists():
            try:
                mime, _ = mimetypes.guess_type(str(image_path))
                if not mime or not mime.startswith(("image/", "application/pdf")):
                    mime = "image/png"
                img_b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
                user_parts.append({"inlineData": {"mimeType": mime, "data": img_b64}})
            except Exception:
                pass
        contents.append({"role": "user", "parts": user_parts})

        payload = {
            "systemInstruction": {"parts": [{"text": sys_prompt}]},
            "contents": contents,
            "generationConfig": {
                "temperature": 0.7,
                "maxOutputTokens": max_tokens,
                "responseMimeType": "application/json",
            },
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            usage = body.get("usageMetadata") or {}
            self.memory.record_tokens(
                prompt_tokens=usage.get("promptTokenCount", 0),
                output_tokens=usage.get("candidatesTokenCount", 0),
            )
            text = (
                body.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
            )
            return self._parse_reply_json(text)
        except urllib.error.HTTPError as e:
            return {
                "say": f"Ошибка Gemini API ({e.code}). Проверь ключ/модель в настройках.",
                "emotion": "skull",
                "action": None,
                "fact": None,
            }
        except Exception as e:
            return {
                "say": f"Нет связи с API: {str(e)[:70]}",
                "emotion": "pepe_sad",
                "action": None,
                "fact": None,
            }

    def _call_openai_compat(
        self,
        api_key: str,
        base_url: str,
        model: str,
        sys_prompt: str,
        recent: List[Dict[str, str]],
        user_text: str,
        max_tokens: int,
    ) -> Dict[str, Any]:
        url = f"{base_url}/chat/completions"
        messages = [{"role": "system", "content": sys_prompt}]
        for m in recent:
            messages.append({"role": m["role"], "content": m["content"][:220]})
        messages.append({"role": "user", "content": user_text[:400]})

        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0.7,
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            usage = body.get("usage") or {}
            self.memory.record_tokens(
                prompt_tokens=usage.get("prompt_tokens", 0),
                output_tokens=usage.get("completion_tokens", 0),
            )
            text = body.get("choices", [{}])[0].get("message", {}).get("content", "")
            return self._parse_reply_json(text)
        except Exception as e:
            return {
                "say": f"Ошибка API: {str(e)[:80]}",
                "emotion": "skull",
                "action": None,
                "fact": None,
            }

    def _call_agy_cli(self, sys_prompt: str, user_text: str) -> Dict[str, Any]:
        prompt = f"{sys_prompt}\n\nПользователь: {user_text[:350]}"
        try:
            proc = subprocess.run(
                ["agy", "-p", prompt, "--effort", "low", "--output-format", "text"],
                capture_output=True,
                text=True,
                timeout=25,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                self.memory.record_tokens(prompt_tokens=len(prompt) // 4, output_tokens=len(proc.stdout) // 4)
                return self._parse_reply_json(proc.stdout.strip())
            return {
                "say": "Укажи API-ключ Gemini Flash-Lite в настройках (или авторизуйся в agy)!",
                "emotion": "sus",
                "action": None,
                "fact": None,
            }
        except Exception:
            return {
                "say": "Нужен API-ключ Gemini Flash-Lite в настройках расширения ⚙",
                "emotion": "sus",
                "action": None,
                "fact": None,
            }
