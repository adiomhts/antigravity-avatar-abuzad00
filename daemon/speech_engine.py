#!/usr/bin/env python3
"""Speech Engine (STT faster-whisper + TTS edge-tts/Piper/spd-say + procedural SFX) with CPU/GPU/Auto resolver."""

import asyncio
import base64
import gc
import hashlib
import json
import logging
import math
from pathlib import Path
import re
import shutil
import signal
import struct
import subprocess
import tempfile
import time
import urllib.request
import wave
from typing import Optional, Tuple

EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0000FE00-\U0000FE0F"
    "\U0000200D"
    "]+",
    flags=re.UNICODE,
)


def is_on_ac_power() -> bool:
    try:
        for ps in Path("/sys/class/power_supply").iterdir():
            ps_type = (ps / "type").read_text().strip().lower() if (ps / "type").exists() else ""
            if ps_type == "mains":
                online = (ps / "online").read_text().strip()
                return online == "1"
    except Exception:
        pass
    return True


def is_dgpu_active_supergfxctl() -> bool:
    if not shutil.which("supergfxctl"):
        return True
    try:
        out = subprocess.run(["supergfxctl", "-g"], capture_output=True, text=True, timeout=2, check=False)
        mode = (out.stdout or "").strip().lower()
        return mode not in ("integrated", "vfio")
    except Exception:
        return True


def has_cuda_runtime() -> bool:
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def resolve_device(setting_value: str) -> Tuple[str, str]:
    """Resolve (device, compute_type) for faster-whisper / local ONNX compute."""
    mode = (setting_value or "auto").lower()
    if mode == "cpu":
        return ("cpu", "int8")
    if mode == "gpu":
        if has_cuda_runtime() and is_dgpu_active_supergfxctl():
            return ("cuda", "float16")
        return ("cpu", "int8")
    if is_on_ac_power() and is_dgpu_active_supergfxctl() and has_cuda_runtime():
        return ("cuda", "float16")
    return ("cpu", "int8")


