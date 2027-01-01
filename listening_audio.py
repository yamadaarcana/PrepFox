"""Optional server-side reader for clients without English speech synthesis.

Run the native engine in a short-lived subprocess. No shared voice state or
temporary audio files. Input is a JSON list of plain text turns over stdin.
"""
import ctypes as c
from functools import lru_cache
import io
import json
from pathlib import Path
import subprocess
import sys
import wave


def render(transcript, questions):
    turns = []
    for line in transcript.splitlines():
        line = line.strip()
        if line:
            turns.append((int(line.startswith("B: ")), line.removeprefix("A: ").removeprefix("B: ")))
    turns.extend((2, f"Question {i}. {stem}") for i, stem in enumerate(questions, 1))
    result = subprocess.run([sys.executable, str(Path(__file__).resolve())],
                            input=json.dumps(turns).encode(), capture_output=True, timeout=15, check=True)
    if not result.stdout.startswith(b"RIFF"):
        raise ValueError("No speech returned")
    return result.stdout


def _engine():
    import espeakng_loader

    engine = c.CDLL(espeakng_loader.get_library_path())
    folder = Path(espeakng_loader.get_data_path()).parent
    rate = engine.espeak_Initialize(2, 0, bytes(folder), 0)  # synchronous callback
    if not 8000 <= rate <= 48000:
        raise RuntimeError("Speech engine unavailable")
    return engine, rate


@lru_cache(maxsize=512)
def transcribe(text):
    """Estimate IPA for older saved answers that predate written pronunciations."""
    result = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--ipa"],
                            input=text.encode("utf-8"), capture_output=True, timeout=3, check=True)
    return result.stdout.decode("utf-8").strip()


def _ipa(text):
    engine, _ = _engine()
    if engine.espeak_SetVoiceByName(b"en-us") != 0:
        raise RuntimeError("No English voice")
    convert = engine.espeak_TextToPhonemes
    convert.argtypes = [c.POINTER(c.c_char_p), c.c_int, c.c_int]
    convert.restype = c.c_char_p
    source = c.c_char_p(text.encode("utf-8"))
    parts = []
    while source.value:
        part = convert(c.byref(source), 1, 2)  # UTF-8 text, IPA output
        if part:
            parts.append(part.decode("utf-8").strip())
    return " ".join(parts)


def synthesize(turns):
    engine, rate = _engine()
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setparams((1, 2, rate, 0, "NONE", ""))
        @c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_int, c.c_void_p)
        def collect(samples, length, events):
            if samples and length > 0:
                audio.writeframesraw(c.string_at(samples, length * 2))
            return 0

        engine.espeak_SetSynthCallback(collect)
        for speaker, text in turns:
            voice = (b"en-us", b"en+f3", b"en-us+m3")[speaker]
            if engine.espeak_SetVoiceByName(voice) != 0:
                raise RuntimeError("No English voice")
            engine.espeak_SetParameter(1, 155, 0)  # words per minute
            audio.writeframesraw(b"\0\0" * (rate if speaker == 2 else rate // 5))
            raw = text.encode("utf-8")
            # UTF-8 only. Disable SSML and phoneme markup for model-supplied text.
            if engine.espeak_Synth(raw, c.c_size_t(len(raw) + 1), 0, 1, 0, 1, None, None) != 0:
                raise RuntimeError("Speech synthesis failed")
    return output.getvalue()


if __name__ == "__main__":
    if sys.argv[1:] == ["--ipa"]:
        sys.stdout.buffer.write(_ipa(sys.stdin.buffer.read().decode("utf-8")).encode("utf-8"))
    else:
        sys.stdout.buffer.write(synthesize(json.load(sys.stdin.buffer)))
