import asyncio, hashlib, html, json, logging, os, re
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from config import BOT_TOKEN, ADMIN_IDS
from crypto import save_user_key, get_user_key
from downloader import download_video
from analyzer import extract_frames, extract_frames_hook, transcribe_audio, analyze_with_gemini
from youtube_api import fetch_youtube_metadata, fetch_youtube_trending

logging.basicConfig(level=logging.INFO)

# VM ke proxy se Telegram tak jaane ke liye (Railway par proxy nahi hota, waha seedha chalega)
_proxy = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")
if _proxy:
    from aiogram.client.session.aiohttp import AiohttpSession
    bot = Bot(token=BOT_TOKEN, session=AiohttpSession(proxy=_proxy))
else:
    bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


class KeySetup(StatesGroup):
    waiting_gemini = State()
    waiting_youtube = State()
    waiting_cookies = State()


# ---------- HELPERS ----------

def extract_youtube_id(url: str) -> str | None:
    patterns = [
        r"(?:v=|/v/|youtu\.be/|/embed/|/shorts/|/live/)([0-9A-Za-z_-]{11})",
    ]
    for p in patterns:
        m = re.search(p, url)
        if m:
            return m.group(1)
    return None


def is_instagram_or_facebook(url: str) -> bool:
    return "instagram.com" in url or "facebook.com" in url or "fb.watch" in url


CACHE_FILE = "analysis_cache.json"

def cache_get(url: str) -> str | None:
    if not os.path.exists(CACHE_FILE):
        return None
    with open(CACHE_FILE) as f:
        data = json.load(f)
    return data.get(hashlib.md5(url.encode()).hexdigest())

def cache_set(url: str, report: str):
    data = {}
    if os.path.exists(CACHE_FILE):
        with open(CACHE_FILE) as f:
            data = json.load(f)
    data[hashlib.md5(url.encode()).hexdigest()] = report
    with open(CACHE_FILE, "w") as f:
        json.dump(data, f)


# ---------- START & KEY SETUP ----------

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    uid = message.from_user.id
    gemini = get_user_key(uid, "gemini")
    youtube = get_user_key(uid, "youtube")

    status = (
        f"🔑 <b>Aapki Keys:</b>\n"
        f"Gemini: {'✅ Set' if gemini else '❌ Missing'}\n"
        f"YouTube: {'✅ Set' if youtube else '❌ Missing'}\n\n"
        f"Keys set karne ke liye:\n"
        f"/set_gemini &lt;key&gt;\n"
        f"/set_youtube &lt;key&gt;\n"
        f"/set_cookies (optional — Instagram/Facebook private videos ke liye)\n"
        f"/trending &lt;niche&gt; (YouTube trending videos)\n\n"
        f"Phir koi bhi video/profile URL bhejo."
    )
    await message.reply(status, parse_mode="HTML")


@dp.message(Command("set_gemini"))
async def set_gemini(message: types.Message):
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.reply("Usage: /set_gemini <your_gemini_api_key>")
        return
    key = parts[1].strip()
    if len(key) < 20:
        await message.reply("❌ Key invalid lag rahi hai.")
        return
    save_user_key(message.from_user.id, "gemini", key)
    await message.reply("✅ Gemini API key encrypted save ho gayi. Ab video URL bhejo.")


@dp.message(Command("set_youtube"))
async def set_youtube(message: types.Message):
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.reply("Usage: /set_youtube <your_youtube_data_api_key>")
        return
    key = parts[1].strip()
    save_user_key(message.from_user.id, "youtube", key)
    await message.reply("✅ YouTube Data API key save ho gayi.")


@dp.message(Command("set_cookies"))
async def set_cookies(message: types.Message, state: FSMContext):
    await message.reply(
        "🍪 Apne browser se cookies export karo (Get cookies.txt LOCALLY extension) "
        "aur .txt file yahan document ke roop mein bhejo."
    )
    await state.set_state(KeySetup.waiting_cookies)


@dp.message(KeySetup.waiting_cookies, F.document)
async def receive_cookies(message: types.Message, state: FSMContext):
    doc = message.document
    if not doc.file_name.endswith(".txt"):
        await message.reply("❌ Sirf .txt cookie file bhejo.")
        return
    file = await bot.get_file(doc.file_id)
    path = f"cookies_{message.from_user.id}.txt"
    await bot.download_file(file.file_path, path)
    save_user_key(message.from_user.id, "cookies_path", path)
    await state.clear()
    await message.reply("✅ Cookies save ho gaye. Ab Instagram/Facebook URL bhejo.")