class SpeechEngine:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.tts_cache_dir = data_dir / "tts_cache"
        self.sfx_cache_dir = data_dir / "sfx_cache"
        self.tts_cache_dir.mkdir(parents=True, exist_ok=True)
        self.sfx_cache_dir.mkdir(parents=True, exist_ok=True)

        self._logger = logging.getLogger("avatar.speech")
        self._whisper_model = None
        self._whisper_sig = None
        self._last_stt_use = 0.0
        self._rec_proc: Optional[subprocess.Popen] = None
        self._rec_raw_path: Optional[Path] = None
        self._rec_is_raw_pcm: bool = False
        self._rec_file_handle = None
        self._tts_play_proc: Optional[subprocess.Popen] = None

        self._cleanup_corrupt_tts_cache()
        self._ensure_builtin_sfx()

    def _cleanup_corrupt_tts_cache(self) -> None:
        try:
            for f in self.tts_cache_dir.glob("*.mp3"):
                if f.stat().st_size < 400:
                    f.unlink(missing_ok=True)
        except Exception:
            pass

    def _ensure_builtin_sfx(self) -> None:
        specs = {
            "pop": [(520, 0.06, 0.35), (780, 0.07, 0.30)],
            "boom": [(95, 0.12, 0.65), (58, 0.28, 0.55)],
            "fail": [(330, 0.14, 0.40), (260, 0.16, 0.38), (195, 0.28, 0.36)],
            "win": [(523, 0.09, 0.35), (659, 0.09, 0.35), (784, 0.18, 0.38)],
            "honk": [(440, 0.11, 0.45), (390, 0.14, 0.42)],
            "rick": [(293, 0.12, 0.32), (329, 0.12, 0.32), (392, 0.12, 0.32), (329, 0.12, 0.32), (493, 0.22, 0.35)],
        }
        sr = 22050
        for name, notes in specs.items():
            out = self.sfx_cache_dir / f"{name}.wav"
            if out.exists():
                continue
            samples = []
            for freq, dur, amp in notes:
                n = int(sr * dur)
                for i in range(n):
                    t = i / sr
                    env = min(1.0, i / 120.0) * min(1.0, (n - i) / 250.0)
                    val = math.sin(2 * math.pi * freq * t) * amp * env
                    samples.append(int(max(-1.0, min(1.0, val)) * 32767))
            try:
                with wave.open(str(out), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(sr)
                    wf.writeframes(struct.pack("<" + "h" * len(samples), *samples))
            except Exception:
                pass

    def play_audio_file(self, path: Path, volume: float = 0.8, is_tts: bool = False) -> None:
        if not path.exists() or path.stat().st_size < 200:
            return
        if is_tts and self._tts_play_proc and self._tts_play_proc.poll() is None:
            try:
                self._tts_play_proc.terminate()
            except Exception:
                pass

        vol_pct = max(0, min(100, int(volume * 100)))
        proc = None
        if shutil.which("mpv"):
            proc = subprocess.Popen(
                ["mpv", "--no-video", "--really-quiet", f"--volume={vol_pct}", str(path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        elif shutil.which("pw-play"):
            proc = subprocess.Popen(
                ["pw-play", f"--volume={volume:.2f}", str(path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        elif shutil.which("paplay"):
            proc = subprocess.Popen(
                ["paplay", str(path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        if is_tts:
            self._tts_play_proc = proc

    def play_sfx(self, sfx_ref: str, volume: float = 0.6) -> None:
        if not sfx_ref or sfx_ref == "none":
            return
        p = Path(sfx_ref)
        if not p.is_absolute():
            p = self.sfx_cache_dir / f"{sfx_ref}.wav"
        self.play_audio_file(p, volume=volume, is_tts=False)

    # ---- Recording & STT (Rock-solid raw PCM via parec -> valid WAV header) ----
    def is_recording(self) -> bool:
        return self._rec_proc is not None and self._rec_proc.poll() is None

    def start_recording(self) -> bool:
        if self.is_recording():
            return False
        ts = int(time.time() * 1000)

        # Prefer parec writing raw s16le 16kHz mono PCM (immune to broken WAV headers on stop!)
        if shutil.which("parec"):
            raw_path = Path(tempfile.gettempdir()) / f"ag_avatar_rec_{ts}.pcm"
            try:
                fh = open(raw_path, "wb")
                self._rec_file_handle = fh
                self._rec_raw_path = raw_path
                self._rec_is_raw_pcm = True
                self._rec_proc = subprocess.Popen(
                    ["parec", "--format=s16le", "--rate=16000", "--channels=1"],
                    stdout=fh,
                    stderr=subprocess.DEVNULL,
                )
                self._logger.info("STT recording started via parec -> %s", raw_path)
                return True
            except Exception as e:
                self._logger.error("parec failed: %s", e)

        if shutil.which("pw-record"):
            wav_path = Path(tempfile.gettempdir()) / f"ag_avatar_rec_{ts}.wav"
            self._rec_raw_path = wav_path
            self._rec_is_raw_pcm = False
            self._rec_proc = subprocess.Popen(
                ["pw-record", "--rate=16000", "--channels=1", "--format=s16", str(wav_path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self._logger.info("STT recording started via pw-record -> %s", wav_path)
            return True

        return False

    def stop_recording(self) -> Tuple[Optional[Path], float]:
        """Stop recording, finalize a clean WAV file, and return (wav_path, peak_level_0_to_1)."""
        if not self._rec_proc:
            return (None, 0.0)
        try:
            self._rec_proc.send_signal(signal.SIGINT)
            self._rec_proc.wait(timeout=2)
        except Exception:
            try:
                self._rec_proc.terminate()
                self._rec_proc.wait(timeout=1)
            except Exception:
                try:
                    self._rec_proc.kill()
                except Exception:
                    pass
        self._rec_proc = None

        if self._rec_file_handle:
            try:
                self._rec_file_handle.flush()
                self._rec_file_handle.close()
            except Exception:
                pass
            self._rec_file_handle = None

        src = self._rec_raw_path
        self._rec_raw_path = None
        if not src or not src.exists():
            return (None, 0.0)

        if self._rec_is_raw_pcm:
            pcm_bytes = src.read_bytes()
            src.unlink(missing_ok=True)
            if len(pcm_bytes) < 3200:
                self._logger.warning("STT captured too little PCM: %d bytes", len(pcm_bytes))
                return (None, 0.0)
            # Compute peak amplitude to detect muted/silent microphone
            n_samples = len(pcm_bytes) // 2
            samples = struct.unpack("<" + "h" * n_samples, pcm_bytes[: n_samples * 2])
            peak = max(abs(x) for x in samples) / 32768.0 if samples else 0.0
            wav_path = src.with_suffix(".wav")
            with wave.open(str(wav_path), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(16000)
                wf.writeframes(pcm_bytes[: n_samples * 2])
            self._logger.info("STT finalized WAV: %d bytes, peak=%.4f", len(pcm_bytes), peak)
            return (wav_path, peak)

        size = src.stat().st_size
        self._logger.info("STT pw-record WAV size: %d bytes", size)
        return (src if size > 1024 else None, 0.5)

    def transcribe(
        self,
        wav_path: Path,
        model_size: str = "base",
        language: str = "ru",
        compute_pref: str = "auto",
    ) -> str:
        device, compute_type = resolve_device(compute_pref)
        sig = (model_size, device, compute_type)
        try:
            from faster_whisper import WhisperModel
            import numpy as np
        except ImportError as e:
            self._logger.error("faster_whisper/numpy not installed: %s", e)
            return ""

        try:
            # Read 16kHz s16le WAV directly into float32 numpy array — completely bypasses PyAV (av.open metadata_errors bug)!
            with wave.open(str(wav_path), "rb") as wf:
                raw_pcm = wf.readframes(wf.getnframes())
            audio_np = np.frombuffer(raw_pcm, dtype=np.int16).astype(np.float32) / 32768.0
            if audio_np.size < 1600:
                return ""

            if self._whisper_model is None or self._whisper_sig != sig:
                self._logger.info("Loading WhisperModel(%s, device=%s, compute=%s)", model_size, device, compute_type)
                self._whisper_model = WhisperModel(model_size, device=device, compute_type=compute_type)
                self._whisper_sig = sig
            self._last_stt_use = time.time()
            lang_arg = None if language == "auto" else language
            segments, _info = self._whisper_model.transcribe(
                audio_np,
                language=lang_arg,
                vad_filter=False,
                beam_size=2,
            )
            text = " ".join(s.text.strip() for s in segments).strip()
            self._logger.info("STT transcript: %r", text)
            return text
        except Exception as e:
            self._logger.error("STT error on %s: %s", device, e)
            if device == "cuda":
                try:
                    with wave.open(str(wav_path), "rb") as wf:
                        raw_pcm = wf.readframes(wf.getnframes())
                    audio_np = np.frombuffer(raw_pcm, dtype=np.int16).astype(np.float32) / 32768.0
                    self._whisper_model = WhisperModel(model_size, device="cpu", compute_type="int8")
                    self._whisper_sig = (model_size, "cpu", "int8")
                    segments, _info = self._whisper_model.transcribe(
                        audio_np,
                        language=None if language == "auto" else language,
                        vad_filter=False,
                        beam_size=2,
                    )
                    text = " ".join(s.text.strip() for s in segments).strip()
                    self._logger.info("STT CPU fallback transcript: %r", text)
                    return text
                except Exception as e2:
                    self._logger.error("STT CPU fallback error: %s", e2)
                    return ""
            return ""
        finally:
            try:
                wav_path.unlink(missing_ok=True)
            except Exception:
                pass

    def force_unload_stt(self) -> None:
        """Immediately release Whisper model from RAM/VRAM (e.g. entering Game Mode)."""
        if self._whisper_model is not None:
            self._whisper_model = None
            self._whisper_sig = None
            gc.collect()
            self._logger.info("Whisper model unloaded from RAM/VRAM")

    def maybe_unload_stt(self, unload_minutes: int) -> None:
        if unload_minutes <= 0 or self._whisper_model is None:
            return
        if (time.time() - self._last_stt_use) > unload_minutes * 60:
            self.force_unload_stt()

    def transcribe_gemini_api(
        self,
        wav_path: Path,
        api_key: str,
        model: str = "gemini-2.5-flash-lite",
        language: str = "ru",
    ) -> Tuple[str, int, int]:
        """Cloud STT via Gemini Flash-Lite inline audio (0 MB VRAM/RAM, ~120 tokens/phrase on Free Tier)."""
        if not api_key:
            return ("", 0, 0)
        try:
            audio_b64 = base64.b64encode(wav_path.read_bytes()).decode("ascii")
            lang_hint = "на русском (допускаются английские названия программ/песен)" if language == "ru" else f"in {language}"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            payload = {
                "contents": [
                    {
                        "role": "user",
                        "parts": [
                            {"text": f"Транскрибируй речь максимально точно {lang_hint}. Верни ТОЛЬКО текст фразы без кавычек и пояснений."},
                            {"inlineData": {"mimeType": "audio/wav", "data": audio_b64}},
                        ],
                    }
                ],
                "generationConfig": {"temperature": 0.0, "maxOutputTokens": 120},
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            usage = body.get("usageMetadata") or {}
            text = (
                body.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            self._logger.info("Gemini STT transcript: %r", text)
            return (text, int(usage.get("promptTokenCount", 0)), int(usage.get("candidatesTokenCount", 0)))
        except Exception as e:
            self._logger.error("Gemini STT error: %s", e)
            return ("", 0, 0)
        finally:
            try:
                wav_path.unlink(missing_ok=True)
            except Exception:
                pass

    # ---- TTS (Gemini Flash-Lite TTS / edge-tts / Piper) ----
    def _clean_for_tts(self, text: str) -> str:
        t = EMOJI_RE.sub("", text or "")
        t = re.sub(r"[*_`~#<>]+", " ", t)
        t = re.sub(r"\s+", " ", t).strip()
        return t

    async def speak(
        self,
        text: str,
        engine: str = "edge-tts",
        voice: str = "ru-RU-DmitryNeural",
        rate: float = 1.05,
        volume: float = 0.85,
        compute_pref: str = "auto",
        api_key: str = "",
        gemini_tts_model: str = "gemini-3.8-flash-lite-tts",
        gemini_tts_voice: str = "Puck",
    ) -> None:
        clean = self._clean_for_tts(text)
        if not clean:
            return

        if engine == "gemini-tts" and api_key:
            g_key = hashlib.sha256(f"gemini|{gemini_tts_model}|{gemini_tts_voice}|{clean}".encode("utf-8")).hexdigest()[:16]
            out_wav = self.tts_cache_dir / f"gem_{g_key}.wav"
            if out_wav.exists() and out_wav.stat().st_size < 400:
                out_wav.unlink(missing_ok=True)
            if not out_wav.exists():
                ok = await asyncio.to_thread(
                    self._synth_gemini_tts, clean, api_key, gemini_tts_model, gemini_tts_voice, out_wav
                )
                if not ok:
                    # Seamless fallback to edge-tts if Gemini TTS rate-limited/unavailable
                    engine = "edge-tts"
                else:
                    self.play_audio_file(out_wav, volume=volume, is_tts=True)
                    return
            else:
                self.play_audio_file(out_wav, volume=volume, is_tts=True)
                return

        cache_key = hashlib.sha256(f"{engine}|{voice}|{rate:.2f}|{clean}".encode("utf-8")).hexdigest()[:16]

        if engine == "edge-tts":
            # Guard against stale non-Edge voice names (e.g. 'ru_RU-ruslan')
            if not voice or "Neural" not in voice:
                self._logger.warning("Replacing invalid edge-tts voice %r with ru-RU-DmitryNeural", voice)
                voice = "ru-RU-DmitryNeural"
            cache_key = hashlib.sha256(f"{engine}|{voice}|{rate:.2f}|{clean}".encode("utf-8")).hexdigest()[:16]
            out_mp3 = self.tts_cache_dir / f"{cache_key}.mp3"
            if out_mp3.exists() and out_mp3.stat().st_size < 400:
                out_mp3.unlink(missing_ok=True)
            if not out_mp3.exists():
                ok = await self._synth_edge_tts(clean, voice, rate, out_mp3)
                if not ok:
                    # Retry once with default rate in case of transient edge-tts hiccup
                    ok = await self._synth_edge_tts(clean, voice, 1.0, out_mp3)
                if not ok:
                    out_mp3.unlink(missing_ok=True)
                    await self._speak_piper_if_available(clean, volume, compute_pref)
                    return
            self.play_audio_file(out_mp3, volume=volume, is_tts=True)
            return

        if engine == "piper":
            ok = await self._speak_piper_if_available(clean, volume, compute_pref)
            if not ok and shutil.which("spd-say"):
                subprocess.Popen(["spd-say", "-l", "ru", clean], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return

        if shutil.which("spd-say"):
            subprocess.Popen(["spd-say", "-l", "ru", clean], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _synth_gemini_tts(self, text: str, api_key: str, model: str, voice_name: str, out_wav: Path) -> bool:
        """Synthesize natural speech using Google Gemini Flash-Lite TTS (REST, Free Tier)."""
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": text}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {"voiceName": voice_name or "Puck"}
                    }
                },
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
            parts = body.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            for p in parts:
                inline = p.get("inlineData") or p.get("inline_data")
                if inline and inline.get("data"):
                    raw_audio = base64.b64decode(inline["data"])
                    mime = (inline.get("mimeType") or inline.get("mime_type") or "").lower()
                    if "wav" in mime:
                        out_wav.write_bytes(raw_audio)
                    else:
                        # Gemini TTS returns 24kHz 16-bit signed little-endian mono PCM (audio/L16;rate=24000)
                        rate_hz = 24000
                        m_rate = re.search(r"rate=(\d+)", mime)
                        if m_rate:
                            rate_hz = int(m_rate.group(1))
                        with wave.open(str(out_wav), "wb") as wf:
                            wf.setnchannels(1)
                            wf.setsampwidth(2)
                            wf.setframerate(rate_hz)
                            wf.writeframes(raw_audio)
                    return out_wav.exists() and out_wav.stat().st_size > 400
            return False
        except Exception as e:
            self._logger.warning("Gemini TTS (%s) failed: %s", model, e)
            return False

    async def _synth_edge_tts(self, text: str, voice: str, rate: float, out_path: Path) -> bool:
        tmp_path = out_path.with_suffix(".tmp.mp3")
        try:
            import edge_tts
            pct = int(round((rate - 1.0) * 100))
            rate_str = f"{pct:+d}%"
            comm = edge_tts.Communicate(text, voice=voice, rate=rate_str)
            await asyncio.wait_for(comm.save(str(tmp_path)), timeout=10.0)
            if tmp_path.exists() and tmp_path.stat().st_size > 400:
                tmp_path.replace(out_path)
                return True
            tmp_path.unlink(missing_ok=True)
            return False
        except Exception as e:
            self._logger.warning("edge-tts failed: %s", e)
            tmp_path.unlink(missing_ok=True)
            return False

    async def _speak_piper_if_available(self, text: str, volume: float, compute_pref: str = "auto") -> bool:
        piper_bin = shutil.which("piper") or str(self.data_dir / ".venv" / "bin" / "piper")
        model_path = self.data_dir / "piper_models" / "ru_RU-dmitri-medium.onnx"
        if Path(piper_bin).exists() and model_path.exists():
            out_wav = self.tts_cache_dir / f"piper_{hashlib.md5(text.encode()).hexdigest()[:12]}.wav"
            device, _ = resolve_device(compute_pref)
            cmd = [piper_bin, "--model", str(model_path), "--output_file", str(out_wav)]
            if device == "cuda":
                cmd.append("--cuda")
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await proc.communicate(input=text.encode("utf-8"))
            if out_wav.exists() and out_wav.stat().st_size > 400:
                self.play_audio_file(out_wav, volume=volume, is_tts=True)
                return True
        return False
