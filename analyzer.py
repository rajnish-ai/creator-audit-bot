import subprocess, os, glob, json
from config import FRAME_DIR, GEMINI_MODEL
from google import genai
from google.genai import types

def extract_frames(video_path: str, fps: int = 1, max_frames: int = 12) -> list[str]:
    """
    Har second 1 frame nikaalo, max_frames tak.
    """
    out_pattern = os.path.join(FRAME_DIR, "frame_%04d.jpg")
    # pehle purane frames delete karo
    for f in glob.glob(os.path.join(FRAME_DIR, "frame_*.jpg")):
        os.remove(f)

    cmd = [
        "ffmpeg", "-i", video_path,
        "-vf", f"fps={fps}",
        "-vframes", str(max_frames),
        "-q:v", "2",
        out_pattern,
        "-y", "-loglevel", "error"
    ]
    subprocess.run(cmd, check=True)
    frames = sorted(glob.glob(os.path.join(FRAME_DIR, "frame_*.jpg")))
    return frames


def analyze_with_gemini(frames: list[str], transcript: str, api_key: str, meta: dict, hook_frames: list[str] | None = None) -> str:
    client = genai.Client(api_key=api_key)

    # frames ko inline parts mein convert karo
    image_parts = []
    for fp in (hook_frames or [])[:9]:
        with open(fp, "rb") as f:
            image_parts.append(types.Part.from_bytes(data=f.read(), mime_type="image/jpeg"))
    for fp in frames[:12]:
        with open(fp, "rb") as f:
            image_parts.append(types.Part.from_bytes(data=f.read(), mime_type="image/jpeg"))

    prompt = f"""
    You are a viral video analyst. The first attached frames are the HOOK frames (first 3 seconds, 3 frames per second), then frames at 1 frame per second for the rest. Also use the transcript below.
    Analyze the video and return a structured report in Hinglish/English mix.

    METADATA:
    Title: {meta.get('title')}
    Tags: {meta.get('tags')}
    Views: {meta.get('views')}

    TRANSCRIPT:
    {transcript[:4000]}

    RETURN EXACTLY THIS FORMAT:
    1. HOOK (first 3 seconds): Curiosity gap score 0-100, then EXACT timestamps:
       - 0.0s-0.5s: [visual + audio]
       - 0.5s-1.0s: [visual + audio]
       - 1.0s-1.5s: [visual + audio]
       - 1.5s-2.0s: [visual + audio]
       - 2.0s-3.0s: [visual + audio]
    2. PACING: Estimated cuts per minute, avg shot length, whether front-loaded.
    3. VIRAL TRIGGERS: 3-5 psychological/algorithmic reasons this video can go viral.
    4. AUDIO STRATEGY: Voice energy, music type, sound effects.
    5. TREND MATCH: Does it match current short-form trends? Which format (POV, tutorial, reaction, etc.)?
    6. REMIX TEMPLATE: A fill-in-the-blank hook formula for a similar video.
    """
    response = client.models.generate_content(model=GEMINI_MODEL, contents=image_parts + [prompt])
    return response.text


def extract_frames_hook(video_path: str) -> list[str]:
    """First 3 seconds, 3 fps = 9 frames for hook analysis"""
    out_pattern = os.path.join(FRAME_DIR, "hook_%04d.jpg")
    for f in glob.glob(os.path.join(FRAME_DIR, "hook_*.jpg")):
        os.remove(f)
    cmd = [
        "ffmpeg", "-i", video_path,
        "-t", "3",  # sirf first 3 seconds
        "-vf", "fps=3",
        "-q:v", "2",
        out_pattern, "-y", "-loglevel", "error"
    ]
    subprocess.run(cmd, check=True)
    return sorted(glob.glob(os.path.join(FRAME_DIR, "hook_*.jpg")))


_whisper_model = None

def transcribe_audio(video_path: str) -> str:
    """Video ki asli boli Whisper se sun kar transcript banao."""
    global _whisper_model
    if _whisper_model is None:
        from faster_whisper import WhisperModel
        _whisper_model = WhisperModel("base", device="cpu", compute_type="int8")
    audio_path = video_path + ".wav"
    subprocess.run([
        "ffmpeg", "-i", video_path, "-vn",
        "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
        audio_path, "-y", "-loglevel", "error"
    ], check=True)
    segments, _ = _whisper_model.transcribe(audio_path, language=None)
    text = " ".join(seg.text.strip() for seg in segments)
    os.remove(audio_path)
    return text
