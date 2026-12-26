import yt_dlp, os, glob, logging
from config import DOWNLOAD_DIR

logger = logging.getLogger(__name__)

def build_ydl_opts(user_cookie_path: str | None = None, attempt: int = 0) -> dict:
    opts = {
        "outtmpl": os.path.join(DOWNLOAD_DIR, "%(id)s.%(ext)s"),
        "format": "best[ext=mp4]/best",
        "quiet": True,
        "no_warnings": True,
        "retries": 3,
        "fragment_retries": 3,
        "geo_bypass": True,
        "nocheckcertificate": True,
        "ignoreerrors": False,
        "extractor_args": {
            "youtube": {
                # web_embedded ko pehle try karo (kuch age-restricted videos ke liye kaam karta hai)
                "player_client": ["web_embedded", "web", "android_vr"],
            }
        },
    }

    # Agar user ne cookies diye hain to use karo
    if user_cookie_path and os.path.exists(user_cookie_path):
        opts["cookiefile"] = user_cookie_path

    # Attempt 1: browser impersonation (Chrome)
    if attempt >= 1:
        opts["impersonate"] = "chrome"

    # Attempt 2: Firefox cookies-from-browser (agar system par Firefox hai)
    if attempt >= 2:
        opts["cookiesfrombrowser"] = ("firefox", None, None, None)

    return opts


def download_video(url: str, user_cookie_path: str | None = None) -> tuple[str, dict]:
    """
    Returns (filepath, info_dict). Multiple bypass strategies try karta hai.
    """
    last_error = None
    for attempt in range(3):
        try:
            opts = build_ydl_opts(user_cookie_path, attempt)
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
                filepath = ydl.prepare_filename(info)
                # kabhi kabhi ext alag hoti hai
                if not os.path.exists(filepath):
                    matches = glob.glob(os.path.join(DOWNLOAD_DIR, f"{info['id']}.*"))
                    if matches:
                        filepath = matches[0]
                logger.info(f"Download success on attempt {attempt}: {filepath}")
                return filepath, info
        except Exception as e:
            last_error = e
            logger.warning(f"Attempt {attempt} failed: {e}")

    raise RuntimeError(f"Download failed after 3 attempts: {last_error}")
