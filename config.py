import os
import json
import logging
from dotenv import load_dotenv
from logging.handlers import RotatingFileHandler

# Load the variables from the .env file
load_dotenv()

# ---------------------------------------------------------
# 🐝 THE SWARM UNPACKER
# ---------------------------------------------------------
# 1. Parse Multiple Bot Tokens
_tokens_raw = os.environ.get("BOT_TOKENS", "")
BOT_TOKENS = [x.strip() for x in _tokens_raw.split(",") if x.strip()]
TG_BOT_TOKEN = BOT_TOKENS[0] if BOT_TOKENS else os.environ.get("TG_BOT_TOKEN", "")

# 2. Parse Multiple Database Channels
_db_raw = os.environ.get("DB_CHANNELS", "")
DB_CHANNELS = [int(x.strip()) for x in _db_raw.split(",") if x.strip()]
CHANNEL_ID = DB_CHANNELS[0] if DB_CHANNELS else int(os.environ.get("CHANNEL_ID", "0"))

# 3. Parse Userbot Fleet (JSON format)
_userbot_raw = os.environ.get("USERBOT_FLEET", "[]")
try:
    USERBOT_FLEET = json.loads(_userbot_raw)
except json.JSONDecodeError:
    USERBOT_FLEET = []

# Fallback for old single-userbot setups
USERBOT_PHONE    = os.environ.get("USERBOT_PHONE", "")
USERBOT_API_ID   = int(os.environ.get("USERBOT_API_ID", os.environ.get("APP_ID", "0")))
USERBOT_API_HASH = os.environ.get("USERBOT_API_HASH", os.environ.get("API_HASH", ""))

if not USERBOT_FLEET and USERBOT_PHONE:
    USERBOT_FLEET = [{"phone": USERBOT_PHONE, "api_id": USERBOT_API_ID, "api_hash": USERBOT_API_HASH}]

# ---------------------------------------------------------
# ⚙️ STANDARD VARIABLES
# ---------------------------------------------------------
APP_ID           = int(os.environ.get("APP_ID", "0"))
API_HASH         = os.environ.get("API_HASH", "")
OWNER_ID         = int(os.environ.get("OWNER_ID", "0"))
PORT             = int(os.environ.get("PORT", "8081"))

DB_URI           = os.environ.get("DATABASE_URL", "")
DB_NAME          = os.environ.get("DATABASE_NAME", "ZyricBotz")

MAIN_CHANNEL_ID  = int(os.environ.get("MAIN_CHANNEL_ID", "0"))
PUBLIC_BOT_USERNAME = os.environ.get("PUBLIC_BOT_USERNAME", "AniVault777Bot")

FORCE_SUB_CHANNEL = int(os.environ.get("FORCE_SUB_CHANNEL", "0"))
JOIN_REQUEST_ENABLE = os.environ.get("JOIN_REQUEST_ENABLED", "False").lower() == "true"

AUTO_DELETE_SECONDS = 600
AUTO_DELETE_TIME = AUTO_DELETE_SECONDS
AUTO_DEL_SUCCESS_MSG = os.environ.get("AUTO_DEL_SUCCESS_MSG", "Message will be deleted in {time} seconds.")

TG_BOT_WORKERS   = int(os.environ.get("TG_BOT_WORKERS", "4"))
PROTECT_CONTENT  = os.environ.get("PROTECT_CONTENT", "False") == "True"
DISABLE_CHANNEL_BUTTON = os.environ.get("DISABLE_CHANNEL_BUTTON", "False") == "True"

START_PIC        = os.environ.get("START_PIC", "")
START_MSG        = os.environ.get("START_MESSAGE", "Hello {first}\n\nI am the AniList Bot. I store and track private anime files.")
FORCE_MSG        = os.environ.get("FORCE_SUB_MESSAGE", "Hello {first}\n\n<b>You need to join my Channel to use me.</b>")
USER_REPLY_TEXT  = os.environ.get("USER_REPLY_TEXT", "This is a file bot. Send a valid link.")
BOT_STATS_TEXT   = os.environ.get("BOT_STATS_TEXT", "Bot is running fine. Uptime: {uptime}")

# Parse the space-separated ADMINS list
try:
    ADMINS = [int(x) for x in os.environ.get("ADMINS", "").split()]
except ValueError:
    ADMINS = []
if OWNER_ID not in ADMINS and OWNER_ID != 0:
    ADMINS.append(OWNER_ID)

# ---------------------------------------------------------
# 📝 LOGGER CONFIGURATION
# ---------------------------------------------------------
LOG_FILE = "anilist_bot.log"
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s - %(levelname)s] - %(name)s - %(message)s",
    datefmt="%d-%b-%y %H:%M:%S",
    handlers=[
        RotatingFileHandler(LOG_FILE, maxBytes=50_000_000, backupCount=10),
        logging.StreamHandler()
    ]
)
logging.getLogger("pyrogram").setLevel(logging.WARNING)

def LOGGER(name: str) -> logging.Logger:
    return logging.getLogger(name)

# ---------------------------------------------------------
# 🛡️ THE GLOBAL ANILIST SHIELD (AIOHTTP MONKEY PATCH)
# ---------------------------------------------------------
import aiohttp
import asyncio

_orig_post = aiohttp.ClientSession.post

class _AniListRetryContextManager:
    def __init__(self, session, url, args, kwargs):
        self.session = session
        self.url = url
        self.args = args
        self.kwargs = kwargs
        self.resp = None

    async def __aenter__(self):
        for attempt in range(1, 8):
            try:
                self.resp = await _orig_post(self.session, self.url, *self.args, **self.kwargs).__aenter__()
                if self.resp.status == 200:
                    return self.resp
                
                status = self.resp.status
                await self.resp.__aexit__(None, None, None)
                self.resp = None
                
                if status == 429:
                    cooldown = 15 * attempt
                    print(f"🛡️ [AniList Shield] Rate Limit (429)! Pausing for {cooldown}s... (Attempt {attempt}/7)")
                    await asyncio.sleep(cooldown)
                    continue
                elif status >= 500:
                    print(f"🛡️ [AniList Shield] Server Error ({status}). Pausing 5s...")
                    await asyncio.sleep(5)
                    continue
                else:
                    self.resp = await _orig_post(self.session, self.url, *self.args, **self.kwargs).__aenter__()
                    return self.resp

            except asyncio.CancelledError:
                raise
            except Exception as e:
                if self.resp:
                    await self.resp.__aexit__(None, None, None)
                    self.resp = None
                print(f"🛡️ [AniList Shield] Network Error: {e}. Retrying in 5s...")
                await asyncio.sleep(5)
        
        self.resp = await _orig_post(self.session, self.url, *self.args, **self.kwargs).__aenter__()
        return self.resp

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.resp:
            await self.resp.__aexit__(exc_type, exc_val, exc_tb)

def safe_post(self, url, *args, **kwargs):
    if "graphql.anilist.co" in str(url):
        return _AniListRetryContextManager(self, url, args, kwargs)
    return _orig_post(self, url, *args, **kwargs)

aiohttp.ClientSession.post = safe_post