@dp.message(Command("trending"))
async def cmd_trending(message: types.Message):
    parts = message.text.split(maxsplit=1)
    niche = parts[1] if len(parts) > 1 else "general"
    youtube_key = get_user_key(message.from_user.id, "youtube")
    if not youtube_key:
        await message.reply("Pehle /set_youtube ke saath apni YouTube key set karo.")
        return
    status_msg = await message.reply(f"⏳ '{niche}' ke trending videos dhoondh raha hu...")
    try:
        videos = await fetch_youtube_trending(youtube_key, niche)
        if isinstance(videos, dict) and "error" in videos:
            await status_msg.edit_text(f"❌ Error: {videos['error'][:300]}")
            return
        if not videos:
            await status_msg.edit_text("Koi trending video nahi mila. Dusra niche try karo.")
            return
        lines = [f"🔥 <b>Trending: {html.escape(niche)}</b>\n"]
        for i, v in enumerate(videos, 1):
            lines.append(f"{i}. <b>{html.escape(v['title'])}</b>\n   👤 {html.escape(v['channel'])}\n   {v['url']}")
        lines.append("\nKisi bhi link ko yahi bhejo, audit report mil jayegi.")
        await status_msg.edit_text("\n".join(lines)[:4096], parse_mode="HTML")
    except Exception as e:
        await status_msg.edit_text(f"❌ Error: {str(e)[:300]}")


# ---------- MAIN URL HANDLER ----------

@dp.message(F.text.regexp(r"https?://"))
async def handle_url(message: types.Message):
    uid = message.from_user.id
    url = message.text.strip()

    gemini_key = get_user_key(uid, "gemini")
    if not gemini_key:
        await message.reply("❌ Pehle /set_gemini ke saath apni Gemini key set karo.")
        return

    youtube_key = get_user_key(uid, "youtube")
    cookie_path = get_user_key(uid, "cookies_path")

    cached = cache_get(url)
    if cached:
        await message.reply(cached[:4096], parse_mode="HTML")
        return

    status_msg = await message.reply("⏳ Video download aur analyze ho raha hai... (1-2 min lag sakte hain)")

    try:
        # 1. Download
        video_path, info = await asyncio.to_thread(download_video, url, cookie_path)

        # 2. Metadata
        meta = {
            "title": info.get("title") or "Unknown",
            "tags": info.get("tags") or info.get("categories") or [],
            "views": info.get("view_count") or info.get("concurrent_view_count") or "N/A",
            "description": info.get("description", ""),
            "like_count": info.get("like_count"),
            "comment_count": info.get("comment_count"),
            "uploader": info.get("uploader") or info.get("channel"),
            "duration": info.get("duration"),
        }

        # YouTube ho to API se extra metadata (API ka data zyada accurate hota hai)
        yt_id = extract_youtube_id(url)
        if yt_id and youtube_key:
            api_meta = await fetch_youtube_metadata(yt_id, youtube_key)
            if api_meta and "error" not in api_meta:
                meta["title"] = api_meta.get("title") or meta["title"]
                meta["tags"] = api_meta.get("tags") or meta["tags"]
                meta["views"] = api_meta.get("views") or meta["views"]
                meta["likes"] = api_meta.get("likes")
                meta["comments"] = api_meta.get("comments")

        # Instagram/Facebook ke liye
        if "instagram.com" in url or "facebook.com" in url:
            meta["likes"] = info.get("like_count") or "N/A"
            meta["comments"] = info.get("comment_count") or "N/A"
            meta["views"] = info.get("view_count") or "N/A (Instagram/FB hides views without login)"

        # 3. Frames extract (hook ke 9 + baaki 12)
        frames = await asyncio.to_thread(extract_frames, video_path, 1, 12)
        hook_frames = await asyncio.to_thread(extract_frames_hook, video_path)

        # 4. Whisper se asli transcript (fail ho to description fallback)
        try:
            transcript = await asyncio.to_thread(transcribe_audio, video_path)
        except Exception:
            transcript = ""
        if not transcript.strip():
            transcript = info.get("description", "")[:2000]

        # 5. Gemini analysis
        report = await asyncio.to_thread(
            analyze_with_gemini, frames, transcript, gemini_key, meta, hook_frames
        )

        # 6. Cleanup
        for f in frames + hook_frames:
            os.remove(f)
        if os.path.exists(video_path):
            os.remove(video_path)

        # 7. Send report
        views = meta.get("views") or "N/A"
        likes = meta.get("likes") or meta.get("like_count") or "N/A"
        comments = meta.get("comments") or meta.get("comment_count") or "N/A"
        tags = meta.get("tags") or []
        tag_str = ", ".join(tags[:6]) if tags else "N/A"

        final = (
            f"📊 <b>VIDEO AUDIT REPORT</b>\n\n"
            f"🎬 <b>{html.escape(str(meta['title']))}</b>\n"
            f"👤 {html.escape(str(meta.get('uploader') or 'Unknown'))}\n"
            f"👁️ Views: {views}  |  ❤️ Likes: {likes}  |  💬 Comments: {comments}\n"
            f"⏱️ Duration: {meta.get('duration', 'N/A')}s\n"
            f"🏷️ Tags: {html.escape(tag_str)}\n\n"
            f"{html.escape(report)}"
        )
        cache_set(url, final)
        await status_msg.edit_text(final[:4096], parse_mode="HTML")

    except Exception as e:
        await status_msg.edit_text(f"❌ Error: {str(e)[:500]}")


# ---------- MAIN ----------

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
