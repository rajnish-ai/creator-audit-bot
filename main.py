import asyncio, logging, os, re
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from config import BOT_TOKEN, ADMIN_IDS
from crypto import save_user_key, get_user_key
from downloader import download_video
from analyzer import extract_frames, analyze_with_gemini
from youtube_api import fetch_youtube_metadata

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


class KeySetup(StatesGroup):
    waiting_gemini = State()
    waiting_youtube = State()
    waiting_cookies = State()


# ---------- HELPERS ----------

def extract_youtube_id(url: str) -> str | None:
    patterns = [
        r"(?:v=|/)([0-9A-Za-z_-]{11})(?:[?&/]|$)",
        r"youtu\.be/([0-9A-Za-z_-]{11})",
    ]
    for p in patterns:
        m = re.search(p, url)
        if m:
            return m.group(1)
    return None


def is_instagram_or_facebook(url: str) -> bool:
    return "instagram.com" in url or "facebook.com" in url or "fb.watch" in url


# ---------- START & KEY SETUP ----------

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    uid = message.from_user.id
    gemini = get_user_key(uid, "gemini")
    youtube = get_user_key(uid, "youtube")

    status = (
        f"🔑 **Aapki Keys:**\n"
        f"Gemini: {'✅ Set' if gemini else '❌ Missing'}\n"
        f"YouTube: {'✅ Set' if youtube else '❌ Missing'}\n\n"
        f"Keys set karne ke liye:\n"
        f"/set_gemini `<key>`\n"
        f"/set_youtube `<key>`\n"
        f"/set_cookies (optional — Instagram/Facebook private videos ke liye)\n\n"
        f"Phir koi bhi video/profile URL bhejo."
    )
    await message.reply(status, parse_mode="Markdown")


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
        "aur `.txt` file yahan **document** ke roop mein bhejo."
    )
    await state.set_state(KeySetup.waiting_cookies)


@dp.message(KeySetup.waiting_cookies, F.document)
async def receive_cookies(message: types.Message, state: FSMContext):
    doc = message.document
    if not doc.file_name.endswith(".txt"):
        await message.reply("❌ Sirf `.txt` cookie file bhejo.")
        return
    file = await bot.get_file(doc.file_id)
    path = f"cookies_{message.from_user.id}.txt"
    await bot.download_file(file.file_path, path)
    save_user_key(message.from_user.id, "cookies_path", path)
    await state.clear()
    await message.reply("✅ Cookies save ho gaye. Ab Instagram/Facebook URL bhejo.")


# ---------- MAIN URL HANDLER ----------

@dp.message(F.text.regexp(r"https?://"))
async def handle_url(message: types.Message):
    uid = message.from_user.id
    url = message.text.strip()

    gemini_key = get_user_key(uid, "gemini")
    if not gemini_key:
        await message.reply("❌ Pehle `/set_gemini <key>` se apni Gemini key set karo.")
        return

    youtube_key = get_user_key(uid, "youtube")
    cookie_path = get_user_key(uid, "cookies_path")

    status_msg = await message.reply("⏳ Video download aur analyze ho raha hai... (1-2 min lag sakte hain)")

    try:
        # 1. Download
        video_path, info = await asyncio.to_thread(download_video, url, cookie_path)

        # 2. Metadata
        meta = {
            "title": info.get("title", "Unknown"),
            "tags": info.get("tags", []),
            "views": info.get("view_count"),
            "description": info.get("description", ""),
        }

        # YouTube ho to API se extra metadata
        yt_id = extract_youtube_id(url)
        if yt_id and youtube_key:
            api_meta = await fetch_youtube_metadata(yt_id, youtube_key)
            if api_meta and "error" not in api_meta:
                meta.update(api_meta)

        # 3. Frames extract
        frames = await asyncio.to_thread(extract_frames, video_path, 1, 12)

        # 4. Gemini analysis
        transcript = info.get("description", "")[:2000]  # description ko transcript fallback bana rahe hain
        report = await asyncio.to_thread(
            analyze_with_gemini, frames, transcript, gemini_key, meta
        )

        # 5. Cleanup
        for f in frames:
            os.remove(f)
        if os.path.exists(video_path):
            os.remove(video_path)

        # 6. Send report
        final = (
            f"📊 **VIDEO AUDIT REPORT**\n\n"
            f"🎬 {meta['title']}\n"
            f"👁️ Views: {meta.get('views', 'N/A')}\n"
            f"🏷️ Tags: {', '.join(meta.get('tags', [])[:5]) or 'N/A'}\n\n"
            f"{report}"
        )
        await status_msg.edit_text(final[:4096], parse_mode="Markdown")

    except Exception as e:
        await status_msg.edit_text(f"❌ Error: {str(e)[:500]}")


# ---------- MAIN ----------

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
