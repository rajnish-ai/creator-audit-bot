# Creator Audit Bot — by Rajnish Kumar

Telegram bot jo kisi bhi video (YouTube / Instagram / Facebook) ka link lekar
uski **viral audit report** deta hai: hook score, pacing, viral triggers,
audio strategy, trend match aur remix template.

Har user apni khud ki **Gemini API key** (aur optional YouTube Data API key)
bot me set karta hai. Keys Fernet encryption ke saath save hoti hain.

## Features
- `/start` — keys ka status
- `/set_gemini <key>` — apni Gemini key set karo (encrypted save)
- `/set_youtube <key>` — YouTube Data API key (optional, extra metadata)
- `/set_cookies` — cookies.txt file (optional, private/login videos ke liye)
- Koi bhi video URL bhejo → 1-2 minute me audit report

## Kaise chalta hai
1. yt-dlp se video download (3 strategies: normal, Chrome impersonation, cookies)
2. ffmpeg se har second 1 frame, max 12 frames
3. Gemini 2.5 Flash frames + metadata dekh kar report banata hai

## Deploy (Railway / koi bhi Docker host)
1. Is repo ko Railway par deploy karo (Dockerfile ready hai, ffmpeg included).
2. Variables set karo:
   - `BOT_TOKEN` — BotFather se mila token
   - `FERNET_KEY` — generate karo:
     `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
   - `ADMIN_IDS` — apna Telegram user ID
3. Deploy. Bot polling mode me chalega, koi domain nahi chahiye.

## Local chalana
```bash
pip install -r requirements.txt
cp .env.example .env   # apni values bharo
python main.py
```
System par `ffmpeg` hona chahiye.

## Sach wali limits
- YouTube kabhi-kabhi server (datacenter) IP se download rok deta hai
  ("Sign in to confirm you're not a bot"). Har video 100% nahi chalega.
- Age-restricted (strict) aur private videos bina cookies ke nahi honge.
- Cookies matlab account ki chaabi — sirf apne account ki do,
  aur bot ko sirf bharose wale logo ko do.
- Report AI ki raay hai, viral hone ki guarantee nahi.

## Owner
Rajnish Kumar — AI Builder from India 🇮🇳
GitHub: https://github.com/rajnish-ai
