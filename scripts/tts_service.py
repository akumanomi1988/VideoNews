"""Production TTS dispatch without loading optional local models into Studio."""
import json
import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
KOKORO_VOICES = ("em_alex", "ef_dora", "em_santa")
MALE_KOKORO_VOICES = ("em_alex", "em_santa")


def kokoro_status(config):
    settings = config["tts_kokoro"]
    runtime = ROOT / settings["python"]
    models = ROOT / settings["model_dir"]
    alignment = models / "alignment" / ("models--Systran--faster-whisper-" + settings["alignment_model"]) / "snapshots"
    aligned_model_present = alignment.is_dir() and any(
        all((snapshot / name).is_file() for name in ("model.bin", "config.json", "tokenizer.json"))
        for snapshot in alignment.iterdir())
    ready = runtime.is_file() and all((models / n).is_file() for n in ("kokoro-v1.0.onnx", "voices-v1.0.bin"))
    return {"available": ready, "model": "kokoro-v1.0.onnx", "voice": settings["voice"],
            "device": "cpu", "alignment_model": settings["alignment_model"],
            "alignment_model_present": aligned_model_present,
            "ready_for_live_test": ready and aligned_model_present,
            "verification": "Presence check only; see project voice_report.json for live alignment evidence"}


def synthesize(text, folder, config, provider=None, voice=None, speed=None):
    # Preserve deliberate choices made by existing MCP callers.
    if not provider:
        if voice and voice.endswith("Neural"):
            provider = "edge"
        elif voice in KOKORO_VOICES:
            provider = "kokoro"
        else:
            provider = config["tts"]["provider"]
    if provider not in ("auto", "voicebox", "kokoro", "edge"):
        raise ValueError("Studio TTS provider must be auto, voicebox, kokoro or edge")
    folder = Path(folder)
    if provider == "edge":
        from scripts.AI.text_to_speech import TTSEdge
        voice = voice or config["tts_edge"]["voice"]
        if not re.fullmatch(r"[a-z]{2}-[A-Z]{2}-[A-Za-z0-9]+Neural", voice):
            raise ValueError("Invalid Edge TTS voice name")
        TTSEdge(output_dir=str(folder)).text_to_speech_file(text, language=voice[:2], voice=voice,
            output_path=str(folder / "narration.mp3"), srt_path=str(folder / "word_boundaries.srt"))
        return {"provider": provider, "voice": voice, "alignment": "Edge word boundary events"}
    settings = config["tts_kokoro"]
    speed = float(speed if speed is not None else settings["speed"])
    if not .75 <= speed <= 1.25:
        raise ValueError("Local TTS speed must be 0.75-1.25")
    if provider == "kokoro" and (voice or settings["voice"]) not in KOKORO_VOICES:
        raise ValueError("Kokoro requires a supported Spanish voice")
    if settings["device"] != "cpu":
        raise ValueError("This Kokoro production runtime supports CPU only")
    ready = kokoro_status(config)
    if provider == "kokoro":
        return _synthesize_kokoro(text, folder, config, voice or settings["voice"], speed, ready)

    from scripts.voicebox_client import candidates

    if not ready["alignment_model_present"] or not (ROOT / settings["python"]).is_file():
        raise RuntimeError("Local acoustic alignment unavailable; run setup_local_voice.ps1")
    voicebox = config["tts_voicebox"]
    attempts = []
    for target in candidates(voicebox, voice or voicebox["profile"],
                             explicit=bool(voice) and provider == "voicebox"):
        try:
            report = _run_worker(text, folder, settings, target["profile_name"], speed, target)
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            attempts.append({"location": target["location"], "status": "failed",
                             "reason": str(exc).splitlines()[-1][:300]})
            continue
        report["routing"] = attempts + [{"location": target["location"], "status": "selected"}]
        return _finish_audio(folder, config, report)
    if not attempts:
        attempts.append({"status": "no_voicebox_with_compatible_profile"})
    if provider == "voicebox":
        raise RuntimeError(f"Voicebox narration failed: {attempts[-1]}")
    fallback_voice = voice if voice in MALE_KOKORO_VOICES else settings["voice"]
    if fallback_voice not in MALE_KOKORO_VOICES:
        fallback_voice = "em_alex"
    return _synthesize_kokoro(text, folder, config, fallback_voice, speed, ready, attempts)


def _synthesize_kokoro(text, folder, config, voice, speed, ready, attempts=None):
    if not ready["ready_for_live_test"]:
        raise RuntimeError("Kokoro runtime/model/alignment unavailable; run setup_local_voice.ps1")
    report = _run_worker(text, folder, config["tts_kokoro"], voice, speed)
    if attempts:
        report["routing"] = attempts + [{"location": "kokoro_local", "status": "selected"}]
    return _finish_audio(folder, config, report)


def _run_worker(text, folder, settings, voice, speed, target=None):
    request = folder / "voice_request.json"
    data = {"text": text, "voice": voice, "speed": speed,
        "output_dir": str(folder.resolve()), "model_dir": str((ROOT / settings["model_dir"]).resolve()),
        "alignment_model": settings["alignment_model"]}
    if target:
        data["voicebox"] = target
    request.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    result = subprocess.run([str(ROOT / settings["python"]), str(ROOT / "scripts/kokoro_worker.py"),
                              "--request", str(request.resolve())], capture_output=True,
                              stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", timeout=3600)
    if result.returncode:
        label = "Voicebox" if target else "Kokoro"
        raise RuntimeError(f"{label} synthesis/alignment failed: " + result.stderr[-1800:])
    return json.loads((folder / "voice_report.json").read_text(encoding="utf-8"))


def _finish_audio(folder, config, report):
    if config.get("tts", {}).get("export_mp3", False):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(folder / "narration.wav"),
                    "-codec:a", "libmp3lame", "-q:a", "2", str(folder / "narration.mp3")],
                       stdin=subprocess.DEVNULL, check=True, capture_output=True, timeout=120)
    if "routing" in report:
        (folder / "voice_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
