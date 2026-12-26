import subprocess, os, glob, json
from config import FRAME_DIR, GEMINI_MODEL
import google.generativeai as genai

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


def analyze_with_gemini(frames: list[str], transcript: str, api_key: str, meta: dict) -> str:
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(GEMINI_MODEL)

    # frames ko inline parts mein convert karo
    image_parts = []
    for fp in frames[:12]:
        with open(fp, "rb") as f:
            image_parts.append({
                "mime_type": "image/jpeg",
                "data": f.read()
            })

    prompt = f"""
    You are a viral video analyst. Watch the attached frames (1 frame per second) and the transcript below.
    Analyze the video and return a structured report in Hinglish/English mix.

    METADATA:
    Title: {meta.get('title')}
    Tags: {meta.get('tags')}
    Views: {meta.get('views')}

    TRANSCRIPT:
    {transcript[:4000]}

    RETURN EXACTLY THIS FORMAT:
    1. HOOK (first 3 seconds): What visual/audio hook is used? Curiosity gap score 0-100.
    2. PACING: Estimated cuts per minute, avg shot length, whether front-loaded.
    3. VIRAL TRIGGERS: 3-5 psychological/algorithmic reasons this video can go viral.
    4. AUDIO STRATEGY: Voice energy, music type, sound effects.
    5. TREND MATCH: Does it match current short-form trends? Which format (POV, tutorial, reaction, etc.)?
    6. REMIX TEMPLATE: A fill-in-the-blank hook formula for a similar video.
    """
    response = model.generate_content(image_parts + [prompt])
    return response.text
