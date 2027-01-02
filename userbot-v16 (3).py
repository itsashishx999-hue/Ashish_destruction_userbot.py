import asyncio
import base64
import os
import pickle
import random
import re
import string
import sys
import time
import traceback
import dns.resolver
import aiohttp
from datetime import datetime, timezone, timedelta
from aiohttp import web
from motor.motor_asyncio import AsyncIOMotorClient
from gtts import gTTS

from telethon import TelegramClient, events, Button
from telethon.tl.functions.account import UpdateProfileRequest
from telethon.tl.functions.photos import UploadProfilePhotoRequest, DeletePhotosRequest
from telethon.tl.functions.users import GetFullUserRequest
from telethon.tl.functions.messages import SendReactionRequest
from telethon.tl.types import (
    MessageEmpty,
    ReactionEmoji,
    ReactionCustomEmoji,
    MessageEntityCustomEmoji,
    MessageEntityMention,
    MessageEntityMentionName,
)
from telethon.errors import (
    SessionPasswordNeededError,
    PhoneCodeInvalidError,
    PasswordHashInvalidError,
    UserNotParticipantError,
    FloodWaitError,
    UserIsBlockedError,
    PhoneNumberInvalidError,
    PhoneNumberBannedError,
    AboutTooLongError,
    AuthKeyDuplicatedError,
    AuthKeyInvalidError,
    UserDeactivatedBanError,
    RPCError,
)
from telethon.errors.common import AlreadyInConversationError
from telethon.sessions import StringSession
from telethon.tl.types import MessageEntityBlockquote, MessageEntityPre, MessageEntityTextUrl, MessageEntityUrl

# ============================================================
#                      CONFIGURATION
# ============================================================

API_ID = int(os.environ.get("API_ID", 36055068))
API_HASH = os.environ.get("API_HASH", "e62c399663de4721efb786f7cfc64022")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "8884266307:AAGIdwHBq5Jhl43Q6TDMkNsGgEP6a1K7_T8")
OWNER_ID = int(os.environ.get("OWNER_ID", 8882297263))
LOGGER_ID = int(os.environ.get("LOGGER_ID", -1004380807747))

raw_mongo = (
    os.environ.get("MONGO_URI")
    or os.environ.get("MONGO_URL")
    or os.environ.get("MONGODB_URI")
    or ""
).strip().strip("'").strip('"')

if not raw_mongo:
    raise ValueError("CRITICAL: MONGO_URI Environment Variable nahi mila! Render dashboard me check karein.")

MONGO_URI = raw_mongo
print(f"✅ [DATABASE] Connected to: {MONGO_URI.split('@')[-1] if '@' in MONGO_URI else 'Custom Mongo Host'}")

FORCE_CHANNEL = "ll_ASHISH_SUPPORT_ll"
OWNER_USERNAME = "ll_YOUR_NAGUMO_ll"

BRAND = "ᴀꜱʜɪꜱʜ x ʜᴏꜱᴛᴇʀ"
DISPLAY_BRAND = BRAND
MASTER = "ASHISH"
SIGNATURE = "ᴀꜱʜɪꜱʜ x ʜᴏꜱᴛᴇʀ"

START_TIME = time.monotonic()
PHOTO_CACHE_PATH = "welcome_photo.jpg"
VIDEO_CACHE_PATH = "welcome_video.mp4"

# ---- NEW: Welcome panel assets / links ----
WELCOME_VIDEO_URL = "https://files.catbox.moe/7n01w1.mp4"
WELCOME_VIDEO_CACHE = "ashish_welcome_video.mp4"
FORCE_JOIN_PHOTO_URL = "https://files.catbox.moe/2oiuva.png"
FORCE_JOIN_PHOTO_CACHE = "ashish_force_join.png"
SUPPORT_URL = "https://t.me/ll_ASHISH_SUPPORT_ll"
MY_HOME_URL = "https://t.me/+gCQ4kgEvubliYzA1"

CACHED_BOT_INFO = {"username": "Ashishxophsjs_bot", "display_name": "ASHISH BOT"}
CACHED_MEDIA = {"type": None, "path": None}

dns.resolver.default_resolver = dns.resolver.Resolver(configure=False)
dns.resolver.default_resolver.nameservers = ["8.8.8.8", "1.1.1.1"]

bot = TelegramClient("ashish_hoster_bot", API_ID, API_HASH)
mongo = AsyncIOMotorClient(MONGO_URI)
db = mongo["AshishHosterV5"]
sessions_col = db["sessions"]
settings_col = db["settings"]
bot_users_col = db["bot_users"]
special_msgs_col = db["special_raid_messages"]
raid_msgs_col = db["raid_messages"]
one_word_msgs_col = db["one_word_messages"]
beta_users_col = db["beta_users"]
admins_col = db["admins"]
antilink_settings_col = db["antilink_settings"]
custom_cmds_col = db["custom_commands"]

active_clients = {}
react_settings = {}  # owner_uid -> {"emoji": str, "custom_id": int} ya {} (off)

# Telegram sirf inhi emojis ko normal reaction me allow karta hai
ALLOWED_REACTIONS = "👍 👎 ❤ 🔥 🥰 👏 😁 🤔 🤯 😱 🤬 😢 🎉 🤩 🤮 💩 🙏 👌 🕊 🤡 🥱 🥴 😍 🐳 ❤‍🔥 🌚 🌭 💯 🤣 ⚡ 🍌 🏆 💔 🤨 😐 🍓 🍾 💋 🖕 😈 😴 😭 🤓 👻 👨‍💻 👀 🎃 🙈 😇 😨 🤝 ✍ 🤗 🫡 🎅 🎄 ☃ 💅 🤪 🗿 🆒 💘 🙉 🦄 😘 💊 🙊 😎 👾 🤷‍♂ 🤷 🤷‍♀ 😡".split()
active_login_chats = set()
backup_profiles = {}
user_afk_data = {}
user_timebio_tasks = {}

active_raids = {}
active_reply_raids = {}
active_special_raids = {}
active_special_reply_raids = {}
user_special_speeds = {}
auto_user_states = {}
auto_raid_active = {}
u_chup_targets = {}
u_chup_all = {}
u_cleaning_chats = {}
latest_target_msgs = {}
gm_gn_tag_tasks = {}
active_fun_anim_tasks = {}  # (owner_uid, chat_id) -> asyncio.Task, for .drama / .pacman

RAID_TEXTS = []

ONE_WORD_RAID_TEXTS = []

async def get_raid_messages():
    """Fetches owner-added raid messages (via /add_raid_message) from MongoDB.
    Falls back to RAID_TEXTS (empty by default) if nothing has been added yet."""
    cursor = raid_msgs_col.find({}).sort("line_num", 1)
    msgs = [doc["text"] async for doc in cursor if "text" in doc]
    return msgs if msgs else list(RAID_TEXTS)

async def get_one_word_messages():
    """Fetches owner-added one-word messages (via /add_one_word) from MongoDB.
    Falls back to ONE_WORD_RAID_TEXTS (empty by default) if nothing has been added yet."""
    cursor = one_word_msgs_col.find({}).sort("word_num", 1)
    msgs = [doc["text"] async for doc in cursor if "text" in doc]
    return msgs if msgs else list(ONE_WORD_RAID_TEXTS)

# ---- NEW: GM / GN tag messages (.gmtag / .gntag) ----
GM_TAG_MESSAGES = ['➠ ɢᴏᴏᴅ ᴍᴏʀɴɪɴɢ, ᴋᴇsᴇ ʜᴏ 🐱', '➠ ɢᴍ, sᴜʙʜᴀ ʜᴏ ɢʏɪ ᴜᴛʜɴᴀ ɴᴀʜɪ ʜᴀɪ ᴋʏᴀ 🌤️', '➠ ɢᴍ ʙᴀʙʏ, ᴄʜᴀɪ ᴘɪ ʟᴏ ☕', '➠ ᴊᴀʟᴅɪ ᴜᴛʜᴏ, sᴄʜᴏᴏʟ ɴᴀʜɪ ᴊᴀɴᴀ ᴋʏᴀ 🏫', '➠ ɢᴍ, ᴄʜᴜᴘ ᴄʜᴀᴘ ʙɪsᴛᴇʀ sᴇ ᴜᴛʜᴏ ᴠʀɴᴀ ᴘᴀɴɪ ᴅᴀʟ ᴅᴜɴɢɪ 🧊', '➠ ʙᴀʙʏ ᴜᴛʜᴏ ᴀᴜʀ ᴊᴀʟᴅɪ ғʀᴇsʜ ʜᴏ ᴊᴀᴏ, ɴᴀsᴛᴀ ʀᴇᴀᴅʏ ʜᴀɪ 🫕', '➠ ᴏғғɪᴄᴇ ɴᴀʜɪ ᴊᴀɴᴀ ᴋʏᴀ ᴊɪ ᴀᴀᴊ, ᴀʙʜɪ ᴛᴀᴋ ᴜᴛʜᴇ ɴᴀʜɪ 🏣', '➠ ɢᴍ ᴅᴏsᴛ, ᴄᴏғғᴇᴇ/ᴛᴇᴀ ᴋʏᴀ ʟᴏɢᴇ ☕🍵', '➠ ʙᴀʙʏ 8 ʙᴀᴊɴᴇ ᴡᴀʟᴇ ʜᴀɪ, ᴀᴜʀ ᴛᴜᴍ ᴀʙʜɪ ᴛᴋ ᴜᴛʜᴇ ɴᴀʜɪ 🕖', '➠ ᴋʜᴜᴍʙʜᴋᴀʀᴀɴ ᴋɪ ᴀᴜʟᴀᴅ ᴜᴛʜ ᴊᴀᴀ... ☃️', '➠ ɢᴏᴏᴅ ᴍᴏʀɴɪɴɢ ʜᴀᴠᴇ ᴀ ɴɪᴄᴇ ᴅᴀʏ... 🌄', '➠ ɢᴏᴏᴅ ᴍᴏʀɴɪɴɢ, ʜᴀᴠᴇ ᴀ ɢᴏᴏᴅ ᴅᴀʏ... 🪴', '➠ ɢᴏᴏᴅ ᴍᴏʀɴɪɴɢ, ʜᴏᴡ ᴀʀᴇ ʏᴏᴜ ʙᴀʙʏ 😇', '➠ ᴍᴜᴍᴍʏ ᴅᴇᴋʜᴏ ʏᴇ ɴᴀʟᴀʏᴋ ᴀʙʜɪ ᴛᴀᴋ sᴏ ʀʜᴀ ʜᴀɪ... 😵\u200d💫', '➠ ʀᴀᴀᴛ ʙʜᴀʀ ʙᴀʙᴜ sᴏɴᴀ ᴋʀ ʀʜᴇ ᴛʜᴇ ᴋʏᴀ, ᴊᴏ ᴀʙʜɪ ᴛᴋ sᴏ ʀʜᴇ ʜᴏ ᴜᴛʜɴᴀ ɴᴀʜɪ ʜᴀɪ ᴋʏᴀ... 😏', '➠ ʙᴀʙᴜ ɢᴏᴏᴅ ᴍᴏʀɴɪɴɢ ᴜᴛʜ ᴊᴀᴏ ᴀᴜʀ ɢʀᴏᴜᴘ ᴍᴇ sᴀʙ ғʀɪᴇɴᴅs ᴋᴏ ɢᴍ ᴡɪsʜ ᴋʀᴏ... 🌟', '➠ ᴘᴀᴘᴀ ʏᴇ ᴀʙʜɪ ᴛᴀᴋ ᴜᴛʜ ɴᴀʜɪ, sᴄʜᴏᴏʟ ᴋᴀ ᴛɪᴍᴇ ɴɪᴋᴀʟᴛᴀ ᴊᴀ ʀʜᴀ ʜᴀɪ... 🥲', '➠ ᴊᴀɴᴇᴍᴀɴ ɢᴏᴏᴅ ᴍᴏʀɴɪɴɢ, ᴋʏᴀ ᴋʀ ʀʜᴇ ʜᴏ ... 😅', '➠ ɢᴍ ʙᴇᴀsᴛɪᴇ, ʙʀᴇᴀᴋғᴀsᴛ ʜᴜᴀ ᴋʏᴀ... 🍳']

GN_TAG_MESSAGES = ['➠ ɢᴏᴏᴅ ɴɪɢʜᴛ 🌚', '➠ ᴄʜᴜᴘ ᴄʜᴀᴘ sᴏ ᴊᴀ 🙊', '➠ ᴘʜᴏɴᴇ ʀᴀᴋʜ ᴋᴀʀ sᴏ ᴊᴀ, ɴᴀʜɪ ᴛᴏ ʙʜᴏᴏᴛ ᴀᴀ ᴊᴀʏᴇɢᴀ..👻', '➠ ᴀᴡᴇᴇ ʙᴀʙᴜ sᴏɴᴀ ᴅɪɴ ᴍᴇɪɴ ᴋᴀʀ ʟᴇɴᴀ ᴀʙʜɪ sᴏ ᴊᴀᴏ..?? 🥲', '➠ ᴍᴜᴍᴍʏ ᴅᴇᴋʜᴏ ʏᴇ ᴀᴘɴᴇ ɢғ sᴇ ʙᴀᴀᴛ ᴋʀ ʀʜᴀ ʜ ʀᴀᴊᴀɪ ᴍᴇ ɢʜᴜs ᴋᴀʀ, sᴏ ɴᴀʜɪ ʀᴀʜᴀ 😜', '➠ ᴘᴀᴘᴀ ʏᴇ ᴅᴇᴋʜᴏ ᴀᴘɴᴇ ʙᴇᴛᴇ ᴋᴏ ʀᴀᴀᴛ ʙʜᴀʀ ᴘʜᴏɴᴇ ᴄʜᴀʟᴀ ʀʜᴀ ʜᴀɪ 🤭', '➠ ᴊᴀɴᴜ ᴀᴀᴊ ʀᴀᴀᴛ ᴋᴀ sᴄᴇɴᴇ ʙɴᴀ ʟᴇ..?? 🌠', '➠ ɢɴ sᴅ ᴛᴄ.. 🙂', '➠ ɢᴏᴏᴅ ɴɪɢʜᴛ sᴡᴇᴇᴛ ᴅʀᴇᴀᴍ ᴛᴀᴋᴇ ᴄᴀʀᴇ..?? ✨', '➠ ʀᴀᴀᴛ ʙʜᴜᴛ ʜᴏ ɢʏɪ ʜᴀɪ sᴏ ᴊᴀᴏ, ɢɴ..?? 🌌', '➠ ᴍᴜᴍᴍʏ ᴅᴇᴋʜᴏ 11 ʙᴀᴊɴᴇ ᴡᴀʟᴇ ʜᴀɪ ʏᴇ ᴀʙʜɪ ᴛᴀᴋ ᴘʜᴏɴᴇ ᴄʜᴀʟᴀ ʀʜᴀ ɴᴀʜɪ sᴏ ɴᴀʜɪ ʀʜᴀ 🕦', '➠ ᴋᴀʟ sᴜʙʜᴀ sᴄʜᴏᴏʟ ɴᴀʜɪ ᴊᴀɴᴀ ᴋʏᴀ, ᴊᴏ ᴀʙʜɪ ᴛᴀᴋ ᴊᴀɢ ʀʜᴇ ʜᴏ 🏫', '➠ ʙᴀʙᴜ, ɢᴏᴏᴅ ɴɪɢʜᴛ sᴅ ᴛᴄ..?? 😊', '➠ ᴀᴀᴊ ʙʜᴜᴛ ᴛʜᴀɴᴅ ʜᴀɪ, ᴀᴀʀᴀᴍ sᴇ ᴊᴀʟᴅɪ sᴏ ᴊᴀᴛɪ ʜᴏᴏɴ 🌼', '➠ ᴊᴀɴᴇᴍᴀɴ, ɢᴏᴏᴅ ɴɪɢʜᴛ 🌷', '➠ ᴍᴇ ᴊᴀ ʀᴀʜɪ sᴏɴᴇ, ɢɴ sᴅ ᴛᴄ 🏵️', '➠ ʜᴇʟʟᴏ ᴊɪ ɴᴀᴍᴀsᴛᴇ, ɢᴏᴏᴅ ɴɪɢʜᴛ 🍃', '➠ ʜᴇʏ, ʙᴀʙʏ ᴋᴋʀʜ..? sᴏɴᴀ ɴᴀʜɪ ʜᴀɪ ᴋʏᴀ ☃️', '➠ ɢᴏᴏᴅ ɴɪɢʜᴛ ᴊɪ, ʙʜᴜᴛ ʀᴀᴀᴛ ʜᴏ ɢʏɪ..? ⛄', '➠ ᴍᴇ ᴊᴀ ʀᴀʜɪ ʀᴏɴᴇ, ɪ ᴍᴇᴀɴ sᴏɴᴇ ɢᴏᴏᴅ ɴɪɢʜᴛ ᴊɪ 😁', '➠ ᴍᴀᴄʜʜᴀʟɪ ᴋᴏ ᴋᴇʜᴛᴇ ʜᴀɪ ғɪsʜ, ɢᴏᴏᴅ ɴɪɢʜᴛ ᴅᴇᴀʀ ᴍᴀᴛ ᴋʀɴᴀ ᴍɪss, ᴊᴀ ʀʜɪ sᴏɴᴇ 🌄', '➠ ɢᴏᴏᴅ ɴɪɢʜᴛ ʙʀɪɢʜᴛғᴜʟʟ ɴɪɢʜᴛ 🤭', '➠ ᴛʜᴇ ɴɪɢʜᴛ ʜᴀs ғᴀʟʟᴇɴ, ᴛʜᴇ ᴅᴀʏ ɪs ᴅᴏɴᴇ,, ᴛʜᴇ ᴍᴏᴏɴ ʜᴀs ᴛᴀᴋᴇɴ ᴛʜᴇ ᴘʟᴀᴄᴇ ᴏғ ᴛʜᴇ sᴜɴ... 😊', '➠ ᴍᴀʏ ᴀʟʟ ʏᴏᴜʀ ᴅʀᴇᴀᴍs ᴄᴏᴍᴇ ᴛʀᴜᴇ ❤️', '➠ ɢᴏᴏᴅ ɴɪɢʜᴛ sᴘʀɪɴᴋʟᴇs sᴡᴇᴇᴛ ᴅʀᴇᴀᴍ 💚', '➠ ɢᴏᴏᴅ ɴɪɢʜᴛ, ɴɪɴᴅ ᴀᴀ ʀʜɪ ʜᴀɪ 🥱', '➠ ᴅᴇᴀʀ ғʀɪᴇɴᴅ ɢᴏᴏᴅ ɴɪɢʜᴛ 💤', '➠ ʙᴀʙʏ ᴀᴀᴊ ʀᴀᴀᴛ ᴋᴀ sᴄᴇɴᴇ ʙɴᴀ ʟᴇ 🥰', '➠ ɪᴛɴɪ ʀᴀᴀᴛ ᴍᴇ ᴊᴀɢ ᴋᴀʀ ᴋʏᴀ ᴋᴀʀ ʀʜᴇ ʜᴏ sᴏɴᴀ ɴᴀʜɪ ʜᴀɪ ᴋʏᴀ 😜', '➠ ᴄʟᴏsᴇ ʏᴏᴜʀ ᴇʏᴇs sɴᴜɢɢʟᴇ ᴜᴘ ᴛɪɢʜᴛ,, ᴀɴᴅ ʀᴇᴍᴇᴍʙᴇʀ ᴛʜᴀᴛ ᴀɴɢᴇʟs, ᴡɪʟʟ ᴡᴀᴛᴄʜ ᴏᴠᴇʀ ʏᴏᴜ ᴛᴏɴɪɢʜᴛ... 💫']

PROTECTION_WARNING = "ᴛᴜ ᴀᴩɴᴇ ᴀꜱʜɪꜱʜ ʙᴀᴀᴩ ᴩᴇ ᴜꜱᴇʀʙᴏᴛ ʟᴀɢᴀʏᴇɢᴀ ᴋᴀʀᴜ ᴀʙʜɪ ᴛᴇʀɪ ɢᴜᴅᴅɪ ʟᴀʟ?"

# ============================================================
#                      FONTS & FORMATTING
# ============================================================

CUSTOM_FONT = str.maketrans({
    "a":"ᴀ", "b":"ʙ", "c":"ᴄ", "d":"ᴅ", "e":"ᴇ", "f":"ꜰ",
    "g":"ɢ", "h":"ʜ", "i":"ɪ", "j":"ᴊ", "k":"ᴋ", "l":"ʟ",
    "m":"ᴍ", "n":"ɴ", "o":"ᴏ", "p":"ᴩ", "q":"ǫ", "r":"ʀ",
    "s":"ꜱ", "t":"ᴛ", "u":"ᴜ", "v":"ᴠ", "w":"ᴡ", "x":"x",
    "y":"ʏ", "z":"ᴢ",
    "A":"ᴀ", "B":"ʙ", "C":"ᴄ", "D":"ᴅ", "E":"ᴇ", "F":"ꜰ",
    "G":"ɢ", "H":"ʜ", "I":"ɪ", "J":"ᴊ", "K":"ᴋ", "L":"ʟ",
    "M":"ᴍ", "N":"ɴ", "O":"ᴏ", "P":"ᴩ", "Q":"ǫ", "R":"ʀ",
    "S":"ꜱ", "T":"ᴛ", "U":"ᴜ", "V":"ᴠ", "W":"ᴡ", "X":"x",
    "Y":"ʏ", "Z":"ᴢ",
})

FLIP_MAP = {
    "a": "ɐ", "b": "q", "c": "ɔ", "d": "p", "e": "ǝ", "f": "ɟ", "g": "ƃ", "h": "ɥ",
    "i": "ᴉ", "j": "ɾ", "k": "ʞ", "l": "l", "m": "ɯ", "n": "u", "o": "o", "p": "d",
    "q": "b", "r": "ɹ", "s": "s", "t": "ʇ", "u": "n", "v": "ʌ", "w": "ʍ", "x": "x",
    "y": "ʎ", "z": "z", "A": "∀", "B": "ᗺ", "C": "Ɔ", "D": "ᗡ", "E": "Ǝ", "F": "Ⅎ",
    "G": "⅁", "H": "H", "I": "I", "J": "ſ", "K": "ʞ", "L": "˥", "M": "W", "N": "N",
    "O": "O", "P": "Ԁ", "Q": "Ό", "R": "ᴚ", "S": "S", "T": "⊥", "U": "∩", "V": "Λ",
    "W": "M", "X": "X", "Y": "⅄", "Z": "Z", "?": "¿", "!": "¡", ".": "˙", "_": "‾"
}

# ---- NEW: Bold italic serif font (used for "Hey, {name}" line) ----
BOLD_ITALIC_SERIF = {}
for _i, _ch in enumerate(string.ascii_uppercase):
    BOLD_ITALIC_SERIF[_ch] = chr(0x1D468 + _i)
for _i, _ch in enumerate(string.ascii_lowercase):
    BOLD_ITALIC_SERIF[_ch] = chr(0x1D482 + _i)

def bold_italic(text: str) -> str:
    return "".join(BOLD_ITALIC_SERIF.get(ch, ch) for ch in text)

BOLD_SERIF = {}
for _i, _ch in enumerate(string.ascii_uppercase):
    BOLD_SERIF[_ch] = chr(0x1D400 + _i)
for _i, _ch in enumerate(string.ascii_lowercase):
    BOLD_SERIF[_ch] = chr(0x1D41A + _i)

def bold_spaced_name(text: str) -> str:
    """Converts a name into spaced-out bold unicode letters, e.g. 'Ashish' -> '𝐀 𝐬 𝐡 𝐢 𝐬 𝐡'."""
    letters = [BOLD_SERIF.get(ch, ch) for ch in text if ch.strip()]
    return " ".join(letters) if letters else "User"

def encode_entities(entities):
    if not entities:
        return None
    return base64.b64encode(pickle.dumps(entities)).decode("ascii")

def decode_entities(encoded):
    if not encoded:
        return None
    return pickle.loads(base64.b64decode(encoded.encode("ascii")))

def fontify(text: str) -> str:
    saved = []
    def protect(value: str, kind: str) -> str:
        token = f"\x00{kind}{len(saved)}\x00"
        saved.append(value)
        return token

    protected = text.replace(DISPLAY_BRAND, protect(DISPLAY_BRAND, "BRAND"))
    protected = re.sub(r"\.[A-Za-z0-9_]+", lambda m: protect(m.group(0), "CMD"), protected)
    styled = protected.translate(CUSTOM_FONT)

    for i, value in enumerate(saved):
        styled = styled.replace(f"\x00ᴄᴍᴅ{i}\x00", value)
        styled = styled.replace(f"\x00CMD{i}\x00", value)
        styled = styled.replace(f"\x00ʙʀᴀɴᴅ{i}\x00", value)
        styled = styled.replace(f"\x00BRAND{i}\x00", value)
    return styled

def make_glitch_text(text: str) -> str:
    combining_marks = [chr(i) for i in range(0x0300, 0x036F)]
    res = []
    for char in text:
        res.append(char)
        if char.isalnum():
            marks = "".join(random.sample(combining_marks, k=random.randint(2, 4)))
            res.append(marks)
    return "".join(res)

def make_flipped_text(text: str) -> str:
    return "".join(FLIP_MAP.get(ch, ch) for ch in reversed(text))

def utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2

def quote_entity(text: str, collapsed: bool = True):
    return MessageEntityBlockquote(offset=0, length=utf16_len(text), collapsed=collapsed)

async def send_card(client_inst, chat_id, text: str, *, collapsed: bool = True, reply_to=None):
    text = fontify(text)
    return await client_inst.send_message(
        chat_id,
        text,
        reply_to=reply_to,
        parse_mode=None,
        formatting_entities=[quote_entity(text, collapsed=collapsed)],
        link_preview=False,
    )

async def reply_card(client_inst, event, text: str, *, collapsed: bool = True):
    reply = await event.get_reply_message()
    reply_target_id = reply.id if reply else None
    try:
        await event.delete()
    except Exception:
        pass
    return await send_card(client_inst, event.chat_id, text, collapsed=collapsed, reply_to=reply_target_id)

async def edit_card(message, text: str, *, collapsed: bool = False):
    text = fontify(text)
    await message.edit(
        text,
        parse_mode=None,
        formatting_entities=[quote_entity(text, collapsed=collapsed)],
        link_preview=False,
    )

async def safe_edit_card(event, text: str, buttons: list, collapsed: bool = False):
    styled = fontify(text)
    entity = MessageEntityBlockquote(offset=0, length=utf16_len(styled), collapsed=collapsed)
    try:
        await event.edit(styled, formatting_entities=[entity], buttons=buttons)
    except Exception:
        try:
            await event.edit(styled, buttons=buttons)
        except Exception:
            pass

async def send_fun_frame(uclient, chat_id, text: str, reply_to=None, cmd=None):
    """If cmd is provided, edits the command message in-place (NO delete)."""
    if cmd is not None:
        await edit_fun_frame(cmd, text)
        return cmd
    styled_text = fontify(text)
    entity = MessageEntityBlockquote(offset=0, length=utf16_len(styled_text), collapsed=False)
    return await uclient.send_message(
        chat_id,
        styled_text,
        reply_to=reply_to,
        parse_mode=None,
        formatting_entities=[entity],
        link_preview=False
    )

async def edit_fun_frame(msg, text: str):
    styled_text = fontify(text)
    entity = MessageEntityBlockquote(offset=0, length=utf16_len(styled_text), collapsed=False)
    await msg.edit(
        styled_text,
        parse_mode=None,
        formatting_entities=[entity],
        link_preview=False
    )

async def send_progressive_art(uclient, chat_id, lines, reply_to=None, delay: float = 0.35, cmd=None):
    """Builds an ASCII art line by line — edits cmd in-place when cmd is passed (NO delete)."""
    frames = ["\n".join(lines[:i]) for i in range(1, len(lines) + 1)]
    if cmd is not None:
        await cmd.edit(frames[0], link_preview=False)
        msg = cmd
    else:
        msg = await uclient.send_message(chat_id, frames[0], reply_to=reply_to, link_preview=False)
    for f in frames[1:]:
        await asyncio.sleep(delay)
        try:
            await msg.edit(f, link_preview=False)
        except Exception:
            pass
    return msg

async def get_target_name(event, reply, arg_text: str = None, default: str = "ᴛᴀʀɢᴇᴛ") -> str:
    """Name to show inside fun/animation cmds: explicit [name] arg wins,
    else replied user's first name, else default."""
    if arg_text and arg_text.strip():
        return arg_text.strip()
    if reply and reply.sender:
        return reply.sender.first_name or default
    return default

def uptime() -> str:
    total = int(time.monotonic() - START_TIME)
    d, rem = divmod(total, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    if d:
        return f"{d}d {h:02d}:{m:02d}:{s:02d}"
    return f"{h:02d}:{m:02d}:{s:02d}"

def header() -> str:
    return f"✨ {BRAND} ✨"

def footer() -> str:
    return f"╰─ {SIGNATURE} ─╯"

def parse_telegram_link(link: str):
    priv_match = re.search(r"t\.me\/c\/(\d+)\/(\d+)", link)
    if priv_match:
        return int("-100" + priv_match.group(1)), int(priv_match.group(2))

    pub_match = re.search(r"t\.me\/([a-zA-Z0-9_]+)\/(\d+)", link)
    if pub_match:
        return pub_match.group(1), int(pub_match.group(2))

    return None, None

async def is_beta_user(user_id: int) -> bool:
    try:
        if int(user_id) == int(OWNER_ID):
            return True
        u = await beta_users_col.find_one({"user_id": int(user_id)})
        return u is not None
    except Exception:
        return False

async def is_protected_user(user_id: int) -> bool:
    try:
        if int(user_id) == int(OWNER_ID):
            return True
        adm = await admins_col.find_one({"user_id": int(user_id)})
        return adm is not None
    except Exception:
        return False

def is_meaningful_message(msg) -> bool:
    if not msg or isinstance(msg, MessageEmpty):
        return False
    if msg.media and getattr(msg, 'sticker', None):
        return False
    
    txt = (msg.text or "").strip()
    if not txt or txt == ".":
        return False
    
    if not re.search(r"[a-zA-Z0-9\u0900-\u097F]", txt):
        return False
    return True

# ============================================================
#                   ANTILINK DETECTION
# ============================================================

LINK_REGEX = re.compile(
    r"(?:https?://|www\.|t\.me/|telegram\.me/|telegram\.dog/)\S+"
    r"|\b[a-zA-Z0-9][a-zA-Z0-9-]*\.(?:com|in|net|org|io|me|xyz|info|co|biz|gg|tv|app|link|click|cc|ru|top)\b",
    re.IGNORECASE
)

def message_has_link(msg, allowed_domains=None) -> bool:
    """Checks a message's text AND hidden/text-url entities for a link, skipping it if an
    explicitly allowed domain (via .allowlink) appears anywhere in the text."""
    text = (getattr(msg, "text", None) or getattr(msg, "message", None) or "")
    if allowed_domains:
        lowered = text.lower()
        for d in allowed_domains:
            if d and d in lowered:
                return False
    if LINK_REGEX.search(text):
        return True
    for ent in (getattr(msg, "entities", None) or []):
        if isinstance(ent, (MessageEntityUrl, MessageEntityTextUrl)):
            return True
    return False

# Instant O(1) memory lookup (eliminates 1-2s API delay during raids)
def get_instant_target_msg_id(chat_id: int, target_user_id: int, fallback_id: int) -> int:
    return latest_target_msgs.get((chat_id, target_user_id), fallback_id)

async def lock_onto_target(uclient, chat_id: int, target_id: int, fallback_id: int) -> int:
    """Called right when a raid command starts: fetches the target's TRUE latest message
    in this chat right now (not just the message that was replied to), and locks onto it
    so every raid reply in the loop tags their most recent message from the first hit."""
    try:
        async for msg in uclient.iter_messages(chat_id, from_user=target_id, limit=1):
            if msg and is_meaningful_message(msg):
                latest_target_msgs[(chat_id, target_id)] = msg.id
                return msg.id
    except Exception:
        pass
    return get_instant_target_msg_id(chat_id, target_id, fallback_id)

async def get_safe_target_reply_id(uclient, chat_id: int, target_id: int, fallback_id: int):
    """Returns a message id of the target that still exists right now, to reply_to.
    If the cached/fallback message was deleted, it re-locks onto the target's latest
    still-existing message. Returns None only if the target has NO message left at all
    in this chat — the caller must then SKIP sending rather than ever send untagged."""
    candidate = get_instant_target_msg_id(chat_id, target_id, fallback_id)
    if candidate:
        try:
            msgs = await uclient.get_messages(chat_id, ids=candidate)
            if msgs and not isinstance(msgs, MessageEmpty):
                return candidate
        except Exception:
            pass

    # Cached message is gone (deleted) — try to relock onto a message that still exists
    try:
        async for msg in uclient.iter_messages(chat_id, from_user=target_id, limit=1):
            if msg:
                latest_target_msgs[(chat_id, target_id)] = msg.id
                return msg.id
    except Exception:
        pass

    return None

# ============================================================
#             ERROR LOGGER SYSTEM & LOGOUT
# ============================================================

async def log_to_channel(text: str):
    if not LOGGER_ID:
        return
    try:
        try:
            peer = await bot.get_input_entity(LOGGER_ID)
        except Exception:
            peer = LOGGER_ID

        await bot.send_message(
            peer,
            text,
            formatting_entities=[quote_entity(text, collapsed=False)],
            link_preview=False
        )
    except Exception as e:
        print(f"[Logger Error Handled]: {e}")

# Expected / routine exceptions: real behaviour, not bugs -> never sent to logger channel.
NOISY_EXCEPTIONS = (
    FloodWaitError,
    AlreadyInConversationError,
    asyncio.TimeoutError,
    UserIsBlockedError,
    PhoneCodeInvalidError,
    PasswordHashInvalidError,
)

_error_log_throttle = {}  # (context, error_type) -> last-sent monotonic time

def _is_noisy(err: Exception) -> bool:
    return isinstance(err, NOISY_EXCEPTIONS)

async def send_error_log(err: Exception, context: str = "General", force: bool = False):
    if not force and _is_noisy(err):
        print(f"[Skipped noisy error] {context}: {type(err).__name__} - {err}")
        return

    # Same context + error type repeating -> throttle to 1 per 5 minutes so one
    # broken loop can't flood the logger channel with the same error.
    key = (context, type(err).__name__)
    now = time.monotonic()
    if not force and now - _error_log_throttle.get(key, 0) < 300:
        print(f"[Throttled repeat error] {context}: {type(err).__name__} - {err}")
        return
    _error_log_throttle[key] = now

    tb = "".join(traceback.format_exception(type(err), err, err.__traceback__))
    if len(tb) > 2500:
        tb = tb[-2500:]

    error_card = (
        "⚠️ ╭──「 𝐒ʏꜱᴛᴇᴍ 𝐄ʀʀᴏʀ 𝐃ᴇᴛᴇᴄᴛᴇᴅ 」──╮\n"
        "│\n"
        f"├── 📌 ⇒ 𝐂ᴏɴᴛᴇxᴛ: {context}\n"
        f"├── ⏱ ⇒ 𝐓ɪᴍᴇ: {datetime.now().strftime('%d-%m-%Y %H:%M:%S')}\n"
        f"├── ❌ ⇒ 𝐄ʀʀᴏʀ: {type(err).__name__} - {str(err)}\n"
        "│\n"
        "├── 📜 𝐓ʀᴀᴄᴇʙᴀᴄᴋ:\n"
        f"`{tb}`\n"
        "│\n"
        "╰────────────────────────────────────╯"
    )
    await log_to_channel(error_card)

def global_exception_handler(loop, context):
    exception = context.get("exception")
    message = context.get("message", "Unhandled Async Loop Error")
    if exception:
        asyncio.create_task(send_error_log(exception, context=message))
    else:
        log_text = f"⚠️ **[ASYNC EVENT ERROR]**\n`{message}`"
        asyncio.create_task(log_to_channel(log_text))

async def perform_logout(user_id: int):
    row = await sessions_col.find_one({"user_id": user_id}) or {}
    u_name = row.get("name", "Unknown")
    u_handle = f"@{row['username']}" if row.get("username") else "None"

    client_inst = active_clients.pop(user_id, None)
    if client_inst:
        try:
            if client_inst.is_connected():
                await client_inst.disconnect()
        except Exception:
            pass
    await sessions_col.delete_one({"user_id": user_id})

    task = user_timebio_tasks.pop(user_id, None)
    if task:
        task.cancel()

    active_raids.pop(user_id, None)
    active_reply_raids.pop(user_id, None)
    active_special_raids.pop(user_id, None)
    active_special_reply_raids.pop(user_id, None)
    user_special_speeds.pop(user_id, None)
    auto_user_states.pop(user_id, None)
    auto_raid_active.pop(user_id, None)
    u_chup_targets.pop(user_id, None)
    u_chup_all.pop(user_id, None)
    u_cleaning_chats.pop(user_id, None)

    log_msg = (
        "🚪 ╭──「 𝐔ꜱᴇʀʙᴏᴛ 𝐋ᴏɢᴏᴜᴛ 」──╮\n"
        "│\n"
        f"├── 👤 ⇒ 𝐍ᴀᴍᴇ: {u_name}\n"
        f"├── 🏷 ⇒ 𝐔ꜱᴇʀɴᴀᴍᴇ: {u_handle}\n"
        f"├── 🆔 ⇒ 𝐔ꜱᴇʀ ɪ𝐃: `{user_id}`\n"
        "├── 📋 ⇒ 𝐑ᴇᴀꜱᴏɴ: 𝐋ᴏɢɢᴇᴅ ᴏᴜᴛ ᴠɪᴀ /logout ᴄᴏᴍᴍᴀɴᴅ\n"
        f"├── ⏱ ⇒ 𝐓ɪᴍᴇ: {datetime.now().strftime('%d-%m-%Y %H:%M:%S')}\n"
        "│\n"
        "╰────────────────────────────╯"
    )
    asyncio.create_task(log_to_channel(log_msg))

# ============================================================
#       RAW BOT API — RICH MESSAGE (Bot API 10.3: sendRichMessage)
# ============================================================
# Telethon doesn't support rich messages, so these call the raw HTTP Bot API
# directly (same bot token -> button presses still arrive as normal
# Telethon CallbackQuery events).

async def _bot_api(method: str, payload: dict) -> dict:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                return await resp.json()
    except Exception as e:
        return {"ok": False, "description": str(e)}

async def bapi(method: str, **payload):
    res = await _bot_api(method, payload)
    if not res.get("ok"):
        raise RuntimeError(res.get("description", "Bot API error"))
    return res["result"]

def resc(x) -> str:
    """Rich HTML text escape (only & < >)."""
    return str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def rattr(x) -> str:
    return resc(x).replace('"', "&quot;")

def rbtn(text: str, data: str, style: str = None) -> str:
    """Button embedded INSIDE the message (callback)."""
    st = f' style="{style}"' if style else ""
    return f'<tg-button type="callback_data"{st} data="{rattr(data)}">{resc(text)}</tg-button>'

def rubtn(text: str, url: str, style: str = None) -> str:
    """Button embedded INSIDE the message (url)."""
    st = f' style="{style}"' if style else ""
    return f'<tg-button type="url"{st} url="{rattr(url)}">{resc(text)}</tg-button>'

def rrow(*btns: str) -> str:
    return "<tg-button-row>" + "".join(btns) + "</tg-button-row>"

def ik_btn(text: str, data: str, style: str = None) -> dict:
    """External inline keyboard button (reply_markup) below the message bubble."""
    btn = {"text": text, "callback_data": data}
    if style:
        btn["style"] = style
    return btn

def strip_ik_styles(reply_markup: dict) -> dict:
    """Returns a copy of reply_markup without 'style' keys (safe fallback)."""
    return {
        "inline_keyboard": [
            [{k: v for k, v in b.items() if k != "style"} for b in row]
            for row in reply_markup.get("inline_keyboard", [])
        ]
    }

async def send_rich(chat_id: int, html: str, reply_markup: dict = None):
    rm = {"html": html, "skip_entity_detection": True}
    payload = {"chat_id": chat_id, "rich_message": rm}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return await bapi("sendRichMessage", **payload)

def _format_cell_html(val: str) -> str:
    """Formats table cell content; renders multi-line ASCII/text animation previews
    in monospace <code> with <br> line breaks."""
    if "\n" in val:
        return "<code>" + resc(val).replace("\n", "<br>") + "</code>"
    return resc(val)

def rdetails_table(title: str, rows: list, open_by_default: bool = False) -> str:
    """Collapsible arrow section (<details><summary>) with a 2-column <table>
    showing Usage on the left and Use / Text Animation preview on the right."""
    open_attr = " open" if open_by_default else ""
    tr_html = "".join(
        f"<tr><td><b>{resc(left)}</b></td><td>{_format_cell_html(right)}</td></tr>"
        for left, right in rows
    )
    return (
        f"<details{open_attr}>"
        f"<summary>{resc(title)}</summary>"
        f"<table>{tr_html}</table>"
        f"</details>"
    )

def build_rich_cmd_page_html(header_title: str, sections: list, subtitle: str = None, open_first: bool = False) -> str:
    """Builds a full Telegram Bot API 10.3 Rich UI command page with collapsible arrow
    tables (like TypeTube plans UI). Buttons are attached externally via reply_markup."""
    parts = [f"<p><b>{resc(header_title)}</b></p>"]
    if subtitle:
        parts.append(f"<blockquote>{resc_multiline(subtitle)}</blockquote>")
    detail_blocks = [
        rdetails_table(title, rows, open_by_default=(open_first and idx == 0))
        for idx, (title, rows) in enumerate(sections)
    ]
    parts.append("<hr>".join(detail_blocks))
    return "".join(parts)

def build_plain_cmd_page_text(header_title: str, sections: list, subtitle: str = None) -> str:
    """Plain-text fallback generated automatically from the same (title, rows) data."""
    lines = [header_title]
    if subtitle:
        lines.append(f"\n{subtitle}")
    for title, rows in sections:
        lines.append(f"\n▸ {title}")
        for left, right in rows:
            lines.append(f"  • {left} — {right}")
    return "\n".join(lines)

# ============================================================
#                      UI BUTTONS & TEXTS
# ============================================================

def safe_button(btn_type, text, target, style=None):
    if style:
        try:
            if btn_type == "inline":
                return Button.inline(text, target, style=style)
            elif btn_type == "url":
                return Button.url(text, target, style=style)
        except TypeError:
            pass
    if btn_type == "inline":
        return Button.inline(text, target)
    return Button.url(text, target)

async def get_how_to_use_link():
    try:
        doc = await settings_col.find_one({"key": "how_to_use_link"})
        if doc and doc.get("link"):
            return doc["link"]
    except Exception:
        pass
    return None

async def start_buttons():
    how_to_use_link = await get_how_to_use_link()
    if how_to_use_link:
        how_to_use_btn = safe_button("url", "˹ ʜσᴡ ᴛσ υsє ˼", how_to_use_link, style="primary")
    else:
        how_to_use_btn = safe_button("inline", "˹ ʜσᴡ ᴛσ υsє ˼", b"how_to_use_soon")

    spacer = [Button.inline("⠀", b"noop")]
    return [
        [safe_button("inline", "˹ ʜєʟᴘ ᴧηᴅ ᴄσϻϻᴧηᴅs ˼", b"menu_help_cats", style="primary")],
        spacer,
        [
            how_to_use_btn,
            safe_button("url", "˹ sυᴘᴘσʀᴛ ˼", SUPPORT_URL, style="primary")
        ],
        spacer,
        [
            safe_button("inline", "˹ ʜєʟᴘ ˼", b"open_help_guide"),
            safe_button("url", "˹ ϻʏ ʜσϻє ˼", MY_HOME_URL)
        ],
        spacer,
        [safe_button("inline", "˹ ʟσɢɪη υsєʀʙσᴛ ˼", b"start_login")],
        spacer,
        [safe_button("url", "˹ ϻʏ ϻᴧsᴛєʀ ˼", f"https://t.me/{OWNER_USERNAME}", style="danger")]
    ]

def force_join_buttons():
    return [
        [Button.url("˹ ᴊσɪη ᴄʜᴧηηєʟ ˼", f"https://t.me/{FORCE_CHANNEL}")],
        [Button.inline("˹ ᴄʜєᴄᴋ ᴊσɪηєᴅ ˼", b"check_joined")],
    ]

# ---- NEW: Welcome panel static texts ----
WELCOME_TITLE = "❖ 𝗪𝗘𝗟𝗖𝗢𝗠𝗘 𝗧𝗢 𝗔𝗦𝗛𝗜𝗦𝗛 𝗛𝗢𝗦𝗧𝗘𝗥"
FROM_TAG = "𝐀ꜱʜɪꜱʜ"
ENJOY_LINE = "◈ ᴇɴᴊᴏʏ ᴀ sᴍᴏᴏᴛʜ ᴀɴᴅ ᴘᴏᴡᴇʀғᴜʟ ᴛᴇʟᴇɢʀᴀᴍ ᴇxᴘᴇʀɪᴇɴᴄᴇ ᴡɪᴛʜ ᴀsʜɪsʜ x ʜᴏsᴛᴇʀ ᴜsᴇʀʙᴏᴛ ✦"
POWERED_BRAND = "𓍼 ໋݊♩ 𝛢 𝐒 𝐇 𝐈 𝐒 𝐇‌ ᯤ‌™"
BRAND_CORE = "𝛢 𝐒 𝐇 𝐈 𝐒 𝐇‌"

HELP_GUIDE_TEXT = (
    "❖ ʜᴇʏ ᴅᴇᴀʀ, ᴛʜɪꜱ ɪꜱ ᴀ ǫᴜɪᴄᴋ ᴀɴᴅ sɪᴍᴘʟᴇ ɢᴜɪᴅᴇ ᴛᴏ ʜᴏsᴛɪɴɢ ᴜsᴇʀʙᴏᴛ\n\n"
    "1) Sᴇɴᴅ /add ᴄᴏᴍᴍᴀɴᴅ ᴛᴏ ᴛʜᴇ ʙᴏᴛ \n"
    "2) Sᴇɴᴅ ʏᴏᴜʀ ᴘʜᴏɴᴇ ɴᴜᴍʙᴇʀ ɪɴ ɪɴᴛᴇʀɴᴀᴛɪᴏɴᴀʟ ғᴏʀᴍᴀᴛ (ᴇ.ɢ. +917800000000)  \n"
    "3) ᴄʜᴇᴄᴋ ʏᴏᴜʀ ɪᴅ ᴘᴇʀsᴏɴᴀʟ ᴍᴀssᴀɢᴇ ғᴏʀᴍ ᴛᴇʟᴇɢʀᴀᴍ, ᴀɴᴅ ᴄᴏᴘʏ ᴏʀ ʀᴇᴍɪɴᴅ ᴏᴛᴘ ᴀɴᴅ sᴇɴᴅ ᴛʜɪs ʙᴏᴛ sᴘᴀᴄᴇ ʙʏ sᴘᴀᴄᴇ ʟɪᴋᴇ :- 1 2 3 4 5\n\n"
    "➤ ɪғ ʏᴏᴜ sᴇᴛ ᴛᴡᴏ sᴛᴇᴘ ᴠᴇʀɪғɪᴄᴀᴛɪᴏɴ ᴄᴏᴅᴇ ᴏɴ ʏᴏᴜʀ ɪᴅ , ᴛʜᴇɴ sᴇɴᴅ ᴛʜᴀᴛ ᴄᴏᴅᴇ.\n"
    "➤ ʏᴏᴜʀ ʙᴏᴛ ᴡɪʟʟ ʙᴇ ʜᴏsᴛᴇᴅ sᴜᴄᴄᴇssғᴜʟ.\n\n"
    "ɪғ ʏᴏᴜ sᴛɪʟʟ ғᴀᴄᴇ ᴀɴʏ ɪssᴜᴇs, ғᴇᴇʟ ғʀᴇᴇ ᴛᴏ ʀᴇᴀᴄʜ ᴏᴜᴛ ғᴏʀ sᴜᴘᴘᴏʀᴛ."
)

CMD_CENTER_TEXT = fontify(
    "❖ 𝐀𝐒𝐇𝐈𝐒𝐇 𝐔𝐒𝐄𝐑𝐁𝐎𝐓 • 𝐂𝐎𝐌𝐌𝐀𝐍𝐃 𝐂𝐄𝐍𝐓𝐑𝐄\n"
    "━━━━━━━━━━━━━━━━━━━━━━\n"
    "▸ 𝟷ꜱᴛ » ɢʀᴏᴜᴩ ᴍᴀɴᴀɢᴇᴍᴇɴᴛ ᴄᴍᴅꜱ\n"
    "▸ 𝟸ɴᴅ » ᴩʀᴏ ᴄᴍᴅꜱ\n"
    "▸ 𝟹ʀᴅ » ꜰᴜɴ ᴄᴍᴅꜱ\n"
    "▸ 𝟺ᴛʜ » ᴀᴅᴠᴀɴᴄᴇ ᴄᴍᴅ\n"
    "▸ 𝟻ᴛʜ » ꜰɪɢʜᴛɪɴɢ ᴄᴍᴅ (ᴩᴜʙʟɪᴄ)\n"
    "▸ 𝟼ᴛʜ » ᴀɴɪᴍᴀᴛɪᴏɴ ᴄᴍᴅꜱ\n"
    "━━━━━━━━━━━━━━━━━━━━━━\n"
    "◈ ᴋᴜᴄʜ ꜱᴀᴍᴀᴊʜ ɴᴀʜɪ ᴀᴀʏᴇ ᴛᴏ ꜱᴜᴩᴩᴏʀᴛ ɢᴄ ᴍᴇ ʙᴀᴛᴀ ᴅᴇɴᴀ ✦"
)

FUN_CMD_TEXT = fontify(
    "❖ ꜰᴜɴ ᴄᴏᴍᴍᴀɴᴅꜱ\n\n"
    "▸ .rocket / .launch [name] - ꜱᴩᴀᴄᴇ ʀᴏᴄᴋᴇᴛ ʙʟᴀꜱᴛ-ᴏꜰꜰ\n"
    "▸ .scan / .hack [name] - ᴄʏʙᴇʀ ᴛᴇʀᴍɪɴᴀʟ ʜᴀᴄᴋ ᴇꜰꜰᴇᴄᴛ\n"
    "▸ .matrix [name] - ᴅɪɢɪᴛᴀʟ ʙɪɴᴀʀʏ ᴄᴏᴅᴇ ꜱᴛʀᴇᴀᴍ\n"
    "▸ .bomb [name] - ᴄᴏᴜɴᴛᴅᴏᴡɴ ᴛɪᴍᴇ-ʙᴏᴍʙ ᴇꜰꜰᴇᴄᴛ\n"
    "▸ .loading [text] - ᴩʀᴏɢʀᴇꜱꜱ ʙᴀʀ ᴇꜰꜰᴇᴄᴛ\n"
    "▸ .heart [name] - ɴᴇᴏɴ ʀᴀɪɴʙᴏᴡ ʜᴇᴀʀᴛ ᴇꜰꜰᴇᴄᴛ\n"
    "▸ .love [name] - ʀᴀɪɴʙᴏᴡ ʜᴇᴀʀᴛ ɢʀɪᴅ + ɪ ʟᴏᴠᴇ ʏᴏᴜ\n"
    "▸ .glitch [text] - ᴢᴀʟɢᴏ / ᴄᴜʀꜱᴇᴅ ᴛᴇxᴛ\n"
    "▸ .flip [text] - ᴜᴩꜱɪᴅᴇ-ᴅᴏᴡɴ ᴛᴇxᴛ\n"
    "▸ .tts [text] - ʜɪɴᴅɪ ᴠᴏɪᴄᴇ ɴᴏᴛᴇ\n"
    "▸ .drama - ᴡᴏʀᴅ ʙʏ ᴡᴏʀᴅ ꜱᴄʀɪᴩᴛ ᴩʟᴀʏᴇʀ\n"
    "▸ .type [text] - ʟɪᴠᴇ ᴛʏᴩɪɴɢ ᴇꜰꜰᴇᴄᴛ\n"
    "▸ .react [emoji/off] - ᴛᴀɢ & ʀᴇᴩʟʏ ᴩᴇ ᴀᴜᴛᴏ ʀᴇᴀᴄᴛ"
)

FIGHTING_CMD_HEADER_TEXT = fontify(
    "❖ ꜰɪɢʜᴛɪɴɢ ᴄᴏᴍᴍᴀɴᴅꜱ (ᴩᴜʙʟɪᴄ)\n"
    "━━━━━━━━━━━━━━━━━━━━━━\n"
    "ꜱᴜɴ ʟᴀᴡᴅᴇ ᴀᴄʜᴇ ꜱᴇ ᴩᴀᴅ ʟɪʏᴏ ʏᴇ ʜᴇʟᴩ ᴍᴇꜱɢ ᴏʀ ᴋᴀɪ ᴇxᴩᴏꜱᴇ ʜᴏ ᴋᴇ ᴀᴀʏᴀ ᴛᴏʜ ᴛᴇʀɪ ɢᴀɴᴅ ᴍᴀʀ ʟᴜɴɢᴀ\n\n"
    "◈ ɴᴏᴛᴇ: ꜰɪɢʜᴛɪɴɢ ᴄᴍᴅ ᴜꜱᴇ ᴋᴀʀᴛᴇ ꜱᴀᴍᴀʏ ᴄᴍᴅ ᴅᴇʟᴇᴛᴇ ɴᴀʜɪ ʜᴏɢɪ\n"
    "◈ ᴋᴏɪ ᴄᴍᴅ ꜱᴀᴍᴊ ɴᴀʜɪ ᴀᴀʏᴇ ᴛᴏʜ ᴅᴍ ᴍᴇ ᴩᴜᴄʜ ʟɪʏᴏ"
)
SPECIAL_CMD_HEADER_TEXT = FIGHTING_CMD_HEADER_TEXT

FIGHTING_RAID_INFO = fontify(
    "▸ ʀᴀɪᴅ - ᴋɪꜱɪ ʙʜɪ ᴛᴀʀɢᴇᴛ ᴋᴇ ᴍᴇꜱɢ ᴩᴇ ᴛᴀɢ ᴋᴀʀᴋᴇ ʙᴏʟ: teri maa ki chut\n"
    "  ꜰɪʀ ʀᴀɪᴅ ꜱᴛᴀʀᴛ ʜᴏ ᴊᴀʏᴇɢɪ (ᴄᴍᴅ ᴅᴇʟᴇᴛᴇ ɴᴀʜɪ ʜᴏɢɪ)\n\n"
    "▸ 2ɴᴅ ꜰᴇᴀᴛᴜʀᴇ - ᴛᴀʀɢᴇᴛ ᴋᴀ ɴᴀᴀᴍ ʟᴇᴋᴇ ᴄᴍᴅ ᴅᴏ: raushan teri maa ki chut\n\n"
    "◈ ꜱᴩᴇᴇᴅ: .speed 0.5 ʏᴀ .speed 1\n"
    "◈ ꜱᴛᴏᴩ: .reboot ʏᴀ .stop"
)
SPECIAL_RAID_INFO = FIGHTING_RAID_INFO

FIGHTING_RRAID_INFO = fontify(
    "▸ ʀᴇᴩʟʏ ʀᴀɪᴅ - ᴋɪꜱɪ ʙʜɪ ᴛᴀʀɢᴇᴛ ᴋᴇ ᴍᴇꜱɢ ᴩᴇ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ ʟɪᴋʜᴏ: oye chamar uth\n\n"
    "▸ ᴇx - raushan chamar uth (ᴄᴍᴅ ᴅᴇʟᴇᴛᴇ ɴᴀʜɪ ʜᴏɢɪ)\n\n"
    "◈ ꜱᴛᴏᴩ: .reboot ʏᴀ .stop"
)
SPECIAL_RRAID_INFO = FIGHTING_RRAID_INFO

FIGHTING_REBOOT_INFO = fontify(
    "▸ ᴀʟʟ ᴀᴄᴛɪᴠᴇ ʀᴀɪᴅ ꜱᴛᴏᴩ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ ꜱᴀᴠᴇ ᴍᴇꜱɢ ᴍᴇ ᴛʏᴩ ᴋᴀʀᴇ: .reboot ʏᴀ .stop"
)
SPECIAL_REBOOT_INFO = FIGHTING_REBOOT_INFO

FIGHTING_ONEWORD_INFO = fontify(
    "▸ ꜱᴀᴠᴇ ᴍᴇꜱɢ ᴍᴇ .auto ʟɪᴋʜ ᴋᴇ ᴛᴀʀɢᴇᴛ ᴍᴇꜱɢ ʟɪɴᴋ ᴅᴀʟᴏ, ᴛʜᴇɴ ᴜʀ ʀᴀɪᴅ ᴍᴇꜱɢ\n\n"
    "◈ ᴛʜᴇɴ ʀᴀɪᴅ ꜱᴛᴀʀᴛ"
)
SPECIAL_ONEWORD_INFO = FIGHTING_ONEWORD_INFO

FIGHTING_SPAM_INFO = fontify(
    "❖ ꜰɪɢʜᴛɪɴɢ ᴜʟᴛʀᴀ ꜱᴩᴀᴍ\n\n"
    "▸ .sspam [count] [text] - ᴄᴜꜱᴛᴏᴍ .speed ꜱᴇ ᴄʜᴀʟᴇɢᴀ (ᴄᴍᴅ ᴅᴇʟᴇᴛᴇ ɴᴀʜɪ ʜᴏɢɪ)\n\n"
    "◈ ꜱᴛᴏᴩ: .reboot"
)
SPECIAL_SPAM_INFO = FIGHTING_SPAM_INFO

ADVANCE_CMD_TEXT = fontify(
    "❖ ᴀᴅᴠᴀɴᴄᴇ ᴄᴏᴍᴍᴀɴᴅꜱ\n\n"
    "▸ .ping - ᴀɴɪᴍᴀᴛᴇᴅ ᴩɪɴɢ ꜱᴩᴇᴇᴅᴏᴍᴇᴛᴇʀ & ᴜᴩᴛɪᴍᴇ\n"
    "▸ .speed [sec] - ʀᴀɪᴅ, ᴏɴᴇᴡᴏʀᴅ, ꜱᴩᴀᴍ, ꜰɪɢʜᴛɪɴɢ & ᴛᴀɢ ꜱᴩᴇᴇᴅ\n"
    "▸ .chup / .bol - ꜱɪʟᴇɴᴛ ᴍᴜᴛᴇ & ᴜɴᴍᴜᴛᴇ (ᴜꜱᴇʀ / ᴀʟʟ)\n"
    "▸ .afk [reason] - ꜱᴍᴀʀᴛ ᴏꜰꜰʟɪɴᴇ ᴍᴏᴅᴇ\n"
    "▸ .timebio on/off - ʟɪᴠᴇ ɪꜱᴛ ᴄʟᴏᴄᴋ ʙɪᴏ\n"
    "▸ .clone / .back - ᴛᴀʀɢᴇᴛ ᴩʀᴏꜰɪʟᴇ ᴄʟᴏɴᴇ & ʀᴇꜱᴛᴏʀᴇ\n"
    "▸ .react [emoji/off] - ᴛᴀɢ/ʀᴇᴩʟʏ ᴩᴇ ᴀᴜᴛᴏ ʀᴇᴀᴄᴛ\n"
    "▸ .addcmd [name] - (ᴏᴡɴᴇʀ ᴏɴʟʏ) ᴄᴜꜱᴛᴏᴍ ᴄᴍᴅ ꜱᴀᴠᴇ ᴋᴀʀᴏ\n"
    "▸ .delcmd [name] - ᴄᴜꜱᴛᴏᴍ ᴄᴍᴅ ᴅᴇʟᴇᴛᴇ ᴋᴀʀᴏ\n"
    "▸ .listcmd - ꜱᴀᴠᴇᴅ ᴄᴜꜱᴛᴏᴍ ᴄᴍᴅꜱ ʟɪꜱᴛ\n"
    "▸ .reboot / .stop - ꜱᴀᴀʀɪ ʀᴀɪᴅꜱ, ꜱᴩᴀᴍ & ᴛᴀɢ ꜱᴛᴏᴩ\n"
    "▸ .help / .logout - ʜᴇʟᴩ ᴍᴇɴᴜ & ᴜꜱᴇʀʙᴏᴛ ʟᴏɢᴏᴜᴛ"
)

PRO_CMD_WELCOME = fontify(
    "❖ ᴩʀᴏ ᴄᴏᴍᴍᴀɴᴅꜱ ꜱᴇᴄᴛɪᴏɴ\n"
    "━━━━━━━━━━━━━━━━━━━━━━\n"
    "◈ ᴊɪꜱ ᴄᴏᴍᴍᴀɴᴅ ᴋᴀ ᴜꜱᴇ ᴅᴇᴋʜɴᴀ ʜᴀɪ ᴜꜱ ʙᴜᴛᴛᴏɴ ᴩᴇ ᴄʟɪᴄᴋ ᴋᴀʀᴏ ✦"
)

RAID_CMD_TEXT = fontify(
    "❖ ʀᴀɪᴅ ᴄᴏᴍᴍᴀɴᴅꜱ\n\n"
    "▸ .raid - ᴛᴀʀɢᴇᴛ ᴋᴇ ᴍᴇꜱɢ ᴩᴇ ʀᴇᴩʟʏ ᴅᴇ ᴋᴇ ʟɪᴋʜᴇ .raid 10\n"
    "▸ .mraid - ᴛᴀʀɢᴇᴛ ᴋᴇ ᴍᴇꜱɢ ᴩᴇ ᴍᴇɴᴛɪᴏɴ + ʀᴇᴩʟʏ ʀᴀɪᴅ\n"
    "▸ .sraid - ᴜʟᴛʀᴀ ꜰᴀꜱᴛ 50x ʀᴀɪᴅ\n"
    "▸ .speed 0.3 - ʀᴀɪᴅ ꜱᴩᴇᴇᴅ ꜱᴇᴛ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ\n\n"
    "◈ ꜱᴛᴏᴩ ᴄᴍᴅ - .reboot"
)

REPLY_RAID_CMD_TEXT = fontify(
    "❖ ʀᴇᴩʟʏ ʀᴀɪᴅ ᴄᴏᴍᴍᴀɴᴅꜱ\n\n"
    "▸ .rraid - ᴛᴀʀɢᴇᴛ ᴋᴇ ᴍᴇꜱɢ ᴩᴇ ʀᴇᴩʟʏ ᴅᴇ ᴋᴇ ʟɪᴋʜᴇ .rraid\n"
    "▸ .drraid - ʀᴇᴩʟʏ ʀᴀɪᴅ ꜱᴛᴏᴩ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ\n\n"
    "◈ ꜱᴛᴏᴩ ᴄᴍᴅ - .reboot"
)

SPAM_CMD_TEXT = fontify(
    "❖ ꜱᴩᴀᴍ ᴄᴏᴍᴍᴀɴᴅꜱ\n\n"
    "▸ .spam 10 text - ᴊᴏ ᴍᴇꜱꜱᴀɢᴇ ꜱᴩᴀᴍ ᴋᴀʀɴᴀ ʜ\n"
    "▸ .speed 0.2 - ꜱᴩᴀᴍ ꜱᴩᴇᴇᴅ ʙᴀᴅᴀʟɴᴇ ᴋᴇ ʟɪʏᴇ\n\n"
    "◈ ꜱᴛᴏᴩ ᴄᴍᴅ - .reboot"
)

ONE_WORD_CMD_TEXT = fontify(
    "❖ ᴏɴᴇ ᴡᴏʀᴅ 1.0\n"
    "▸ .oneraid 10 - ᴏɴᴇ ᴡᴏʀᴅ ʀᴀɪᴅ (ᴄᴜꜱᴛᴏᴍ .speed)\n"
    "▸ .oneraid text - ᴍᴇꜱꜱᴀɢᴇ ᴏɴᴇ ᴡᴏʀᴅ ᴍᴇ ᴊᴀʏᴇɢᴀ\n\n"
    "━━━━━━━━━━━━━━━━━━━━━━\n"
    "❖ ᴏɴᴇ ᴡᴏʀᴅ 2.0 (ꜱᴍᴀʀᴛ ᴛᴀʀɢᴇᴛ)\n"
    "▸ ꜱᴀᴠᴇ ᴍᴇꜱɢ ᴍᴇ ʟɪᴋʜᴏ .auto\n"
    "▸ ᴛᴀʀɢᴇᴛ ᴋɪ ᴍᴇꜱɢ ʟɪɴᴋ ᴅᴏ, ꜰɪʀ ᴀᴩɴᴀ ᴏɴᴇ ᴡᴏʀᴅ ᴍᴇꜱɢ ʟɪᴋʜᴏ\n\n"
    "◈ ꜱᴛᴏᴩ ᴄᴍᴅ - .stop / .reboot"
)

# ============================================================
#     RICH UI COLLAPSIBLE ARROW + TABLE DATA
#     Summary title = WITHOUT "." dot | Expanded table = WITH "." dot
# ============================================================

GROUP_MGMT_SECTIONS = [
    ("▸ ᴄʜᴜᴩ / ʙᴏʟ", [
        (".chup (ʀᴇᴩʟʏ)", fontify("ʀᴇᴩʟɪᴇᴅ ᴜꜱᴇʀ ᴋᴏ ꜱɪʟᴇɴᴛʟʏ ᴍᴜᴛᴇ ᴋᴀʀᴇ (ᴍꜱɢ ᴀᴜᴛᴏ-ᴅᴇʟᴇᴛᴇ)")),
        (".bol (ʀᴇᴩʟʏ)", fontify("ʀᴇᴩʟɪᴇᴅ ᴜꜱᴇʀ ᴋᴏ ᴜɴᴍᴜᴛᴇ ᴋᴀʀᴇ (ʙɪɴᴀ ʀᴇᴩʟʏ ᴄʜᴀᴛ ᴄʟᴇᴀʀ)")),
    ]),
    ("▸ ᴄʜᴜᴩ ᴀʟʟ / ʙᴏʟ ᴀʟʟ", [
        (".chup all", fontify("ᴩᴏᴏʀᴇ ɢʀᴏᴜᴩ ᴋᴏ ꜱɪʟᴇɴᴛʟʏ ᴍᴜᴛᴇ ᴋᴀʀᴇ")),
        (".bol all", fontify("ᴩᴏᴏʀᴇ ɢʀᴏᴜᴩ ᴋᴏ ᴜɴᴍᴜᴛᴇ ᴋᴀʀᴇ")),
    ]),
    ("▸ ᴄʟᴇᴀɴɪɴɢ", [
        (".cleaning on", fontify("ɢᴄ ᴋᴇ ꜱᴀʙʜɪ ᴍᴇꜱꜱᴀɢᴇꜱ ꜱɪʟᴇɴᴛʟʏ ᴡɪᴩᴇ ꜱᴛᴀʀᴛ ᴋᴀʀᴇ")),
        (".cleaning off", fontify("ɢᴄ ᴄʟᴇᴀɴɪɴɢ ᴛᴜʀᴀɴᴛ ꜱᴛᴏᴩ ᴋᴀʀᴇ")),
    ]),
    ("▸ ᴩᴜʀɢᴇ", [
        (".purge (ʀᴇᴩʟʏ)", fontify("ʀᴇᴩʟɪᴇᴅ ᴍꜱɢ ꜱᴇ ɴɪᴄʜᴇ ᴛᴀᴋ ꜱᴀᴀʀᴇ ᴍꜱɢ ᴅᴇʟᴇᴛᴇ ᴋᴀʀᴇ")),
        (".purge 50", fontify("ʟᴀᴛᴇꜱᴛ ᴜᴛɴᴇ ᴍᴇꜱꜱᴀɢᴇꜱ ʙᴜʟᴋ ᴍᴇ ᴅᴇʟᴇᴛᴇ ᴋᴀʀᴇ")),
    ]),
    ("▸ ᴀɴᴛɪʟɪɴᴋ", [
        (".antilink on / off", fontify("ɢᴄ ᴍᴇ ʟɪɴᴋ ɢᴜᴀʀᴅ ᴏɴ ʏᴀ ᴏꜰꜰ ᴋᴀʀᴇ")),
        (".antilink status", fontify("ᴄᴜʀʀᴇɴᴛ ᴀɴᴛɪʟɪɴᴋ ꜱᴛᴀᴛᴜꜱ & ᴀʟʟᴏᴡᴇᴅ ᴅᴏᴍᴀɪɴꜱ ᴅᴇᴋʜᴇ")),
        (".antilink warn", fontify("3x ʟɪɴᴋ ʙʜᴇᴊɴᴇ ᴩᴀʀ ᴀᴜᴛᴏ-ᴍᴜᴛᴇ ᴛᴏɢɢʟᴇ ᴋᴀʀᴇ")),
        (".allowlink [domain]", fontify("ꜱᴩᴇᴄɪꜰɪᴄ ꜱɪᴛᴇ ᴀʟʟᴏᴡ ᴋᴀʀᴇ (ᴇ.ɢ. youtube.com)")),
        (".approve / .unapprove", fontify("ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ ᴛʀᴜꜱᴛᴇᴅ ᴜꜱᴇʀ ᴇxᴇᴍᴩᴛ ᴋᴀʀᴇ / ʜᴀᴛᴀʏᴇ")),
    ]),
    ("▸ ɢᴍᴛᴀɢ / ɢɴᴛᴀɢ", [
        (".gmtag", fontify("ɢᴄ ᴋᴇ ʜᴀʀ ᴍᴇᴍʙᴇʀ ᴋᴏ ɢᴏᴏᴅ ᴍᴏʀɴɪɴɢ ᴛᴀɢ ᴋᴀʀᴇ")),
        (".gntag", fontify("ɢᴄ ᴋᴇ ʜᴀʀ ᴍᴇᴍʙᴇʀ ᴋᴏ ɢᴏᴏᴅ ɴɪɢʜᴛ ᴛᴀɢ ᴋᴀʀᴇ")),
        (".speed [sec]", fontify("ʜᴀʀ ᴍᴇᴍʙᴇʀ ᴛᴀɢ ᴋᴇ ʙᴇᴇᴄʜ ᴋᴀ ɢᴀᴩ ꜱᴇᴛ ᴋᴀʀᴇ")),
        (".gmstop / .gnstop", fontify("ᴄʜᴀʟᴛᴇ ʜᴜᴇ ɢᴍ / ɢɴ ᴛᴀɢ ᴋᴏ ꜱᴛᴏᴩ ᴋᴀʀᴇ")),
    ]),
]

FUN_CMD_SECTIONS = [
    ("▸ ʀᴏᴄᴋᴇᴛ / ʟᴀᴜɴᴄʜ", [
        (".rocket [name]", fontify("ꜱᴩᴀᴄᴇ ʀᴏᴄᴋᴇᴛ ʙʟᴀꜱᴛ-ᴏꜰꜰ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ, ʀᴇᴩʟʏ & ɴᴀᴍᴇ ꜱᴜᴩᴩᴏʀᴛ)")),
        (".launch [name]", fontify("ʀᴏᴄᴋᴇᴛ ᴀʟɪᴀꜱ ᴄᴍᴅ")),
    ]),
    ("▸ ꜱᴄᴀɴ / ʜᴀᴄᴋ", [
        (".scan [name]", fontify("ᴄʏʙᴇʀ ᴛᴇʀᴍɪɴᴀʟ ʜᴀᴄᴋ ᴇꜰꜰᴇᴄᴛ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
        (".hack [name]", fontify("ꜱᴄᴀɴ ᴀʟɪᴀꜱ ᴄᴍᴅ")),
    ]),
    ("▸ ᴍᴀᴛʀɪx", [
        (".matrix [name]", fontify("ᴅɪɢɪᴛᴀʟ ʙɪɴᴀʀʏ ᴄᴏᴅᴇ ꜱᴛʀᴇᴀᴍ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
    ]),
    ("▸ ʙᴏᴍʙ", [
        (".bomb [name]", fontify("ᴛɪᴄᴋɪɴɢ ᴄᴏᴜɴᴛᴅᴏᴡɴ ᴛɪᴍᴇ-ʙᴏᴍʙ ᴇꜰꜰᴇᴄᴛ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
    ]),
    ("▸ ʟᴏᴀᴅɪɴɢ", [
        (".loading [text]", fontify("0% ꜱᴇ 100% ᴩʀᴏɢʀᴇꜱꜱ ʙᴀʀ ᴇꜰꜰᴇᴄᴛ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
    ]),
    ("▸ ʜᴇᴀʀᴛ", [
        (".heart [name]", fontify("ᴩᴜʟꜱɪɴɢ ʀᴀɪɴʙᴏᴡ ʜᴇᴀʀᴛ ᴇꜰꜰᴇᴄᴛ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
    ]),
    ("▸ ʟᴏᴠᴇ", [
        (".love [name]", fontify("ʀᴀɪɴʙᴏᴡ ʜᴇᴀʀᴛ ɢʀɪᴅ + ɪ ʟᴏᴠᴇ ʏᴏᴜ/[name] (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
    ]),
    ("▸ ɢʟɪᴛᴄʜ", [
        (".glitch [text]", fontify("ᴛᴇxᴛ ᴋᴏ ᴢᴀʟɢᴏ / ᴄᴜʀꜱᴇᴅ ꜱᴛʏʟᴇ ᴍᴇ ᴇᴅɪᴛ ᴋᴀʀᴇ")),
        (".glitch (ʀᴇᴩʟʏ)", fontify("ʀᴇᴩʟɪᴇᴅ ᴍꜱɢ ᴋᴏ ɢʟɪᴛᴄʜ ᴍᴇ ʙᴀᴅʟᴇ")),
    ]),
    ("▸ ꜰʟɪᴩ", [
        (".flip [text]", fontify("ᴛᴇxᴛ ᴋᴏ ᴜᴩꜱɪᴅᴇ-ᴅᴏᴡɴ (ᴜʟᴛᴀ) ᴋᴀʀᴋᴇ ᴇᴅɪᴛ ᴋᴀʀᴇ")),
        (".flip (ʀᴇᴩʟʏ)", fontify("ʀᴇᴩʟɪᴇᴅ ᴍꜱɢ ᴋᴏ ꜰʟɪᴩ ᴋᴀʀᴇ")),
    ]),
    ("▸ ᴛᴛꜱ", [
        (".tts [text]", fontify("ᴛᴇxᴛ ᴋᴏ ʜɪɴᴅɪ ᴠᴏɪᴄᴇ ɴᴏᴛᴇ ᴍᴇ ᴄᴏɴᴠᴇʀᴛ ᴋᴀʀᴇ")),
        (".tts (ʀᴇᴩʟʏ)", fontify("ʀᴇᴩʟɪᴇᴅ ᴍꜱɢ ᴋᴏ ᴠᴏɪᴄᴇ ɴᴏᴛᴇ ʙᴀɴᴀʏᴇ")),
    ]),
    ("▸ ᴅʀᴀᴍᴀ", [
        (".drama + lines", fontify("ᴡᴏʀᴅ-ʙʏ-ᴡᴏʀᴅ ꜱᴄʀɪᴩᴛ ᴩʟᴀʏᴇʀ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
        (".drama 1 / clear", fontify("ꜱᴩᴇᴇᴅ ꜱᴇᴛ ᴋᴀʀᴇ ʏᴀ ᴇᴋ ᴛɪᴍᴇ ᴩᴇ ᴇᴋ ʟɪɴᴇ ᴅɪᴋʜᴀʏᴇ")),
    ]),
    ("▸ ᴛʏᴩᴇ / ᴛʏᴩ", [
        (".type [text]", fontify("ʟɪᴠᴇ ᴛʏᴩɪɴɢ ᴄᴜʀꜱᴏʀ ᴇꜰꜰᴇᴄᴛ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
    ]),
    ("▸ ʀᴇᴀᴄᴛ", [
        (".react [emoji]", fontify("ᴛᴀɢ ʏᴀ ʀᴇᴩʟʏ ᴋᴀʀɴᴇ ᴡᴀʟᴏ ᴋᴇ ᴍꜱɢ ᴩᴇ ᴀᴜᴛᴏ ʀᴇᴀᴄᴛ ᴏɴ")),
        (".react off", fontify("ᴀᴜᴛᴏ ʀᴇᴀᴄᴛ ʙᴀɴᴅ ᴋᴀʀᴇ")),
    ]),
]

ADVANCE_CMD_SECTIONS = [
    ("▸ ᴩɪɴɢ", [
        (".ping", fontify("ɪɴ-ᴩʟᴀᴄᴇ ᴩʀᴏɢʀᴇꜱꜱ ʙᴀʀ ᴩɪɴɢ ꜱᴩᴇᴇᴅ & ᴜᴩᴛɪᴍᴇ")),
    ]),
    ("▸ ꜱᴩᴇᴇᴅ", [
        (".speed [sec]", fontify("ʀᴀɪᴅ, ᴏɴᴇᴡᴏʀᴅ, ꜱᴩᴀᴍ, ꜰɪɢʜᴛɪɴɢ & ᴛᴀɢ ꜱᴩᴇᴇᴅ (ᴇ.ɢ. .speed 0.3)")),
        (".speed", fontify("ᴄᴜʀʀᴇɴᴛ ꜱᴩᴇᴇᴅ ᴅᴇʟᴀʏ ᴄʜᴇᴄᴋ ᴋᴀʀᴇ")),
    ]),
    ("▸ ᴄʜᴜᴩ / ʙᴏʟ", [
        (".chup (ʀᴇᴩʟʏ)", fontify("ʀᴇᴩʟɪᴇᴅ ᴜꜱᴇʀ ᴋᴏ ꜱɪʟᴇɴᴛʟʏ ᴍᴜᴛᴇ ᴋᴀʀᴇ (ᴍꜱɢ ᴀᴜᴛᴏ-ᴅᴇʟᴇᴛᴇ)")),
        (".chup all", fontify("ᴩᴏᴏʀᴇ ɢʀᴏᴜᴩ ᴋᴏ ꜱɪʟᴇɴᴛʟʏ ᴍᴜᴛᴇ ᴋᴀʀᴇ")),
        (".bol / .bol all", fontify("ᴜꜱᴇʀ ʏᴀ ᴩᴏᴏʀᴇ ɢʀᴏᴜᴩ ᴋᴏ ᴜɴᴍᴜᴛᴇ ᴋᴀʀᴇ")),
    ]),
    ("▸ ᴀꜰᴋ", [
        (".afk [reason]", fontify("ꜱᴍᴀʀᴛ ᴏꜰꜰʟɪɴᴇ ᴀꜰᴋ ᴍᴏᴅᴇ ᴏɴ (ᴅᴍ/ᴛᴀɢ ᴩᴇ ᴀᴜᴛᴏ ʀᴇᴩʟʏ)")),
        ("ɴᴏʀᴍᴀʟ ᴍꜱɢ", fontify("ᴋᴏɪ ʙʜɪ ɴᴏʀᴍᴀʟ ᴍꜱɢ ʙʜᴇᴊᴛᴇ ʜɪ ᴀꜰᴋ ᴏꜰꜰ")),
    ]),
    ("▸ ᴛɪᴍᴇʙɪᴏ", [
        (".timebio on", fontify("ᴩʀᴏꜰɪʟᴇ ʙɪᴏ ᴍᴇ ʜᴀʀ ᴍɪɴᴜᴛᴇ ʟɪᴠᴇ ɪꜱᴛ ᴄʟᴏᴄᴋ ᴜᴩᴅᴀᴛᴇ")),
        (".timebio off", fontify("ʟɪᴠᴇ ᴄʟᴏᴄᴋ ʙɪᴏ ʙᴀɴᴅ ᴋᴀʀᴇ")),
    ]),
    ("▸ ᴄʟᴏɴᴇ / ʙᴀᴄᴋ", [
        (".clone (ʀᴇᴩʟʏ)", fontify("ᴛᴀʀɢᴇᴛ ᴜꜱᴇʀ ᴋᴀ ɴᴀᴍᴇ, ʙɪᴏ ᴀᴜʀ ᴅᴩ ᴄʟᴏɴᴇ ᴋᴀʀᴇ")),
        (".back", fontify("ᴀᴩɴɪ ᴏʀɪɢɪɴᴀʟ ᴩʀᴏꜰɪʟᴇ & ᴅᴩ ʀᴇꜱᴛᴏʀᴇ ᴋᴀʀᴇ")),
    ]),
    ("▸ ʀᴇᴀᴄᴛ", [
        (".react [emoji]", fontify("ᴛᴀɢ / ʀᴇᴩʟʏ ᴩᴇ ᴀᴜᴛᴏ ʀᴇᴀᴄᴛ ᴏɴ (ᴄᴜꜱᴛᴏᴍ ᴇᴍᴏᴊɪ ꜱᴜᴩᴩᴏʀᴛ)")),
        (".react off", fontify("ᴀᴜᴛᴏ ʀᴇᴀᴄᴛ ᴏꜰꜰ ᴋᴀʀᴇ")),
    ]),
    ("▸ ᴀᴅᴅᴄᴍᴅ (ᴏᴡɴᴇʀ ᴏɴʟʏ)", [
        (".addcmd [name]", fontify("ᴏᴡɴᴇʀ ᴏɴʟʏ — ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ ꜱᴀᴍᴇ-ᴛᴏ-ꜱᴀᴍᴇ ᴛᴇxᴛ/ᴄᴏᴅᴇ/ǫᴜᴏᴛᴇ ꜱᴀᴠᴇ ᴋᴀʀᴇ")),
        ("me / you", fontify("ꜱᴀᴠᴇᴅ ᴛᴇxᴛ ᴍᴇ me/you ᴀᴜᴛᴏ ɴᴀᴀᴍ ꜱᴇ ʀᴇᴩʟᴀᴄᴇ ʜᴏɢᴀ")),
    ]),
    ("▸ ᴅᴇʟᴄᴍᴅ / ʟɪꜱᴛᴄᴍᴅ", [
        (".delcmd [name]", fontify("ꜱᴀᴠᴇᴅ ᴄᴜꜱᴛᴏᴍ ᴄᴏᴍᴍᴀɴᴅ ᴅᴇʟᴇᴛᴇ ᴋᴀʀᴇ (ᴏᴡɴᴇʀ ᴏɴʟʏ)")),
        (".listcmd", fontify("ꜱᴀʙ ꜱᴀᴠᴇᴅ ᴄᴜꜱᴛᴏᴍ ᴄᴏᴍᴍᴀɴᴅꜱ ᴅᴇᴋʜᴇ (.name ꜱᴇ ʀᴜɴ ʜᴏɢɪ)")),
    ]),
    ("▸ ʀᴇʙᴏᴏᴛ / ꜱᴛᴏᴩ", [
        (".reboot / .stop", fontify("ꜱᴀᴀʀɪ ʀᴀɪᴅꜱ, ꜱᴩᴀᴍꜱ, ᴛᴀɢꜱ & ᴀɴɪᴍᴀᴛɪᴏɴꜱ ꜱᴛᴏᴩ ᴋᴀʀᴇ")),
    ]),
    ("▸ ʜᴇʟᴩ / ʟᴏɢᴏᴜᴛ", [
        (".help", fontify("ᴜꜱᴇʀʙᴏᴛ ᴋɪ ꜰᴜʟʟ ᴄᴏᴍᴍᴀɴᴅ ʟɪꜱᴛ ᴅɪᴋʜᴀʏᴇ")),
        (".logout", fontify("ᴜꜱᴇʀʙᴏᴛ ꜱᴇꜱꜱɪᴏɴ ᴅɪꜱᴄᴏɴɴᴇᴄᴛ ᴋᴀʀᴇ")),
    ]),
]

# ONLY text-art / ASCII animation commands — summary WITHOUT ".", expanded WITH "." + art preview!
ANIMATION_CMD_SECTIONS = [
    ("▸ ꜰᴜᴄᴋ", [
        (".fuck", "    /¯ )\n   /¯  /\n  /   /\n/'/  /  /¨¯\\\n('( ( ( ¯~/' )\n \\         /"),
        ("ᴜꜱᴇ", fontify("ʟɪɴᴇ-ʙʏ-ʟɪɴᴇ ᴀꜱᴄɪɪ ꜰɪɴɢᴇʀ ᴛᴇxᴛ ᴀɴɪᴍᴀᴛɪᴏɴ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
    ]),
    ("▸ ꜱᴇx", [
        (".sex [tag/name]", "Target\n⚫█▀█▄▄𓂸 YourName"),
        ("ᴜꜱᴇ", fontify("ᴛᴇxᴛ ᴀʀᴛ ᴀɴɪᴍᴀᴛɪᴏɴ — ᴄᴍᴅ ᴜꜱᴇ ᴋᴀʀɴᴇ ᴡᴀʟᴇ ᴋᴀ ɴᴀᴀᴍ ᴀᴜᴛᴏ ᴀᴀʏᴇɢᴀ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
    ]),
    ("▸ ꜱʜʜ", [
        (".shh [tag/reply]", "⠀.    Me\n⠀⠀⢸⣿⣿⣿⣿⣿⣿\n⠀⢀⣾⣿⣿⣿⣿⣿⣿⣷⠀⠀You\n⢠⣾⣿⣿⠉⣿⣿⣿⣿⣿⡄⢀⣠⣤⣤⣀\n⠀⠀⠀⠀⠀⠀⢸⣿⣿⡿⠀⠀⢀⣴⣿⣿⣿⣿⣟⣋⣁⣀⣀"),
        ("ᴜꜱᴇ", fontify("ᴍᴇ = ᴀᴀᴩᴋᴀ ɴᴀᴀᴍ, ʏᴏᴜ = ᴛᴀɢ/ʀᴇᴩʟɪᴇᴅ ᴜꜱᴇʀ ᴋᴀ ɴᴀᴀᴍ (ᴄᴏᴅᴇ ʙʟᴏᴄᴋ ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
    ]),
    ("▸ ꜱᴩᴀɴᴋ", [
        (".spank [tag/name]", "Me\n\\O/    Target\n  |  (‿∣‿)\n / \\   /   \\"),
        ("ᴜꜱᴇ", fontify("ᴛᴀɢ / ʀᴇᴩʟʏ / ɴᴀᴀᴍ ᴋᴇ ꜱᴀᴀᴛʜ ꜱᴩᴀɴᴋ ᴛᴇxᴛ ᴀɴɪᴍᴀᴛɪᴏɴ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
    ]),
    ("▸ ᴅᴜᴄᴋ", [
        (".duck [name]", "__\n  ( o>\n  ///\\\n  \\V_/_"),
        ("ᴜꜱᴇ", fontify("ᴩʀᴏɢʀᴇꜱꜱɪᴠᴇ ᴀꜱᴄɪɪ ᴅᴜᴄᴋ ᴛᴇxᴛ ᴀɴɪᴍᴀᴛɪᴏɴ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
    ]),
    ("▸ ᴋɪᴛᴛʏ", [
        (".kitty [name]", "/\\_/\\\n( ^.^ )\n > ♥ <"),
        ("ᴜꜱᴇ", fontify("ᴩʀᴏɢʀᴇꜱꜱɪᴠᴇ ᴀꜱᴄɪɪ ᴋɪᴛᴛʏ ᴛᴇxᴛ ᴀɴɪᴍᴀᴛɪᴏɴ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
    ]),
    ("▸ ᴄᴀᴛɴᴀᴩ", [
        (".catnap [name]", "/\\_/\\\n( -.- ) z\n > ~ <  Z"),
        ("ᴜꜱᴇ", fontify("ꜱʟᴇᴇᴩɪɴɢ ᴄᴀᴛ ᴀꜱᴄɪɪ ᴛᴇxᴛ ᴀɴɪᴍᴀᴛɪᴏɴ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
    ]),
    ("▸ ʙᴜɴɴʏ", [
        (".bunny [name]", "(\\_/)\n(o.o)\n(\")_(\")"),
        ("ᴜꜱᴇ", fontify("ᴩʀᴏɢʀᴇꜱꜱɪᴠᴇ ᴀꜱᴄɪɪ ʙᴜɴɴʏ ᴛᴇxᴛ ᴀɴɪᴍᴀᴛɪᴏɴ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)")),
    ]),
    ("▸ ᴩᴀᴄᴍᴀɴ", [
        (".pacman [text]", "ᗧ·····ᴛᴇxᴛ\n   ●··ᴛᴇxᴛ\n     ᗧ ɢᴜʟᴩ!"),
        ("ᴜꜱᴇ", fontify("ᴩᴀᴄᴍᴀɴ ᴅᴏᴛꜱ & ᴛᴇxᴛ ᴇᴀᴛᴇʀ ᴀɴɪᴍᴀᴛɪᴏɴ (.pacman 0.2 text) — ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ")),
    ]),
]

PRO_RAID_SECTIONS = [
    ("▸ ʀᴀɪᴅ", [
        (".raid [count]", fontify("ᴛᴀʀɢᴇᴛ ᴋᴇ ᴍꜱɢ ᴩᴇ ʀᴇᴩʟʏ ᴅᴇᴋᴇ ꜰᴀꜱᴛ ʀᴀɪᴅ (ᴇ.ɢ. .raid 10)")),
        ("ᴅᴇꜰᴀᴜʟᴛ", fontify("ᴄᴏᴜɴᴛ ɴᴀ ᴅᴇɴᴇ ᴩᴀʀ 15 ᴍᴇꜱꜱᴀɢᴇꜱ ʙʜᴇᴊᴛᴀ ʜᴀɪ")),
    ]),
    ("▸ ᴍʀᴀɪᴅ", [
        (".mraid [count]", fontify("ᴛᴀʀɢᴇᴛ ᴋᴇ ᴍꜱɢ ᴩᴇ ᴍᴇɴᴛɪᴏɴ + ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ ʀᴀɪᴅ ᴋᴀʀᴇ")),
    ]),
    ("▸ ꜱʀᴀɪᴅ", [
        (".sraid", fontify("ᴛᴀʀɢᴇᴛ ᴋᴇ ᴍꜱɢ ᴩᴇ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ ᴜʟᴛʀᴀ ꜰᴀꜱᴛ 50x ʀᴀɪᴅ")),
    ]),
    ("▸ ꜱᴩᴇᴇᴅ & ʀᴇʙᴏᴏᴛ", [
        (".speed 0.3", fontify("ʀᴀɪᴅ ᴋɪ ꜱᴩᴇᴇᴅ ꜱᴇᴛ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ")),
        (".reboot / .stop", fontify("ᴄʜᴀʟᴛɪ ʜᴜɪ ʀᴀɪᴅ ᴛᴜʀᴀɴᴛ ꜱᴛᴏᴩ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ")),
    ]),
]

PRO_RRAID_SECTIONS = [
    ("▸ ʀʀᴀɪᴅ", [
        (".rraid (ʀᴇᴩʟʏ)", fontify("ᴛᴀʀɢᴇᴛ ᴋᴇ ᴍꜱɢ ᴩᴇ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ ᴄᴏɴᴛɪɴᴜᴏᴜꜱ ʀᴇᴩʟʏ ʀᴀɪᴅ ᴏɴ")),
        ("ᴡᴏʀᴋɪɴɢ", fontify("ᴛᴀʀɢᴇᴛ ᴊᴀʙ ʙʜɪ ᴍꜱɢ ᴋᴀʀᴇɢᴀ ʙᴏᴛ ᴛᴜʀᴀɴᴛ ʀᴇᴩʟʏ ʀᴀɪᴅ ᴋᴀʀᴇɢᴀ")),
    ]),
    ("▸ ᴅʀʀᴀɪᴅ / ʀᴇʙᴏᴏᴛ", [
        (".drraid (ʀᴇᴩʟʏ)", fontify("ʀᴇᴩʟɪᴇᴅ ᴛᴀʀɢᴇᴛ ᴋɪ ʀᴇᴩʟʏ ʀᴀɪᴅ ꜱᴛᴏᴩ (ʙɪɴᴀ ʀᴇᴩʟʏ ꜱᴀʙ ꜱᴛᴏᴩ)")),
        (".reboot / .stop", fontify("ꜱᴀᴀʀɪ ᴀᴄᴛɪᴠᴇ ʀᴀɪᴅꜱ ᴇᴋ ꜱᴀᴀᴛʜ ꜱᴛᴏᴩ ᴋᴀʀᴇ")),
    ]),
]

PRO_SPAM_SECTIONS = [
    ("▸ ꜱᴩᴀᴍ", [
        (".spam 10 [text]", fontify("ᴅɪʏᴀ ɢᴀʏᴀ ᴛᴇxᴛ 10 ʙᴀᴀʀ ꜱᴩᴀᴍ ᴋᴀʀᴇ (ʀᴇᴩʟʏ ꜱᴜᴩᴩᴏʀᴛ)")),
        (".spam [text]", fontify("ᴄᴏᴜɴᴛ ɴᴀ ᴅᴇɴᴇ ᴩᴀʀ ᴅᴇꜰᴀᴜʟᴛ 10 ʙᴀᴀʀ ꜱᴩᴀᴍ ᴋᴀʀᴇ")),
    ]),
    ("▸ ꜱᴩᴇᴇᴅ & ʀᴇʙᴏᴏᴛ", [
        (".speed 0.2", fontify("ꜱᴩᴀᴍ ᴍᴇꜱꜱᴀɢᴇꜱ ᴋᴇ ʙᴇᴇᴄʜ ᴋɪ ꜱᴩᴇᴇᴅ ꜱᴇᴛ ᴋᴀʀᴇ")),
        (".reboot / .stop", fontify("ᴄʜᴀʟᴛᴀ ʜᴜᴀ ꜱᴩᴀᴍ ᴛᴜʀᴀɴᴛ ꜱᴛᴏᴩ ᴋᴀʀᴇ")),
    ]),
]

PRO_ONEWORD_SECTIONS = [
    ("▸ ᴏɴᴇʀᴀɪᴅ (1.0)", [
        (".oneraid 10 (ʀᴇᴩʟʏ)", fontify("ꜱᴀᴠᴇᴅ ᴏɴᴇ-ᴡᴏʀᴅ ʟɪꜱᴛ ꜱᴇ ᴛᴀʀɢᴇᴛ ᴩᴀʀ ʀᴇᴩʟʏ ʀᴀɪᴅ")),
        (".oneraid [text]", fontify("ᴀᴀᴩᴋᴀ ᴛᴇxᴛ ᴇᴋ-ᴇᴋ ᴡᴏʀᴅ ᴋᴀʀᴋᴇ ᴛᴀʀɢᴇᴛ ᴩᴀʀ ʀᴇᴩʟʏ ᴋᴀʀᴇ")),
    ]),
    ("▸ ᴀᴜᴛᴏ (2.0)", [
        (".auto (ꜱᴀᴠᴇᴅ ᴍꜱɢ)", fontify("ꜱᴀᴠᴇᴅ ᴍꜱɢ ᴍᴇ .auto ʟɪᴋʜᴏ » ᴛᴀʀɢᴇᴛ ᴍꜱɢ ʟɪɴᴋ ᴅᴏ » ᴛᴇxᴛ ʙʜᴇᴊᴏ")),
        (".speed [sec]", fontify("ʜᴀʀ ᴡᴏʀᴅ ᴋᴇ ʙᴇᴇᴄʜ ᴋɪ ꜱᴩᴇᴇᴅ ᴄᴏɴᴛʀᴏʟ ᴋᴀʀᴇ")),
        (".stop / .reboot", fontify("ᴏɴᴇ ᴡᴏʀᴅ 1.0 ʏᴀ 2.0 ᴛᴜʀᴀɴᴛ ꜱᴛᴏᴩ ᴋᴀʀᴇ")),
    ]),
]

FIGHTING_RAID_SECTIONS = [
    ("▸ ꜰɪɢʜᴛɪɴɢ ʀᴀɪᴅ ᴛʀɪɢɢᴇʀ", [
        ("teri maa ki chut (ʀᴇᴩʟʏ)", fontify("ᴛᴀʀɢᴇᴛ ᴋᴇ ᴍꜱɢ ᴩᴇ ᴛᴀɢ ᴋᴀʀᴋᴇ ʙʜᴇᴊᴏ » ʀᴀɪᴅ ꜱᴛᴀʀᴛ (ᴄᴍᴅ ᴅᴇʟᴇᴛᴇ ɴᴀʜɪ ʜᴏɢɪ)")),
        ("[name] teri maa ki chut", fontify("ᴛᴀʀɢᴇᴛ ᴋᴀ ɴᴀᴀᴍ ʟᴇᴋᴇ ᴄᴍᴅ ᴅᴏ (ᴇ.ɢ. raushan teri maa ki chut)")),
    ]),
    ("▸ ꜱᴩᴇᴇᴅ & ꜱᴛᴏᴩ", [
        (".speed 0.5", fontify("ꜰɪɢʜᴛɪɴɢ ʀᴀɪᴅ ᴋɪ ꜱᴩᴇᴇᴅ ꜱᴇᴛ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ")),
        (".reboot / .stop", fontify("ᴄʜᴀʟᴛɪ ʜᴜɪ ꜰɪɢʜᴛɪɴɢ ʀᴀɪᴅ ꜱᴛᴏᴩ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ")),
    ]),
]

FIGHTING_RRAID_SECTIONS = [
    ("▸ ꜰɪɢʜᴛɪɴɢ ʀᴇᴩʟʏ ʀᴀɪᴅ ᴛʀɪɢɢᴇʀ", [
        ("oye chamar uth (ʀᴇᴩʟʏ)", fontify("ᴛᴀʀɢᴇᴛ ᴋᴇ ᴍꜱɢ ᴩᴇ ᴛᴀɢ ᴋᴀʀᴋᴇ ʙʜᴇᴊᴏ » ʀᴇᴩʟʏ ʀᴀɪᴅ ᴏɴ (ᴄᴍᴅ ᴅᴇʟᴇᴛᴇ ɴᴀʜɪ ʜᴏɢɪ)")),
        ("[name] chamar uth", fontify("ᴩʀᴇꜰɪx ɴᴀᴀᴍ ᴋᴇ ꜱᴀᴀᴛʜ (ᴇ.ɢ. raushan chamar uth)")),
    ]),
    ("▸ ꜱᴛᴏᴩ ᴄᴏᴍᴍᴀɴᴅ", [
        (".reboot / .stop", fontify("ꜰɪɢʜᴛɪɴɢ ʀᴇᴩʟʏ ʀᴀɪᴅ ᴛᴜʀᴀɴᴛ ꜱᴛᴏᴩ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ")),
    ]),
]

FIGHTING_REBOOT_SECTIONS = [
    ("▸ ʀᴇʙᴏᴏᴛ / ꜱᴛᴏᴩ", [
        (".reboot", fontify("ꜱᴀᴠᴇᴅ ᴍꜱɢ ʏᴀ ᴄʜᴀᴛ ᴍᴇ ʟɪᴋʜᴏ » ꜱᴀᴀʀɪ ᴀᴄᴛɪᴠᴇ ꜰɪɢʜᴛɪɴɢ ʀᴀɪᴅꜱ ꜱᴛᴏᴩ")),
        (".stop", fontify("ꜱᴀᴀʀɪ ʀᴀɪᴅꜱ, ʀᴇᴩʟʏ ʀᴀɪᴅꜱ ᴀᴜʀ ꜱᴩᴀᴍꜱ ᴇᴋ ꜱᴀᴀᴛʜ ꜱᴛᴏᴩ")),
    ]),
]

FIGHTING_SPAM_SECTIONS = [
    ("▸ ꜱꜱᴩᴀᴍ", [
        (".sspam 20 [text]", fontify("ᴄᴜꜱᴛᴏᴍ .speed ᴋᴇ ꜱᴀᴀᴛʜ ᴜʟᴛʀᴀ ꜱᴩᴀᴍ (ᴄᴍᴅ ᴅᴇʟᴇᴛᴇ ɴᴀʜɪ ʜᴏɢɪ)")),
        (".speed 0.2", fontify("ꜰɪɢʜᴛɪɴɢ ꜱᴩᴀᴍ ᴋɪ ꜱᴩᴇᴇᴅ ꜱᴇᴛ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ")),
        (".reboot / .stop", fontify("ꜱᴩᴀᴍ ꜱᴛᴏᴩ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ")),
    ]),
]

FIGHTING_ONEWORD_SECTIONS = [
    ("▸ ᴀᴜᴛᴏ (ꜰɪɢʜᴛɪɴɢ ᴏɴᴇ ᴡᴏʀᴅ)", [
        (".auto (ꜱᴀᴠᴇᴅ ᴍꜱɢ)", fontify("ꜱᴀᴠᴇᴅ ᴍꜱɢ ᴍᴇ .auto ʟɪᴋʜ ᴋᴀʀ ᴛᴀʀɢᴇᴛ ᴍꜱɢ ʟɪɴᴋ ʙʜᴇᴊᴏ, ꜰɪʀ ᴛᴇxᴛ ʙʜᴇᴊᴏ")),
        (".stop / .reboot", fontify("ᴄʜᴀʟᴛᴀ ʜᴜᴀ ᴏɴᴇ ᴡᴏʀᴅ ᴀᴛᴛᴀᴄᴋ ꜱᴛᴏᴩ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ")),
    ]),
]

CORE_TOOLS_TEXT = fontify(
    "❖ ᴀᴅᴠᴀɴᴄᴇ / ᴄᴏʀᴇ ᴛᴏᴏʟꜱ\n\n"
    "▸ .ping - ᴩɪɴɢ ꜱᴩᴇᴇᴅᴏᴍᴇᴛᴇʀ (ɪɴ-ᴩʟᴀᴄᴇ ᴇᴅɪᴛ)\n"
    "▸ .speed [sec] - ꜱᴩᴇᴇᴅ ᴄᴏɴᴛʀᴏʟ\n"
    "▸ .chup / .bol - ꜱɪʟᴇɴᴛ ᴍᴜᴛᴇ & ᴜɴᴍᴜᴛᴇ (ᴜꜱᴇʀ / ᴀʟʟ)\n"
    "▸ .purge [count] - ʙᴜʟᴋ ᴍᴇꜱꜱᴀɢᴇ ᴄʟᴇᴀɴᴇʀ\n"
    "▸ .afk [reason] - ꜱᴍᴀʀᴛ ᴏꜰꜰʟɪɴᴇ ᴍᴏᴅᴇ\n"
    "▸ .timebio on/off - ʟɪᴠᴇ ɪꜱᴛ ᴄʟᴏᴄᴋ ʙɪᴏ\n"
    "▸ .react [emoji/off] - ᴀᴜᴛᴏ ʀᴇᴀᴄᴛ ᴏɴ ᴛᴀɢ/ʀᴇᴩʟʏ\n"
    "▸ .addcmd [name] - (ᴏᴡɴᴇʀ ᴏɴʟʏ) ꜱᴀᴠᴇ ᴄᴜꜱᴛᴏᴍ ᴄᴍᴅ\n"
    "▸ .delcmd [name] - ᴅᴇʟᴇᴛᴇ ᴄᴜꜱᴛᴏᴍ ᴄᴍᴅ\n"
    "▸ .listcmd - ʟɪꜱᴛ ᴄᴜꜱᴛᴏᴍ ᴄᴍᴅꜱ\n"
    "▸ .logout - ʟᴏɢ ᴏᴜᴛ ᴜꜱᴇʀʙᴏᴛ\n"
    "▸ .help - ᴛʜɪꜱ ᴍᴇɴᴜ"
)

HELP_TEXT = f"""{header()}

❖ PRO COMMANDS (RAID & SPAM)
▸ .raid [count]       Reply pe fast raid
▸ .mraid              Reply + Mention raid
▸ .sraid              Ultra fast raid
▸ .rraid              Continuous reply raid
▸ .drraid             Stop reply raid
▸ .oneraid [count/txt] One word raid 1.0
▸ .auto / .stop       One word raid 2.0 (Smart Link)
▸ .spam [count] [txt] Spam messages
▸ .speed [seconds]    Set delay for Raid/OneWord/Spam/Fighting
▸ .reboot             Stop all raids/spam

❖ FIGHTING COMMANDS (PUBLIC — CMD DELETE NAHI HOTI)
▸ [Target reply] teri maa ki chut
▸ [Target reply] [name] teri maa ki chut
▸ [Target reply] oye chamar uth
▸ [Target reply] [name] chamar uth
▸ .sspam [count] [txt] Custom speed spam
▸ .speed [seconds]    Set delay for all attack cmds
▸ .reboot             Stop all active raids

❖ TEXT ANIMATION COMMANDS (IN-PLACE EDIT)
▸ .fuck               ASCII finger art
▸ .sex [tag/name]     Text art animation (apna naam auto)
▸ .shh [tag/reply]    Braille art (Me = aapka naam, You = tag/reply)
▸ .spank [tag/name]   Spank ASCII art
▸ .duck [name]        ASCII duck art
▸ .kitty [name]       ASCII kitty art
▸ .catnap [name]      ASCII catnap art
▸ .bunny [name]       ASCII bunny art
▸ .pacman [text]      Pacman text eater

❖ FUN COMMANDS (IN-PLACE EDIT)
▸ .rocket / .launch [name]  Space rocket blast-off
▸ .scan / .hack [name]      Terminal cyber hack
▸ .matrix [name]            Digital binary code stream
▸ .bomb [name]              Countdown time-bomb
▸ .loading [text]           Progress bar effect
▸ .heart [name]             Pulsing neon rainbow hearts
▸ .love [name]              Rainbow heart grid + I love you
▸ .glitch [text]            Zalgo corrupted text
▸ .flip [text]              Inverted upside-down text
▸ .tts [text]               Text to Hindi voice note
▸ .drama                    Word by word script player
▸ .type [text]              Live typing effect
▸ .react [emoji/off]        Auto react on tag/reply

{CORE_TOOLS_TEXT}

❖ GROUP MANAGEMENT
▸ .antilink on/off/status/warn   Link guard for this group
▸ .allowlink [domain]            Allow a specific site
▸ .approve / .unapprove          (reply) exempt a trusted user
▸ .chup / .bol                   Mute / Unmute replied user (Silent)
▸ .chup all / .bol all           Mute / Unmute full group (Silent)
▸ .cleaning on/off               Full group message wiper
▸ .purge [count]                 Bulk message cleaner
▸ .gmtag / .gntag                Good morning / Good night member tag
▸ .gmstop / .gnstop              Stop running GM/GN tag

❖ CLONE ENGINE
▸ .clone              Reply to clone user profile
▸ .back               Restore original profile

{footer()}"""

FORCE_JOIN_SUPPORT_LABEL = "˹ 𝐀sʜɪsʜ ꭙ 𝐒ᴜᴘᴘᴏʀᴛ ˼"
FORCE_JOIN_OWNER_LABEL = "𓍼 ໋݊♩ 𝛢 𝐒 𝐇 𝐈 𝐒 𝐇‌ ᯤ‌™"

FORCE_JOIN_TEXT = (
    "✦ 𝗨𝗡𝗔𝗨𝗧𝗛𝗢𝗥𝗜𝗦𝗘𝗗 𝗨𝗦𝗘𝗥 ✦\n\n"
    "❖ ᴇɴᴛʀʏ ᴅᴇɴɪᴇᴅ — ᴛʜɪs ʙᴏᴛ ᴡᴏʀᴋs ᴏɴʟʏ ꜰᴏʀ ᴀᴜᴛʜᴏʀɪsᴇᴅ ᴜsᴇʀs.\n\n"
    f"▸ 𝗝𝗼𝗶𝗻 : {FORCE_JOIN_SUPPORT_LABEL}\n"
    f"▸ 𝗗𝗠 : {FORCE_JOIN_OWNER_LABEL} ꜰᴏʀ ᴀᴄᴛɪᴠᴀᴛɪᴏɴ\n\n"
    "ɢᴇᴛ ᴠᴇʀɪꜰɪᴇᴅ & ᴜɴʟᴏᴄᴋ ꜰᴜʟʟ ᴀᴄᴄᴇss ✓"
)

def build_force_join_entities():
    # Plain message (NO blockquote) — only clickable links for Support & Owner
    entities = []
    sup_idx = FORCE_JOIN_TEXT.index(FORCE_JOIN_SUPPORT_LABEL)
    entities.append(
        MessageEntityTextUrl(
            offset=utf16_len(FORCE_JOIN_TEXT[:sup_idx]),
            length=utf16_len(FORCE_JOIN_SUPPORT_LABEL),
            url=f"https://t.me/{FORCE_CHANNEL}",
        )
    )
    own_idx = FORCE_JOIN_TEXT.index(FORCE_JOIN_OWNER_LABEL)
    entities.append(
        MessageEntityTextUrl(
            offset=utf16_len(FORCE_JOIN_TEXT[:own_idx]),
            length=utf16_len(FORCE_JOIN_OWNER_LABEL),
            url=f"https://t.me/{OWNER_USERNAME}",
        )
    )
    return entities

# ---- Builds welcome caption: From Ashish -> 1-line space -> Hey [Mention] (own quote) -> 1-line space -> Enjoy + Powered (own quote) ----
async def build_welcome_content(first_name: str, user_id: int = None):
    sep = "\n\n"
    title_prefix = f"{WELCOME_TITLE}\n▸ ꜰʀᴏᴍ » "
    title_part = f"{title_prefix}{FROM_TAG}"

    hey_prefix = f"✦ {bold_italic('Hey, ')}"
    styled_name = bold_italic(first_name)
    hey_part = f"{hey_prefix}{styled_name}"

    powered_prefix = "⌯ ᴩᴏᴡєʀєᴅ ʙʏ »  "
    enjoy_part = f"{ENJOY_LINE}\n\n{powered_prefix}{POWERED_BRAND}"

    full_text = title_part + sep + hey_part + sep + enjoy_part
    entities = []

    # "▸ ꜰʀᴏᴍ » 𝐀ꜱʜɪꜱʜ" link entity
    from_offset = utf16_len(title_prefix)
    from_len = utf16_len(FROM_TAG)
    entities.append(MessageEntityTextUrl(offset=from_offset, length=from_len, url=f"https://t.me/{OWNER_USERNAME}"))

    # Separate blockquote for Hey [Mention]
    hey_offset = utf16_len(title_part + sep)
    hey_len = utf16_len(hey_part)
    entities.append(MessageEntityBlockquote(offset=hey_offset, length=hey_len, collapsed=False))

    # User mention link on name
    if user_id is not None:
        name_offset = hey_offset + utf16_len(hey_prefix)
        name_len = utf16_len(styled_name)
        entities.append(MessageEntityTextUrl(offset=name_offset, length=name_len, url=f"tg://user?id={user_id}"))

    # Separate blockquote for Enjoy + Powered By
    enjoy_offset = utf16_len(title_part + sep + hey_part + sep)
    enjoy_len = utf16_len(enjoy_part)
    entities.append(MessageEntityBlockquote(offset=enjoy_offset, length=enjoy_len, collapsed=False))

    # Powered-by brand link entity
    brand_offset = enjoy_offset + utf16_len(f"{ENJOY_LINE}\n\n{powered_prefix}")
    brand_len = utf16_len(POWERED_BRAND)
    entities.append(MessageEntityTextUrl(offset=brand_offset, length=brand_len, url=f"https://t.me/{OWNER_USERNAME}"))

    buttons = await start_buttons()
    return full_text, entities, buttons

# ============================================================
#               FORCE JOIN & BOT INTERFACES
# ============================================================

async def is_subscribed(user_id: int) -> bool:
    try:
        await bot.get_permissions(FORCE_CHANNEL, user_id)
        return True
    except UserNotParticipantError:
        return False
    except Exception:
        return True

async def download_welcome_video():
    if os.path.exists(WELCOME_VIDEO_CACHE):
        return
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(WELCOME_VIDEO_URL) as resp:
                if resp.status == 200:
                    data = await resp.read()
                    with open(WELCOME_VIDEO_CACHE, "wb") as f:
                        f.write(data)
                    print("Welcome video cached successfully.")
                else:
                    print(f"[Welcome Video Download]: HTTP {resp.status}")
    except Exception as e:
        print(f"[Welcome Video Download Error]: {e}")

async def download_force_join_photo():
    if os.path.exists(FORCE_JOIN_PHOTO_CACHE):
        return
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(FORCE_JOIN_PHOTO_URL) as resp:
                if resp.status == 200:
                    data = await resp.read()
                    with open(FORCE_JOIN_PHOTO_CACHE, "wb") as f:
                        f.write(data)
                    print("Force join photo cached successfully.")
                else:
                    print(f"[Force Join Photo Download]: HTTP {resp.status}")
    except Exception as e:
        print(f"[Force Join Photo Download Error]: {e}")

async def send_force_join(chat_id: int):
    """Sends Force Join photo + formatted message (with clickable Support & Owner links) + inline buttons."""
    entities = build_force_join_entities()
    buttons = force_join_buttons()
    photo_source = FORCE_JOIN_PHOTO_CACHE if os.path.exists(FORCE_JOIN_PHOTO_CACHE) else FORCE_JOIN_PHOTO_URL
    try:
        await bot.send_file(
            chat_id,
            file=photo_source,
            caption=FORCE_JOIN_TEXT,
            formatting_entities=entities,
            buttons=buttons,
            link_preview=False,
        )
    except Exception as e:
        await send_error_log(e, context="send_force_join (photo fallback)")
        try:
            await bot.send_message(
                chat_id,
                FORCE_JOIN_TEXT,
                formatting_entities=entities,
                buttons=buttons,
                link_preview=False,
            )
        except Exception as e2:
            await send_error_log(e2, context="send_force_join (text fallback)")

# ---- Cached file_id for rich messages (avoids re-fetching the external URL every time,
# which is what made the login flow slow) ----
RICH_VIDEO_REF = {"ref": WELCOME_VIDEO_URL}

async def prepare_rich_video_ref():
    """Uploads the welcome video to Telegram ONCE and caches the returned file_id, so every
    rich message (welcome, help, login) can reference it instantly instead of re-fetching
    the external catbox URL each time."""
    try:
        doc = await settings_col.find_one({"key": "rich_video_file_id"})
        if doc and doc.get("file_id"):
            RICH_VIDEO_REF["ref"] = doc["file_id"]
            return
    except Exception as e:
        await send_error_log(e, context="prepare_rich_video_ref (db read)")

    if not os.path.exists(WELCOME_VIDEO_CACHE):
        return

    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendVideo"
        with open(WELCOME_VIDEO_CACHE, "rb") as f:
            form = aiohttp.FormData()
            form.add_field("chat_id", str(LOGGER_ID))
            form.add_field("disable_notification", "true")
            form.add_field("video", f, filename="welcome.mp4")
            async with aiohttp.ClientSession() as session:
                async with session.post(url, data=form, timeout=aiohttp.ClientTimeout(total=60)) as resp:
                    data = await resp.json()
        if data.get("ok"):
            file_id = data["result"]["video"]["file_id"]
            RICH_VIDEO_REF["ref"] = file_id
            await settings_col.update_one(
                {"key": "rich_video_file_id"},
                {"$set": {"key": "rich_video_file_id", "file_id": file_id}},
                upsert=True
            )
            print("Rich video file_id cached successfully.")
        else:
            print(f"[Rich Video Upload]: {data.get('description')}")
    except Exception as e:
        print(f"[Rich Video Upload Error]: {e}")
        await send_error_log(e, context="prepare_rich_video_ref (upload)")

BRAND_COPYRIGHT = "Ashish Hoster ©2026"

def resc_multiline(x) -> str:
    """Escapes + converts raw newlines to <br> for rich-message HTML blocks."""
    return resc(x).replace("\n", "<br>")

def _rspacer() -> str:
    """Invisible full-width row, purely to put a gap between button rows."""
    return rrow(rbtn("⠀", "noop"))

def _welcome_buttons_html(how_to_use_link) -> str:
    if how_to_use_link:
        how_to_use_tag = rubtn("˹ ʜσᴡ ᴛσ υsє ˼", how_to_use_link, style="primary")
    else:
        how_to_use_tag = rbtn("˹ ʜσᴡ ᴛσ υsє ˼", "how_to_use_soon", style="primary")
    return (
        rrow(rbtn("˹ ʜєʟᴘ ᴧηᴅ ᴄσϻϻᴧηᴅs ˼", "menu_help_cats", style="primary"))
        + _rspacer()
        + rrow(how_to_use_tag, rubtn("˹ sυᴘᴘσʀᴛ ˼", SUPPORT_URL, style="primary"))
        + _rspacer()
        + rrow(rbtn("˹ ʜєʟᴘ ˼", "open_help_guide"), rubtn("˹ ϻʏ ʜσϻє ˼", MY_HOME_URL))
        + _rspacer()
        + rrow(rbtn("˹ ʟσɢɪη υsєʀʙσᴛ ˼", "start_login"))
        + _rspacer()
        + rrow(rubtn("˹ ϻʏ ϻᴧsᴛєʀ ˼", f"https://t.me/{OWNER_USERNAME}", style="danger"))
    )

def _help_cats_inline_markup() -> dict:
    # External inline keyboard below the Rich Message:
    # Starting 3 buttons BLUE (primary), next 3 NORMAL, last BACK RED (danger)
    return {
        "inline_keyboard": [
            [ik_btn("˹ ɢʀσυᴘ ϻᴧηᴧɢєϻєηᴛ ᴄϻᴅs ˼", "group_mgmt_cmds_menu", style="primary")],
            [
                ik_btn("˹ ᴘʀσ ᴄϻᴅs ˼", "pro_cmds_menu", style="primary"),
                ik_btn("˹ ꜰυη ᴄϻᴅs ˼", "fun_cmds_menu", style="primary"),
            ],
            [
                ik_btn("˹ ᴧᴅᴠᴧηᴄє ᴄϻᴅ ˼", "advance_cmds_menu"),
                ik_btn("˹ ꜰɪɢʜᴛɪηɢ ᴄϻᴅ ˼", "fighting_cmds_menu"),
            ],
            [ik_btn("˹ ᴧηɪϻᴧᴛɪση ᴄϻᴅs ˼", "animation_cmds_menu")],
            [ik_btn("˹ ʙᴧᴄᴋ ˼", "welcome_panel_back", style="danger")],
        ]
    }

def _pro_cmds_inline_markup() -> dict:
    return {
        "inline_keyboard": [
            [
                ik_btn("˹ ʀᴧɪᴅ ˼", "info_raid", style="primary"),
                ik_btn("˹ ʀєᴘʟʏ ʀᴧɪᴅ ˼", "info_rraid", style="primary"),
            ],
            [
                ik_btn("˹ sᴘᴧϻ ˼", "info_spam"),
                ik_btn("˹ σηє ᴡσʀᴅ ˼", "info_oneraid"),
            ],
            [ik_btn("˹ ʙᴧᴄᴋ ˼", "menu_help_cats", style="danger")],
        ]
    }

def _fighting_cmds_inline_markup() -> dict:
    return {
        "inline_keyboard": [
            [
                ik_btn("˹ ʀᴧɪᴅ ˼", "fg_info_raid", style="primary"),
                ik_btn("˹ ʀєᴘʟʏ ʀᴧɪᴅ ˼", "fg_info_rraid", style="primary"),
            ],
            [ik_btn("˹ ʀєʙσσᴛ ˼", "fg_info_reboot")],
            [
                ik_btn("˹ sᴘᴧϻ ˼", "fg_info_spam"),
                ik_btn("˹ σηє ᴡσʀᴅ ˼", "fg_info_oneword"),
            ],
            [ik_btn("˹ ʙᴧᴄᴋ ˼", "menu_help_cats", style="danger")],
        ]
    }

def _back_only_inline_markup(target: str = "welcome_panel_back") -> dict:
    return {"inline_keyboard": [[ik_btn("˹ ʙᴧᴄᴋ ˼", target, style="danger")]]}

def _back_only_button_html(target: str = "welcome_panel_back") -> str:
    return rrow(rbtn("˹ ʙᴧᴄᴋ ˼", target, style="danger"))

def _video_block_html(spoiler: bool = True) -> str:
    vid = f'<video src="{rattr(RICH_VIDEO_REF["ref"])}"></video>'
    return f"<tg-spoiler>{vid}</tg-spoiler>" if spoiler else vid

async def build_welcome_rich_html(first_name: str, user_id: int) -> str:
    how_to_use_link = await get_how_to_use_link()
    owner_link = f"https://t.me/{OWNER_USERNAME}"

    title_header = f"<p><b>{resc(WELCOME_TITLE)}</b></p>"
    media_block = (
        "<blockquote>"
        f"{_video_block_html(spoiler=True)}"
        f"<p>◈ {resc(BRAND_COPYRIGHT)}</p>"
        f'<p>▸ ꜰʀᴏᴍ » <a href="{rattr(owner_link)}">{resc(FROM_TAG)}</a></p>'
        "</blockquote>"
    )
    hey_text = resc(bold_italic("Hey, "))
    hey_name = resc(bold_italic(first_name))
    hey_block = (
        "<blockquote>"
        f'<p>✦ {hey_text}<a href="tg://user?id={user_id}">{hey_name}</a></p>'
        "</blockquote>"
    )
    # Leading <p> keeps BQ2->BQ3 at ~30px (matching BQ1->BQ2 ~24px);
    # omitting trailing </p> keeps BQ3->Buttons at ~35-39px (instead of 8px or 108px!)
    enjoy_block = (
        "<blockquote>"
        f"<p>{resc(ENJOY_LINE)}</p>"
        f'⌯ ᴩᴏᴡєʀєᴅ ʙʏ »  <a href="{rattr(owner_link)}">{resc(POWERED_BRAND)}</a>'
        "</blockquote>"
    )
    buttons_html = _welcome_buttons_html(how_to_use_link)
    return title_header + media_block + hey_block + enjoy_block + buttons_html

async def build_welcome_rich_html_compat(first_name: str, user_id: int) -> str:
    """Fallback if Telegram rejects mixed <p> + bare text inside enjoy_block."""
    how_to_use_link = await get_how_to_use_link()
    owner_link = f"https://t.me/{OWNER_USERNAME}"

    title_header = f"<p><b>{resc(WELCOME_TITLE)}</b></p>"
    media_block = (
        "<blockquote>"
        f"{_video_block_html(spoiler=True)}"
        f"<p>◈ {resc(BRAND_COPYRIGHT)}</p>"
        f'<p>▸ ꜰʀᴏᴍ » <a href="{rattr(owner_link)}">{resc(FROM_TAG)}</a></p>'
        "</blockquote>"
    )
    hey_text = resc(bold_italic("Hey, "))
    hey_name = resc(bold_italic(first_name))
    hey_block = (
        "<blockquote>"
        f'<p>✦ {hey_text}<a href="tg://user?id={user_id}">{hey_name}</a></p>'
        "</blockquote>"
    )
    enjoy_block = (
        "<blockquote>"
        f"{resc(ENJOY_LINE)}<br>⠀<br>"
        f'⌯ ᴩᴏᴡєʀєᴅ ʙʏ »  <a href="{rattr(owner_link)}">{resc(POWERED_BRAND)}</a>'
        "</blockquote>"
    )
    buttons_html = _welcome_buttons_html(how_to_use_link)
    return title_header + media_block + hey_block + enjoy_block + buttons_html

async def build_welcome_rich_html_novideo(first_name: str, user_id: int) -> str:
    """Fallback variant without the <video> tag, in case Telegram rejects the video block."""
    how_to_use_link = await get_how_to_use_link()
    owner_link = f"https://t.me/{OWNER_USERNAME}"

    title_header = f"<p><b>{resc(WELCOME_TITLE)}</b></p>"
    media_block = (
        "<blockquote>"
        f"<p>◈ {resc(BRAND_COPYRIGHT)}</p>"
        f'<p>▸ ꜰʀᴏᴍ » <a href="{rattr(owner_link)}">{resc(FROM_TAG)}</a></p>'
        "</blockquote>"
    )
    hey_text = resc(bold_italic("Hey, "))
    hey_name = resc(bold_italic(first_name))
    hey_block = (
        "<blockquote>"
        f'<p>✦ {hey_text}<a href="tg://user?id={user_id}">{hey_name}</a></p>'
        "</blockquote>"
    )
    enjoy_block = (
        "<blockquote>"
        f"<p>{resc(ENJOY_LINE)}</p>"
        f'⌯ ᴩᴏᴡєʀєᴅ ʙʏ »  <a href="{rattr(owner_link)}">{resc(POWERED_BRAND)}</a>'
        "</blockquote>"
    )
    buttons_html = _welcome_buttons_html(how_to_use_link)
    return title_header + media_block + hey_block + enjoy_block + buttons_html

_rich_welcome_err_t = [0.0]

async def _report_rich_welcome_failure(errs: list):
    if time.time() - _rich_welcome_err_t[0] < 60:
        return
    _rich_welcome_err_t[0] = time.time()
    asyncio.create_task(log_to_channel(
        f"⚠️ **Rich welcome message failed, used classic fallback.**\n`{' | '.join(dict.fromkeys(errs))[:900]}`"
    ))

async def send_welcome_display(chat_id, first_name, user_id=None):
    """Tries real embedded-button rich messages first (video+text+buttons all in ONE message,
    exactly like the screenshot). Falls back to classic video+caption+keyboard if the
    brand-new Bot API 10.3 rich message call fails for any reason."""
    uid = user_id if user_id is not None else chat_id
    errs = []
    for html_builder in (build_welcome_rich_html, build_welcome_rich_html_compat, build_welcome_rich_html_novideo):
        try:
            html = await html_builder(first_name, uid)
            await send_rich(chat_id, html)
            return
        except Exception as e:
            errs.append(str(e))

    asyncio.create_task(_report_rich_welcome_failure(errs))

    # ---- Classic fallback: single video message with caption + attached keyboard ----
    try:
        full_text, entities, buttons = await build_welcome_content(first_name, uid)
        video_path = WELCOME_VIDEO_CACHE if os.path.exists(WELCOME_VIDEO_CACHE) else WELCOME_VIDEO_URL
        await bot.send_file(
            chat_id,
            file=video_path,
            caption=full_text,
            formatting_entities=entities,
            buttons=buttons,
            link_preview=False
        )
    except Exception as e:
        await send_error_log(e, context="send_welcome_display (classic video fallback)")
        try:
            full_text, entities, buttons = await build_welcome_content(first_name, uid)
            await bot.send_message(
                chat_id,
                full_text,
                formatting_entities=entities,
                buttons=buttons,
                link_preview=False
            )
        except Exception as e2:
            await send_error_log(e2, context="send_welcome_display (final text fallback)")

async def send_rich_video_menu(chat_id: int, body_text: str, buttons_html: str = "", reply_markup: dict = None):
    """Video (spoiler) on top + quoted body text in a rich message.
    When reply_markup is provided, buttons are attached OUTSIDE the bubble as normal
    inline buttons below the rich message."""
    html = (
        f"<blockquote>{_video_block_html(spoiler=True)}</blockquote>"
        f"<blockquote>{resc_multiline(body_text)}</blockquote>"
        f"{buttons_html}"
    )
    await send_rich(chat_id, html, reply_markup=reply_markup)

async def wait_for_reply(chat_id: int, user_id: int, timeout: int = 300):
    """Manually waits for the next incoming text message from user_id in chat_id, without
    relying on Telethon's Conversation (which got confused once we stopped sending prompts
    through conv.send_message, causing the login flow to go silent after the phone number).
    Raises asyncio.TimeoutError if nothing arrives in time."""
    loop = asyncio.get_event_loop()
    future = loop.create_future()

    async def handler(event):
        if event.chat_id == chat_id and event.sender_id == user_id:
            if not future.done():
                future.set_result(event)

    bot.add_event_handler(handler, events.NewMessage(chats=chat_id, incoming=True))
    try:
        return await asyncio.wait_for(future, timeout=timeout)
    finally:
        bot.remove_event_handler(handler)

async def send_login_screen(chat_id: int, plain_text: str):
    """Full-screen rich message for the login flow — NO video (just the quoted text as
    its own rich message), so it stays instant/fast. Falls back to a classic plain
    blockquote message if the rich call fails, so the login flow never breaks."""
    try:
        html = f"<blockquote>{resc_multiline(plain_text)}</blockquote>"
        await send_rich(chat_id, html)
        return
    except Exception:
        pass
    try:
        entity = MessageEntityBlockquote(offset=0, length=utf16_len(plain_text), collapsed=False)
        await bot.send_message(chat_id, plain_text, formatting_entities=[entity], link_preview=False)
    except Exception as e:
        await send_error_log(e, context="send_login_screen")

@bot.on(events.NewMessage(pattern=r"^/start"))
async def start_handler(event):
    try:
        uid = event.sender_id
        if event.is_private:
            try:
                await bot_users_col.update_one(
                    {"user_id": int(uid)}, 
                    {"$set": {"user_id": int(uid), "date": datetime.now()}}, 
                    upsert=True
                )
            except Exception as e:
                await send_error_log(e, context="start_handler - MongoDB User Save")

        sender = await event.get_sender()
        first = sender.first_name if sender and sender.first_name else "User"
        await send_welcome_display(event.chat_id, first, uid)
    except Exception as e:
        await send_error_log(e, context="/start Handler")

@bot.on(events.CallbackQuery(data=b"noop"))
async def noop_callback(event):
    try:
        await event.answer()
    except Exception:
        pass

@bot.on(events.CallbackQuery(data=b"check_joined"))
async def check_joined_callback(event):
    try:
        uid = event.sender_id
        if await is_subscribed(uid):
            await event.answer("✅ ᴠᴇʀɪꜰɪᴇᴅ!", alert=False)
            try:
                await event.delete()
            except Exception:
                pass
            sender = await event.get_sender()
            first = sender.first_name if sender and sender.first_name else "User"
            await send_welcome_display(event.chat_id, first, uid)
        else:
            await event.answer("❌ ᴀᴀᴩɴᴇ ᴀʙʜɪ ᴛᴀᴋ ᴄʜᴀɴɴᴇʟ ᴊᴏɪɴ ɴᴀʜɪ ᴋɪʏᴀ!", alert=True)
    except Exception as e:
        await send_error_log(e, context="check_joined_callback")

# ---- NEW: How to use / Back panel callbacks ----
# The welcome panel is now a real rich message (video+text+buttons embedded via raw
# sendRichMessage), which Telethon's event.edit() cannot modify in place. So instead
# of editing, these callbacks delete the current message and send a fresh one.
@bot.on(events.CallbackQuery(data=b"how_to_use_soon"))
async def how_to_use_soon_cb(event):
    await event.answer()
    try:
        try:
            await event.delete()
        except Exception:
            pass
        text = "ᴄσϻɪηɢ sσση..."
        buttons = [[safe_button("inline", "˹ ʙᴧᴄᴋ ˼", b"welcome_panel_back")]]
        await bot.send_message(event.chat_id, text, buttons=buttons, link_preview=False)
    except Exception as e:
        await send_error_log(e, context="how_to_use_soon_cb")

@bot.on(events.CallbackQuery(data=b"welcome_panel_back"))
async def welcome_panel_back_cb(event):
    await event.answer()
    try:
        sender = await event.get_sender()
        first = sender.first_name if sender and sender.first_name else "User"
        try:
            await event.delete()
        except Exception:
            pass
        await send_welcome_display(event.chat_id, first, event.sender_id)
    except Exception as e:
        await send_error_log(e, context="welcome_panel_back_cb")

# ----------------- ADMIN, STATUS & BETA COMMANDS -----------------

@bot.on(events.NewMessage(pattern=r"^/status$"))
async def bot_status_cmd(event):
    if int(event.sender_id) != int(OWNER_ID):
        return
    try:
        total_started_users = await bot_users_col.count_documents({})
        total_logins = await sessions_col.count_documents({})
        total_active_clients = len(active_clients)
        total_admins = await admins_col.count_documents({})
        total_beta = await beta_users_col.count_documents({})

        active_raids_count = sum(len(v) for v in active_raids.values())
        active_rraids_count = sum(len(v) for v in active_reply_raids.values())
        active_special_raids_count = sum(len(v) for v in active_special_raids.values())
        total_running_attacks = active_raids_count + active_rraids_count + active_special_raids_count

        status_text = (
            "📊 ╭──「 𝐀𝐒𝐇𝐈𝐒𝐇 𝐗 𝐇𝐎𝐒𝐓𝐄𝐑 • 𝐒𝐓𝐀𝐓𝐔𝐒 」──╮\n"
            "│\n"
            f"├── 👑 ⇒ 𝐎ᴡɴᴇʀ : {MASTER}\n"
            f"├── ⏱ ⇒ 𝐔ᴩᴛɪᴍᴇ : {uptime()}\n"
            f"├── 🌐 ⇒ 𝐒ᴇʀᴠᴇʀ 𝐒ᴛᴀᴛᴜꜱ : ⚡ 𝐎ɴʟɪɴᴇ & 𝐅ᴀꜱᴛ\n"
            "│\n"
            f"├── 👥 ⇒ 𝐓ᴏᴛᴀʟ 𝐒ᴛᴀʀᴛ 𝐔ꜱᴇʀꜱ : `{total_started_users}`\n"
            f"├── 🔐 ⇒ 𝐓ᴏᴛᴀʟ 𝐋ᴏɢɪɴ 𝐔ꜱᴇʀʙᴏᴛꜱ : `{total_logins}`\n"
            f"├── 🟢 ⇒ 𝐀ᴄᴛɪᴠᴇ 𝐔ꜱᴇʀʙᴏᴛ 𝐍ᴏᴅᴇꜱ : `{total_active_clients}`\n"
            f"├── 🛡️ ⇒ 𝐏ʀᴏᴛᴇᴄᴛᴇᴅ 𝐀ᴅᴍɪɴꜱ : `{total_admins}`\n"
            f"├── 🧪 ⇒ 𝐒ᴩᴇᴄɪᴀʟ 𝐁ᴇᴛᴀ 𝐔ꜱᴇʀꜱ : `{total_beta}`\n"
            "│\n"
            f"├── ⚔️ ⇒ 𝐑ᴜɴɴɪɴɢ 𝐀ᴛᴛᴀᴄᴋꜱ : `{total_running_attacks}`\n"
            f"├── 🕒 ⇒ 𝐋ᴀꜱᴛ 𝐑ᴇ-ᴄʜᴇᴄᴋ : {datetime.now().strftime('%d-%m-%Y %H:%M:%S')}\n"
            "│\n"
            "╰──────────────────────────────────────────╯"
        )

        styled_text = fontify(status_text)
        await event.respond(
            styled_text,
            formatting_entities=[quote_entity(styled_text, collapsed=False)],
            link_preview=False
        )
    except Exception as e:
        await send_error_log(e, context="/status Command")

@bot.on(events.NewMessage(pattern=r"^/add_admin(?: (.+))?"))
async def add_admin_cmd(event):
    try:
        if int(event.sender_id) != int(OWNER_ID):
            return
        args = event.pattern_match.group(1)
        target_id = None
        reply = await event.get_reply_message()
        if reply and reply.sender_id:
            target_id = reply.sender_id
        elif args and args.strip().isdigit():
            target_id = int(args.strip())
        
        if not target_id:
            msg = "⚠️ ᴜꜱᴀɢᴇ: `/add_admin <user_id>`"
            await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
            return

        await admins_col.update_one(
            {"user_id": int(target_id)},
            {"$set": {"user_id": int(target_id), "added_at": datetime.now()}},
            upsert=True
        )
        msg = f"✅ ᴜꜱᴇʀ `{target_id}` ᴋᴏ ᴀᴅᴍɪɴ/ᴩʀᴏᴛᴇᴄᴛɪᴏɴ ᴀᴄᴄᴇꜱꜱ ᴅɪʏᴀ ɢᴀʏᴀ!"
        await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
    except Exception as e:
        await send_error_log(e, context="/add_admin")

@bot.on(events.NewMessage(pattern=r"^/rem_admin(?: (.+))?"))
async def rem_admin_cmd(event):
    try:
        if int(event.sender_id) != int(OWNER_ID):
            return
        args = event.pattern_match.group(1)
        target_id = None
        reply = await event.get_reply_message()
        if reply and reply.sender_id:
            target_id = reply.sender_id
        elif args and args.strip().isdigit():
            target_id = int(args.strip())

        if not target_id:
            msg = "⚠️ ᴜꜱᴀɢᴇ: `/rem_admin <user_id>`"
            await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
            return

        await admins_col.delete_one({"user_id": int(target_id)})
        msg = f"🛑 ᴜꜱᴇʀ `{target_id}` ᴋᴀ ᴀᴅᴍɪɴ ᴀᴄᴄᴇꜱꜱ ʜᴀᴛᴀ ᴅɪʏᴀ ɢᴀʏᴀ!"
        await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
    except Exception as e:
        await send_error_log(e, context="/rem_admin")

@bot.on(events.NewMessage(pattern=r"^/add_beta(?: (.+))?"))
async def add_beta_cmd(event):
    try:
        if int(event.sender_id) != int(OWNER_ID):
            return
        args = event.pattern_match.group(1)
        target_id = None
        reply = await event.get_reply_message()
        if reply and reply.sender_id:
            target_id = reply.sender_id
        elif args and args.strip().isdigit():
            target_id = int(args.strip())
        
        if not target_id:
            msg = "⚠️ ᴜꜱᴀɢᴇ: `/add_beta <user_id>`"
            await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
            return

        await beta_users_col.update_one(
            {"user_id": int(target_id)},
            {"$set": {"user_id": int(target_id), "added_at": datetime.now()}},
            upsert=True
        )
        msg = f"✅ ᴜꜱᴇʀ `{target_id}` ᴋᴏ ꜱᴩᴇᴄɪᴀʟ ʙᴇᴛᴀ ᴀᴄᴄᴇꜱꜱ ᴅᴇ ᴅɪʏᴀ ɢᴀʏᴀ ʜᴀɪ!"
        await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
    except Exception as e:
        await send_error_log(e, context="/add_beta")

@bot.on(events.NewMessage(pattern=r"^/rem_beta(?: (.+))?"))
async def rem_beta_cmd(event):
    try:
        if int(event.sender_id) != int(OWNER_ID):
            return
        args = event.pattern_match.group(1)
        target_id = None
        reply = await event.get_reply_message()
        if reply and reply.sender_id:
            target_id = reply.sender_id
        elif args and args.strip().isdigit():
            target_id = int(args.strip())

        if not target_id:
            msg = "⚠️ ᴜꜱᴀɢᴇ: `/rem_beta <user_id>`"
            await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
            return

        await beta_users_col.delete_one({"user_id": int(target_id)})
        msg = f"🛑 ᴜꜱᴇʀ `{target_id}` ᴋᴀ ꜱᴩᴇᴄɪᴀʟ ʙᴇᴛᴀ ᴀᴄᴄᴇꜱꜱ ʜᴀᴛᴀ ᴅɪʏᴀ ɢᴀʏᴀ!"
        await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
    except Exception as e:
        await send_error_log(e, context="/rem_beta")

@bot.on(events.NewMessage(pattern=r"^/add_message$"))
async def add_special_message(event):
    try:
        if int(event.sender_id) != int(OWNER_ID):
            msg = "❌ ꜱɪʀꜰ ᴏᴡɴᴇʀ ʜɪ ᴍᴇꜱꜱᴀɢᴇꜱ ᴀᴅᴅ ᴋᴀʀ ꜱᴀᴋᴛᴀ ʜᴀɪ!"
            await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
            return
        reply = await event.get_reply_message()
        if not reply:
            msg = "⚠️ ᴋɪꜱɪ ᴩᴀʀᴀɢʀᴀᴩʜ ᴍᴇꜱꜱᴀɢᴇ ᴩᴇ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `/add_message` ʟɪᴋʜᴇɪɴ."
            await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
            return

        raw_text = reply.text or reply.message or ""
        lines = [line.strip() for line in raw_text.split("\n") if line.strip()]
        if not lines:
            msg = "⚠️ ɪꜱ ᴍᴇꜱꜱᴀɢᴇ ᴍᴇ ᴋᴏɪ ʟɪɴᴇꜱ ɴᴀʜɪ ᴍɪʟɪ!"
            await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
            return

        last_doc = await special_msgs_col.find_one(sort=[("line_num", -1)])
        start_num = (last_doc["line_num"] + 1) if (last_doc and "line_num" in last_doc) else 1

        count = 0
        for idx, l in enumerate(lines):
            current_num = start_num + idx
            try:
                await special_msgs_col.update_one(
                    {"line_num": current_num},
                    {"$set": {"line_num": current_num, "text": l, "added_at": datetime.now()}},
                    upsert=True
                )
                count += 1
            except Exception as e:
                await send_error_log(e, context="MongoDB Message Insert")

        msg = f"✅ ᴛᴏᴛᴀʟ {count} ꜱᴩᴇᴄɪᴀʟ ᴍᴇꜱꜱᴀɢᴇꜱ ꜱᴀᴠᴇ ʜᴏ ɢᴀʏᴇ! (ʟɪɴᴇꜱ: {start_num} ꜱᴇ {start_num + count - 1})"
        await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
    except Exception as e:
        await send_error_log(e, context="/add_message")

@bot.on(events.NewMessage(pattern=r"^/add_raid_message$"))
async def add_raid_message_cmd(event):
    try:
        if int(event.sender_id) != int(OWNER_ID):
            msg = "❌ ꜱɪʀꜰ ᴏᴡɴᴇʀ ʜɪ ʀᴀɪᴅ ᴍᴇꜱꜱᴀɢᴇꜱ ᴀᴅᴅ ᴋᴀʀ ꜱᴀᴋᴛᴀ ʜᴀɪ!"
            await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
            return
        reply = await event.get_reply_message()
        if not reply:
            msg = "⚠️ ᴋɪꜱɪ ᴩᴀʀᴀɢʀᴀᴩʜ ᴍᴇꜱꜱᴀɢᴇ ᴩᴇ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `/add_raid_message` ʟɪᴋʜᴇɪɴ."
            await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
            return

        raw_text = reply.text or reply.message or ""
        lines = [line.strip() for line in raw_text.split("\n") if line.strip()]
        if not lines:
            msg = "⚠️ ɪꜱ ᴍᴇꜱꜱᴀɢᴇ ᴍᴇ ᴋᴏɪ ʟɪɴᴇꜱ ɴᴀʜɪ ᴍɪʟɪ!"
            await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
            return

        last_doc = await raid_msgs_col.find_one(sort=[("line_num", -1)])
        start_num = (last_doc["line_num"] + 1) if (last_doc and "line_num" in last_doc) else 1

        count = 0
        for idx, l in enumerate(lines):
            current_num = start_num + idx
            try:
                await raid_msgs_col.update_one(
                    {"line_num": current_num},
                    {"$set": {"line_num": current_num, "text": l, "added_at": datetime.now()}},
                    upsert=True
                )
                count += 1
            except Exception as e:
                await send_error_log(e, context="MongoDB Raid Message Insert")

        msg = f"✅ ᴛᴏᴛᴀʟ {count} ʀᴀɪᴅ ᴍᴇꜱꜱᴀɢᴇꜱ ꜱᴀᴠᴇ ʜᴏ ɢᴀʏᴇ! (ʟɪɴᴇꜱ: {start_num} ꜱᴇ {start_num + count - 1})"
        await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
    except Exception as e:
        await send_error_log(e, context="/add_raid_message")

@bot.on(events.NewMessage(pattern=r"^/add_one_word$"))
async def add_one_word_cmd(event):
    try:
        if int(event.sender_id) != int(OWNER_ID):
            msg = "❌ ꜱɪʀꜰ ᴏᴡɴᴇʀ ʜɪ ᴏɴᴇ ᴡᴏʀᴅ ᴍᴇꜱꜱᴀɢᴇꜱ ᴀᴅᴅ ᴋᴀʀ ꜱᴀᴋᴛᴀ ʜᴀɪ!"
            await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
            return
        reply = await event.get_reply_message()
        if not reply:
            msg = "⚠️ ᴋɪꜱɪ ᴩᴀʀᴀɢʀᴀᴩʜ ᴍᴇꜱꜱᴀɢᴇ ᴩᴇ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `/add_one_word` ʟɪᴋʜᴇɪɴ."
            await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
            return

        raw_text = reply.text or reply.message or ""
        words = [w.strip() for w in raw_text.split() if w.strip()]
        if not words:
            msg = "⚠️ ɪꜱ ᴍᴇꜱꜱᴀɢᴇ ᴍᴇ ᴋᴏɪ ᴡᴏʀᴅꜱ ɴᴀʜɪ ᴍɪʟᴇ!"
            await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
            return

        last_doc = await one_word_msgs_col.find_one(sort=[("word_num", -1)])
        start_num = (last_doc["word_num"] + 1) if (last_doc and "word_num" in last_doc) else 1

        count = 0
        for idx, w in enumerate(words):
            current_num = start_num + idx
            try:
                await one_word_msgs_col.update_one(
                    {"word_num": current_num},
                    {"$set": {"word_num": current_num, "text": w, "added_at": datetime.now()}},
                    upsert=True
                )
                count += 1
            except Exception as e:
                await send_error_log(e, context="MongoDB One Word Insert")

        msg = f"✅ ᴛᴏᴛᴀʟ {count} ᴏɴᴇ ᴡᴏʀᴅ ᴍᴇꜱꜱᴀɢᴇꜱ ꜱᴀᴠᴇ ʜᴏ ɢᴀʏᴇ! (ᴡᴏʀᴅꜱ: {start_num} ꜱᴇ {start_num + count - 1})"
        await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
    except Exception as e:
        await send_error_log(e, context="/add_one_word")

# ---- NEW: /add_link_vedio owner command (sets How to Use button link) ----
@bot.on(events.NewMessage(pattern=r"^/add_link_vedio(?: (.+))?"))
async def add_link_vedio_cmd(event):
    if int(event.sender_id) != int(OWNER_ID):
        return
    arg = event.pattern_match.group(1)
    if not arg or not arg.strip():
        msg = "⚠️ ᴜꜱᴀɢᴇ: `/add_link_vedio <link>`"
        await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
        return
    link = arg.strip()
    await settings_col.update_one(
        {"key": "how_to_use_link"},
        {"$set": {"key": "how_to_use_link", "link": link}},
        upsert=True
    )
    msg = f"✅ ʜᴏᴡ ᴛᴏ ᴜꜱᴇ ʟɪɴᴋ ꜱᴇᴛ: {link}"
    await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])

@bot.on(events.NewMessage(pattern=r"^/setphoto$"))
async def setphoto_handler(event):
    if int(event.sender_id) != int(OWNER_ID):
        return
    reply = await event.get_reply_message()
    if not reply or not reply.photo:
        msg = "⚠️ ᴋɪꜱɪ ᴩʜᴏᴛᴏ ᴋᴏ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `/setphoto` ʟɪᴋʜᴏ."
        await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
        return

    st_msg = "⏳ ꜱᴀᴠɪɴɢ ᴩʜᴏᴛᴏ ᴛᴏ ᴅᴀᴛᴀʙᴀꜱᴇ..."
    status = await event.respond(fontify(st_msg), formatting_entities=[quote_entity(fontify(st_msg), collapsed=False)])
    try:
        await reply.download_media(file=PHOTO_CACHE_PATH)
        if os.path.exists(VIDEO_CACHE_PATH):
            os.remove(VIDEO_CACHE_PATH)

        with open(PHOTO_CACHE_PATH, "rb") as f:
            photo_data = f.read()

        CACHED_MEDIA["type"] = "photo"
        CACHED_MEDIA["path"] = PHOTO_CACHE_PATH

        await settings_col.update_one(
            {"key": "welcome_media_data"},
            {"$set": {"key": "welcome_media_data", "type": "photo", "data": photo_data}},
            upsert=True
        )
        fin_msg = "✅ ᴡᴇʟᴄᴏᴍᴇ ᴩʜᴏᴛᴏ ᴜᴩᴅᴀᴛᴇᴅ & ᴩᴇʀᴍᴀɴᴇɴᴛʟʏ ꜱᴀᴠᴇᴅ!"
        await status.edit(fontify(fin_msg), formatting_entities=[quote_entity(fontify(fin_msg), collapsed=False)])
    except Exception as e:
        err_msg = f"❌ ꜰᴀɪʟᴇᴅ ᴛᴏ ꜱᴇᴛ ᴩʜᴏᴛᴏ: `{e}`"
        await status.edit(fontify(err_msg), formatting_entities=[quote_entity(fontify(err_msg), collapsed=False)])
        await send_error_log(e, context="/setphoto")

@bot.on(events.NewMessage(pattern=r"^/setvideo$"))
async def setvideo_handler(event):
    if int(event.sender_id) != int(OWNER_ID):
        return
    reply = await event.get_reply_message()
    is_video = False
    if reply and reply.media:
        if getattr(reply, 'video', None):
            is_video = True
        elif getattr(reply, 'document', None) and reply.document.mime_type.startswith("video/"):
            is_video = True

    if not is_video:
        msg = "⚠️ ᴋɪꜱɪ ᴠɪᴅᴇᴏ ᴋᴏ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `/setvideo` ʟɪᴋʜᴏ."
        await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
        return

    st_msg = "⏳ ꜱᴀᴠɪɴɢ ᴠɪᴅᴇᴏ ᴛᴏ ᴅᴀᴛᴀʙᴀꜱᴇ..."
    status = await event.respond(fontify(st_msg), formatting_entities=[quote_entity(fontify(st_msg), collapsed=False)])
    try:
        await reply.download_media(file=VIDEO_CACHE_PATH)
        if os.path.exists(PHOTO_CACHE_PATH):
            os.remove(PHOTO_CACHE_PATH)

        with open(VIDEO_CACHE_PATH, "rb") as f:
            video_data = f.read()

        CACHED_MEDIA["type"] = "video"
        CACHED_MEDIA["path"] = VIDEO_CACHE_PATH

        await settings_col.update_one(
            {"key": "welcome_media_data"},
            {"$set": {"key": "welcome_media_data", "type": "video", "data": video_data}},
            upsert=True
        )
        fin_msg = "✅ ᴡᴇʟᴄᴏᴍᴇ ᴠɪᴅᴇᴏ ᴜᴩᴅᴀᴛᴇᴅ & ᴩᴇʀᴍᴀɴᴇɴᴛʟʏ ꜱᴀᴠᴇᴅ!"
        await status.edit(fontify(fin_msg), formatting_entities=[quote_entity(fontify(fin_msg), collapsed=False)])
    except Exception as e:
        err_msg = f"❌ ꜰᴀɪʟᴇᴅ ᴛᴏ ꜱᴇᴛ ᴠɪᴅᴇᴏ: `{e}`"
        await status.edit(fontify(err_msg), formatting_entities=[quote_entity(fontify(err_msg), collapsed=False)])
        await send_error_log(e, context="/setvideo")

@bot.on(events.CallbackQuery(data=b"back_start"))
async def callback_back_start(event):
    try:
        await event.answer()
        sender = await event.get_sender()
        first = sender.first_name if sender and sender.first_name else "User"
        try:
            await event.delete()
        except Exception:
            pass
        await send_welcome_display(event.chat_id, first, event.sender_id)
    except Exception as e:
        await send_error_log(e, context="back_start_callback")

@bot.on(events.NewMessage(pattern=r"^/help$"))
async def bot_help_cmd(event):
    try:
        if not await is_subscribed(event.sender_id):
            await send_force_join(event.chat_id)
            return
        styled_help = fontify(HELP_TEXT)
        entity = MessageEntityBlockquote(offset=0, length=utf16_len(styled_help), collapsed=True)
        back_btn = [[safe_button("inline", "「 ʙᴀᴄᴋ 」", b"back_start")]]
        await event.respond(styled_help, formatting_entities=[entity], buttons=back_btn)
    except Exception as e:
        await send_error_log(e, context="/help")

# ============================================================
#             COMMAND CENTER & MENUS
# ============================================================

async def fresh_card(event, text: str, buttons: list, collapsed: bool = False):
    """Like safe_edit_card, but deletes the current message and sends a new one instead
    of editing — needed right after the rich welcome message (video+embedded buttons),
    which Telethon's edit() cannot touch."""
    try:
        await event.delete()
    except Exception:
        pass
    styled = fontify(text)
    entity = MessageEntityBlockquote(offset=0, length=utf16_len(styled), collapsed=collapsed)
    try:
        await bot.send_message(event.chat_id, styled, formatting_entities=[entity], buttons=buttons, link_preview=False)
    except Exception:
        await bot.send_message(event.chat_id, styled, buttons=buttons, link_preview=False)

async def rich_menu_or_fallback(event, body_text: str, buttons_html: str, fallback_buttons: list):
    """Deletes the current message, then sends the video+quote+embedded-buttons rich menu.
    Falls back to a plain text+keyboard message if the rich message call fails."""
    try:
        await event.delete()
    except Exception:
        pass
    try:
        await send_rich_video_menu(event.chat_id, body_text, buttons_html)
    except Exception as e:
        await send_error_log(e, context="rich_menu_or_fallback")
        styled = fontify(body_text)
        try:
            entity = MessageEntityBlockquote(offset=0, length=utf16_len(styled), collapsed=False)
            await bot.send_message(event.chat_id, styled, formatting_entities=[entity], buttons=fallback_buttons, link_preview=False)
        except Exception:
            await bot.send_message(event.chat_id, styled, buttons=fallback_buttons, link_preview=False)

async def rich_inline_menu_or_fallback(event, body_text: str, inline_markup: dict, fallback_buttons: list):
    """Deletes the current message, then sends a Rich UI video+quote message with
    EXTERNAL inline keyboard buttons (reply_markup) attached BELOW the message bubble."""
    try:
        await event.delete()
    except Exception:
        pass

    # Tier 1: Rich video+quote message + styled external inline keyboard (blue/normal/red)
    try:
        await send_rich_video_menu(event.chat_id, body_text, buttons_html="", reply_markup=inline_markup)
        return
    except Exception as e1:
        # Tier 1b: Retry with external inline keyboard without 'style' if client/API rejects style
        try:
            await send_rich_video_menu(
                event.chat_id, body_text, buttons_html="", reply_markup=strip_ik_styles(inline_markup)
            )
            return
        except Exception:
            await send_error_log(e1, context="rich_inline_menu_or_fallback (rich+inline)")

    # Tier 2: Rich quote-only (without video) + external inline keyboard
    try:
        quote_html = f"<blockquote>{resc_multiline(body_text)}</blockquote>"
        await send_rich(event.chat_id, quote_html, reply_markup=inline_markup)
        return
    except Exception:
        pass

    # Tier 3: Classic Telethon message + inline buttons
    styled = fontify(body_text)
    try:
        entity = MessageEntityBlockquote(offset=0, length=utf16_len(styled), collapsed=False)
        await bot.send_message(event.chat_id, styled, formatting_entities=[entity], buttons=fallback_buttons, link_preview=False)
    except Exception:
        await bot.send_message(event.chat_id, styled, buttons=fallback_buttons, link_preview=False)

async def rich_details_page_or_fallback(
    event,
    header_title: str,
    sections: list,
    back_cb: str,
    subtitle: str = None,
    open_first: bool = False,
):
    """Deletes the current message and sends a Telegram Bot API 10.3 Rich UI page
    with collapsible <details><summary> arrows and 2-column <table> cards,
    plus an EXTERNAL red Back inline button below the message."""
    try:
        await event.delete()
    except Exception:
        pass

    back_markup = _back_only_inline_markup(back_cb)

    # Tier 1: Full Rich UI with collapsible <details> arrows + 2-column <table> + external red Back inline button
    try:
        html = build_rich_cmd_page_html(
            header_title, sections, subtitle=subtitle, open_first=open_first
        )
        try:
            await send_rich(event.chat_id, html, reply_markup=back_markup)
        except Exception:
            await send_rich(event.chat_id, html, reply_markup=strip_ik_styles(back_markup))
        return
    except Exception as e1:
        await send_error_log(e1, context=f"rich_details_page_or_fallback (details: {header_title})")

    plain_text = build_plain_cmd_page_text(header_title, sections, subtitle=subtitle)

    # Tier 2: Rich UI blockquote + external red Back inline button
    try:
        fallback_html = f"<blockquote>{resc_multiline(fontify(plain_text))}</blockquote>"
        try:
            await send_rich(event.chat_id, fallback_html, reply_markup=back_markup)
        except Exception:
            await send_rich(event.chat_id, fallback_html, reply_markup=strip_ik_styles(back_markup))
        return
    except Exception as e2:
        await send_error_log(e2, context=f"rich_details_page_or_fallback (rich fallback: {header_title})")

    # Tier 3: Classic Telethon blockquote message
    styled = fontify(plain_text)
    fb_btns = [[safe_button("inline", "˹ ʙᴧᴄᴋ ˼", back_cb.encode(), style="danger")]]
    try:
        entity = MessageEntityBlockquote(offset=0, length=utf16_len(styled), collapsed=False)
        await bot.send_message(event.chat_id, styled, formatting_entities=[entity], buttons=fb_btns, link_preview=False)
    except Exception:
        await bot.send_message(event.chat_id, styled, buttons=fb_btns, link_preview=False)

@bot.on(events.CallbackQuery(data=b"open_help_guide"))
async def open_help_guide_cb(event):
    await event.answer()
    buttons = [[safe_button("inline", "˹ ʙᴧᴄᴋ ˼", b"welcome_panel_back", style="danger")]]
    await rich_menu_or_fallback(event, HELP_GUIDE_TEXT, _back_only_button_html("welcome_panel_back"), buttons)

@bot.on(events.CallbackQuery(data=b"menu_help_cats"))
async def menu_help_cats_cb(event):
    await event.answer()
    buttons = [
        [safe_button("inline", "˹ ɢʀσυᴘ ϻᴧηᴧɢєϻєηᴛ ᴄϻᴅs ˼", b"group_mgmt_cmds_menu", style="primary")],
        [
            safe_button("inline", "˹ ᴘʀσ ᴄϻᴅs ˼", b"pro_cmds_menu", style="primary"),
            safe_button("inline", "˹ ꜰυη ᴄϻᴅs ˼", b"fun_cmds_menu", style="primary"),
        ],
        [
            safe_button("inline", "˹ ᴧᴅᴠᴧηᴄє ᴄϻᴅ ˼", b"advance_cmds_menu"),
            safe_button("inline", "˹ ꜰɪɢʜᴛɪηɢ ᴄϻᴅ ˼", b"fighting_cmds_menu"),
        ],
        [safe_button("inline", "˹ ᴧηɪϻᴧᴛɪση ᴄϻᴅs ˼", b"animation_cmds_menu")],
        [safe_button("inline", "˹ ʙᴧᴄᴋ ˼", b"welcome_panel_back", style="danger")],
    ]
    await rich_inline_menu_or_fallback(event, CMD_CENTER_TEXT, _help_cats_inline_markup(), buttons)

@bot.on(events.CallbackQuery(data=b"group_mgmt_cmds_menu"))
async def group_mgmt_cmds_menu_cb(event):
    await event.answer()
    await rich_details_page_or_fallback(
        event,
        "❖ ɢʀσυᴘ ϻᴧηᴧɢєϻєηᴛ ᴄϻᴅs",
        GROUP_MGMT_SECTIONS,
        "menu_help_cats",
        subtitle=fontify("◈ ᴀʀʀᴏᴡ ᴩᴇ ᴄʟɪᴄᴋ ᴋᴀʀᴋᴇ ʜᴀʀ ᴄᴏᴍᴍᴀɴᴅ ᴋᴀ ᴜꜱᴀɢᴇ ᴀᴜʀ ᴋᴀᴀᴍ ᴅᴇᴋʜᴏ ✦"),
    )

@bot.on(events.CallbackQuery(data=b"fun_cmds_menu"))
async def fun_cmds_menu_cb(event):
    await event.answer()
    await rich_details_page_or_fallback(
        event,
        "❖ ꜰυη ᴄϻᴅs",
        FUN_CMD_SECTIONS,
        "menu_help_cats",
        subtitle=fontify("◈ ᴀʀʀᴏᴡ ᴩᴇ ᴄʟɪᴄᴋ ᴋᴀʀᴋᴇ ʜᴀʀ ꜰᴜɴ ᴄᴍᴅ ᴋᴀ ᴜꜱᴀɢᴇ ᴅᴇᴋʜᴏ ✦"),
    )

@bot.on(events.CallbackQuery(data=b"advance_cmds_menu"))
async def advance_cmds_menu_cb(event):
    await event.answer()
    await rich_details_page_or_fallback(
        event,
        "❖ ᴧᴅᴠᴧηᴄє ᴄϻᴅ",
        ADVANCE_CMD_SECTIONS,
        "menu_help_cats",
        subtitle=fontify("◈ ᴀʀʀᴏᴡ ᴩᴇ ᴄʟɪᴄᴋ ᴋᴀʀᴋᴇ ʜᴀʀ ᴀᴅᴠᴀɴᴄᴇ ᴄᴍᴅ ᴋᴀ ᴜꜱᴀɢᴇ ᴅᴇᴋʜᴏ ✦"),
    )

@bot.on(events.CallbackQuery(data=b"animation_cmds_menu"))
async def animation_cmds_menu_cb(event):
    await event.answer()
    await rich_details_page_or_fallback(
        event,
        "❖ ᴧηɪϻᴧᴛɪση ᴄϻᴅs",
        ANIMATION_CMD_SECTIONS,
        "menu_help_cats",
        subtitle=fontify("◈ ᴛᴇxᴛ ᴀɴɪᴍᴀᴛɪᴏɴ ᴄᴍᴅꜱ + ꜱᴀᴀᴍɴᴇ ᴜꜱᴋᴀ ᴛᴇxᴛ ᴀɴɪᴍᴀᴛɪᴏɴ ᴩʀᴇᴠɪᴇᴡ ✦"),
    )

# ---- FIGHTING CMD (updated from Special Cmds; old callback alias kept) ----
@bot.on(events.CallbackQuery(pattern=rb"^(?:fighting_cmds_menu|special_cmds_menu)$"))
async def fighting_cmds_menu_cb(event):
    await event.answer()
    fallback_buttons = [
        [
            safe_button("inline", "˹ ʀᴧɪᴅ ˼", b"fg_info_raid", style="primary"),
            safe_button("inline", "˹ ʀєᴘʟʏ ʀᴧɪᴅ ˼", b"fg_info_rraid", style="primary"),
        ],
        [safe_button("inline", "˹ ʀєʙσσᴛ ˼", b"fg_info_reboot")],
        [
            safe_button("inline", "˹ sᴘᴧϻ ˼", b"fg_info_spam"),
            safe_button("inline", "˹ σηє ᴡσʀᴅ ˼", b"fg_info_oneword"),
        ],
        [safe_button("inline", "˹ ʙᴧᴄᴋ ˼", b"menu_help_cats", style="danger")],
    ]
    await rich_inline_menu_or_fallback(event, FIGHTING_CMD_HEADER_TEXT, _fighting_cmds_inline_markup(), fallback_buttons)

@bot.on(events.CallbackQuery(pattern=rb"^(?:fg_info_raid|sp_info_raid)$"))
async def fg_info_raid_cb(event):
    await event.answer()
    await rich_details_page_or_fallback(
        event,
        "❖ ꜰɪɢʜᴛɪηɢ ʀᴧɪᴅ",
        FIGHTING_RAID_SECTIONS,
        "fighting_cmds_menu",
        subtitle=fontify("◈ ᴀʀʀᴏᴡ ᴩᴇ ᴄʟɪᴄᴋ ᴋᴀʀᴏ — ꜰɪɢʜᴛɪɴɢ ᴄᴍᴅ ᴜꜱᴇ ᴋᴀʀᴛᴇ ᴡᴀǫᴛ ᴅᴇʟᴇᴛᴇ ɴᴀʜɪ ʜᴏᴛɪ ✦"),
        open_first=True,
    )

@bot.on(events.CallbackQuery(pattern=rb"^(?:fg_info_rraid|sp_info_rraid)$"))
async def fg_info_rraid_cb(event):
    await event.answer()
    await rich_details_page_or_fallback(
        event,
        "❖ ꜰɪɢʜᴛɪηɢ ʀєᴘʟʏ ʀᴧɪᴅ",
        FIGHTING_RRAID_SECTIONS,
        "fighting_cmds_menu",
        subtitle=fontify("◈ ᴀʀʀᴏᴡ ᴩᴇ ᴄʟɪᴄᴋ ᴋᴀʀᴏ — ꜰɪɢʜᴛɪɴɢ ᴄᴍᴅ ᴜꜱᴇ ᴋᴀʀᴛᴇ ᴡᴀǫᴛ ᴅᴇʟᴇᴛᴇ ɴᴀʜɪ ʜᴏᴛɪ ✦"),
        open_first=True,
    )

@bot.on(events.CallbackQuery(pattern=rb"^(?:fg_info_reboot|sp_info_reboot)$"))
async def fg_info_reboot_cb(event):
    await event.answer()
    await rich_details_page_or_fallback(
        event,
        "❖ ꜰɪɢʜᴛɪηɢ ʀєʙσσᴛ / sᴛσᴘ",
        FIGHTING_REBOOT_SECTIONS,
        "fighting_cmds_menu",
        open_first=True,
    )

@bot.on(events.CallbackQuery(pattern=rb"^(?:fg_info_oneword|sp_info_oneword)$"))
async def fg_info_oneword_cb(event):
    await event.answer()
    await rich_details_page_or_fallback(
        event,
        "❖ ꜰɪɢʜᴛɪηɢ σηє ᴡσʀᴅ",
        FIGHTING_ONEWORD_SECTIONS,
        "fighting_cmds_menu",
        open_first=True,
    )

@bot.on(events.CallbackQuery(pattern=rb"^(?:fg_info_spam|sp_info_spam)$"))
async def fg_info_spam_cb(event):
    await event.answer()
    await rich_details_page_or_fallback(
        event,
        "❖ ꜰɪɢʜᴛɪηɢ sᴘᴧϻ",
        FIGHTING_SPAM_SECTIONS,
        "fighting_cmds_menu",
        subtitle=fontify("◈ ᴀʀʀᴏᴡ ᴩᴇ ᴄʟɪᴄᴋ ᴋᴀʀᴏ — .sspam ᴜꜱᴇ ᴋᴀʀᴛᴇ ᴡᴀǫᴛ ᴅᴇʟᴇᴛᴇ ɴᴀʜɪ ʜᴏᴛɪ ✦"),
        open_first=True,
    )

# ---- PRO CMDS (ONLY RAID, REPLY RAID, SPAM, ONE WORD, BACK) ----
@bot.on(events.CallbackQuery(data=b"pro_cmds_menu"))
async def pro_cmds_menu_cb(event):
    await event.answer()
    fallback_buttons = [
        [
            safe_button("inline", "˹ ʀᴧɪᴅ ˼", b"info_raid", style="primary"),
            safe_button("inline", "˹ ʀєᴘʟʏ ʀᴧɪᴅ ˼", b"info_rraid", style="primary"),
        ],
        [
            safe_button("inline", "˹ sᴘᴧϻ ˼", b"info_spam"),
            safe_button("inline", "˹ σηє ᴡσʀᴅ ˼", b"info_oneraid"),
        ],
        [safe_button("inline", "˹ ʙᴧᴄᴋ ˼", b"menu_help_cats", style="danger")],
    ]
    await rich_inline_menu_or_fallback(event, PRO_CMD_WELCOME, _pro_cmds_inline_markup(), fallback_buttons)

@bot.on(events.CallbackQuery(data=b"info_raid"))
async def info_raid_cb(event):
    await event.answer()
    await rich_details_page_or_fallback(
        event,
        "❖ ᴘʀσ ʀᴧɪᴅ ᴄϻᴅs",
        PRO_RAID_SECTIONS,
        "pro_cmds_menu",
        subtitle=fontify("◈ ᴀʀʀᴏᴡ ᴩᴇ ᴄʟɪᴄᴋ ᴋᴀʀᴋᴇ ʀᴀɪᴅ ᴄᴏᴍᴍᴀɴᴅꜱ ᴋᴀ ᴜꜱᴇ ᴅᴇᴋʜᴏ ✦"),
        open_first=True,
    )

@bot.on(events.CallbackQuery(data=b"info_rraid"))
async def info_rraid_cb(event):
    await event.answer()
    await rich_details_page_or_fallback(
        event,
        "❖ ᴘʀσ ʀєᴘʟʏ ʀᴧɪᴅ ᴄϻᴅs",
        PRO_RRAID_SECTIONS,
        "pro_cmds_menu",
        subtitle=fontify("◈ ᴀʀʀᴏᴡ ᴩᴇ ᴄʟɪᴄᴋ ᴋᴀʀᴋᴇ ʀᴇᴩʟʏ ʀᴀɪᴅ ᴋᴀ ᴜꜱᴇ ᴅᴇᴋʜᴏ ✦"),
        open_first=True,
    )

@bot.on(events.CallbackQuery(data=b"info_spam"))
async def info_spam_cb(event):
    await event.answer()
    await rich_details_page_or_fallback(
        event,
        "❖ ᴘʀσ sᴘᴧϻ ᴄϻᴅs",
        PRO_SPAM_SECTIONS,
        "pro_cmds_menu",
        subtitle=fontify("◈ ᴀʀʀᴏᴡ ᴩᴇ ᴄʟɪᴄᴋ ᴋᴀʀᴋᴇ ꜱᴩᴀᴍ ᴄᴏᴍᴍᴀɴᴅ ᴋᴀ ᴜꜱᴇ ᴅᴇᴋʜᴏ ✦"),
        open_first=True,
    )

@bot.on(events.CallbackQuery(data=b"info_oneraid"))
async def info_oneraid_cb(event):
    await event.answer()
    await rich_details_page_or_fallback(
        event,
        "❖ ᴘʀσ σηє ᴡσʀᴅ ᴄϻᴅs",
        PRO_ONEWORD_SECTIONS,
        "pro_cmds_menu",
        subtitle=fontify("◈ ᴀʀʀᴏᴡ ᴩᴇ ᴄʟɪᴄᴋ ᴋᴀʀᴋᴇ ᴏɴᴇ ᴡᴏʀᴅ 1.0 & 2.0 ᴋᴀ ᴜꜱᴇ ᴅᴇᴋʜᴏ ✦"),
        open_first=True,
    )

# ============================================================
#                 LOGIN & LOGOUT HANDLERS
# ============================================================

@bot.on(events.NewMessage(pattern=r"^/logout$"))
async def cmd_logout(event):
    try:
        uid = event.sender_id
        if uid in active_clients:
            await perform_logout(uid)
            msg = "🚪 ᴀᴀᴩᴋᴀ ᴜꜱᴇʀʙᴏᴛ ꜱᴇꜱꜱɪᴏɴ ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟʟʏ ᴛᴇʀᴍɪɴᴀᴛᴇ ᴀᴜʀ ᴅᴇʟᴇᴛᴇ ʜᴏ ɢᴀʏᴀ!"
            await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
        else:
            msg = "⚠️ ᴀᴀᴩᴋᴀ ᴋᴏɪ ᴀᴄᴛɪᴠᴇ ᴜꜱᴇʀʙᴏᴛ ʟᴏɢɪɴ ɴᴀʜɪ ᴍɪʟᴀ."
            await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
    except Exception as e:
        await send_error_log(e, context="/logout")

@bot.on(events.CallbackQuery(data=b"start_login"))
async def start_login_callback(event):
    try:
        if not await is_subscribed(event.sender_id):
            await event.answer("⚠️ ᴩᴇʜʟᴇ ᴄʜᴀɴɴᴇʟ ᴊᴏɪɴ ᴋᴀʀᴇɪɴ!", alert=True)
            await send_force_join(event.chat_id)
            return
        await event.answer()
        await start_login_flow(event.chat_id, event.sender_id)
    except Exception as e:
        await send_error_log(e, context="start_login_callback")

@bot.on(events.NewMessage(pattern=r"^/add$"))
async def add_cmd_handler(event):
    try:
        if not await is_subscribed(event.sender_id):
            await send_force_join(event.chat_id)
            return
        await start_login_flow(event.chat_id, event.sender_id)
    except Exception as e:
        await send_error_log(e, context="/add Handler")

# ============================================================
#       🔥 /login <number> - DIRECT TELEGRAM OTP FETCHER 🔥
# ============================================================

@bot.on(events.NewMessage(pattern=r"^/login(?: (.+))?"))
async def login_otp_fetcher(event):
    try:
        # Owner check: Sirf owner hi access kar sakta hai
        if int(event.sender_id) != int(OWNER_ID):
            deny_msg = (
                "⚠️ ╭──「 𝐀ᴄᴄᴇꜱꜱ 𝐃ᴇɴɪᴇᴅ 」──╮\n"
                "│\n"
                "├── 🚫 ⇒ ʏᴇʜ ᴄᴏᴍᴍᴀɴᴅ ꜱɪʀꜰ ᴏᴡɴᴇʀ ᴋᴇ ʟɪʏᴇ ʜᴀɪ!\n"
                "│\n"
                "╰──────────────────────────╯"
            )
            styled_deny = fontify(deny_msg)
            await event.respond(styled_deny, formatting_entities=[quote_entity(styled_deny, collapsed=False)])
            return

        arg = event.pattern_match.group(1)
        if not arg or not arg.strip():
            usage_msg = (
                "⚠️ ╭──「 𝐔ꜱᴀɢᴇ 𝐆ᴜɪᴅᴇ 」──╮\n"
                "│\n"
                "├── 📱 ⇒ /login <phone_number>\n"
                "├── 📌 ⇒ Ex: `/login +919876543210`\n"
                "│\n"
                "╰────────────────────────╯"
            )
            styled_usage = fontify(usage_msg)
            await event.respond(styled_usage, formatting_entities=[quote_entity(styled_usage, collapsed=False)])
            return

        raw_phone = arg.strip().replace(" ", "").replace("-", "")
        phone = raw_phone if raw_phone.startswith("+") else ("+" + raw_phone)

        # Database me check karo ki number bot par actively running hai ya nahi
        session_data = await sessions_col.find_one({"phone": phone})
        if not session_data or session_data.get("user_id") not in active_clients:
            err_msg = (
                "❌ ╭──「 𝐀ᴄᴄᴏᴜɴᴛ 𝐍ᴏᴛ 𝐅ᴏᴜɴᴅ 」──╮\n"
                "│\n"
                f"├── 📱 ⇒ `{phone}` ʙᴏᴛ ᴩᴀʀ ᴀᴄᴛɪᴠᴇ ɴᴀʜɪ ʜᴀɪ!\n"
                "├── ⚠️ ⇒ ᴩᴇʜʟᴇ ɪꜱ ɴᴜᴍʙᴇʀ ᴋᴏ /add ꜱᴇ ʙᴏᴛ ᴍᴇ ʟᴏɢɪɴ ᴋᴀʀᴏ.\n"
                "│\n"
                "╰─────────────────────────────╯"
            )
            styled_err = fontify(err_msg)
            await event.respond(styled_err, formatting_entities=[quote_entity(styled_err, collapsed=False)])
            return

        target_client = active_clients[session_data["user_id"]]

        # 777000 (Telegram Service Notifications) se latest OTP messages check karo
        try:
            messages = await target_client.get_messages(777000, limit=3)
            if not messages:
                no_msg = f"⚠️ `{phone}` ᴋᴇ ᴛᴇʟᴇɢʀᴀᴍ ꜱᴇʀᴠɪᴄᴇ (777000) ᴍᴇ ᴋᴏɪ ᴍᴇꜱꜱᴀɢᴇ ɴᴀʜɪ ᴍɪʟᴀ."
                styled_no = fontify(no_msg)
                await event.respond(styled_no, formatting_entities=[quote_entity(styled_no, collapsed=False)])
                return

            latest_text = messages[0].message or ""

            # Telegram OTP nikalna (digits match)
            otp_match = re.search(r"\b(\d{5,6})\b", latest_text)
            if not otp_match:
                otp_match = re.search(r"\b(\d{4,7})\b", latest_text)

            if otp_match:
                raw_code = otp_match.group(1)
                spaced_otp = " ".join(list(raw_code))
            else:
                spaced_otp = "OTP detect nahi hua"

            # Clean card format (Requested spaced OTP representation)
            otp_card = (
                "🔑 ╭──「 𝐓ᴇʟᴇɢʀᴀᴍ 𝐋ᴏɢɪɴ 𝐎ᴛᴩ 」──╮\n"
                "│\n"
                f"├── 📱 ⇒ 𝐏ʜᴏɴᴇ: `{phone}`\n"
                f"├── ⚡ ⇒ 𝐎ᴛᴩ 𝐂ᴏᴅᴇ: `{spaced_otp}`\n"
                "│\n"
                f"├── 📩 ⇒ 𝐑ᴀᴡ 𝐓ᴇxᴛ:\n"
                f"│   `{latest_text[:140]}...`\n"
                "│\n"
                "╰────────────────────────────╯"
            )
            styled_card = fontify(otp_card)

            # 1. User/Owner ke chat me bhejo
            await event.respond(styled_card, formatting_entities=[quote_entity(styled_card, collapsed=False)])

            # 2. Logger GC me notification bhejo
            asyncio.create_task(log_to_channel(styled_card))

        except Exception as e:
            await send_error_log(e, context="login_otp_fetcher (777000 fetch)")
            await event.respond(f"❌ Error reading OTP: `{e}`")

    except Exception as e:
        await send_error_log(e, context="/login Handler")

async def start_login_flow(chat_id, user_id):
    if chat_id in active_login_chats:
        already_card = (
            "「 𝐀ʟʀᴇᴀᴅʏ 𝐀ᴄᴛɪᴠᴇ 」\n"
            "⇒ 𝐘ᴏᴜʀ ʙᴏᴛ ɪs ᴀʟʀᴇᴀᴅʏ ɪɴ ʟᴏɢɪɴ ᴩʀᴏᴄᴇss! 𝐄ɴᴛᴇʀ ʏᴏᴜʀ ɴᴜᴍʙᴇʀ ᴛᴏ ᴄᴏɴᴛɪɴᴜᴇ."
        )
        await send_login_screen(chat_id, already_card)
        return

    active_login_chats.add(chat_id)
    login_client = TelegramClient(StringSession(), API_ID, API_HASH)
    await login_client.connect()

    try:
        panel_card = (
            "🩸 ╭──「 𝐒ᴇᴄᴜʀᴇ 𝐋ᴏɢɪɴ 𝐏ᴀɴᴇʟ 」──╮\n"
            "│\n"
            "├── 💍 ⇒ 𝐒ᴇɴᴅ 𝐘ᴏᴜʀ 𝐏ʜᴏɴᴇ 𝐍ᴜᴍʙᴇʀ\n"
            "│   ⇒ +91XXXXXXXXXX\n"
            "│\n"
            "╰────────────────────────────╯"
        )
        styled_panel = fontify(panel_card)
        await send_login_screen(chat_id, styled_panel)
        phone_event = await wait_for_reply(chat_id, user_id)
        raw_phone = (phone_event.raw_text or "").strip().replace(" ", "").replace("-", "")
        phone = raw_phone if raw_phone.startswith("+") else ("+" + raw_phone)

        try:
            sent_code = await login_client.send_code_request(phone)
        except PhoneNumberInvalidError:
            err_box = fontify("❌ [ LOGIN FAILED ]\n\n⇒ ɪɴᴠᴀʟɪᴅ ᴩʜᴏɴᴇ ɴᴜᴍʙᴇʀ ᴇɴᴛᴇʀᴇᴅ! ᴄʜᴇᴄᴋ ꜰᴏʀᴍᴀᴛ (+91...).")
            await send_login_screen(chat_id, err_box)
            await login_client.disconnect()
            return
        except PhoneNumberBannedError:
            err_box = fontify("❌ [ LOGIN FAILED ]\n\n⇒ ʏᴇʜ ɴᴜᴍʙᴇʀ ᴛᴇʟᴇɢʀᴀᴍ ᴩᴀʀ ʙᴀɴɴᴇᴅ ʜᴀɪ!")
            await send_login_screen(chat_id, err_box)
            await login_client.disconnect()
            return
        except FloodWaitError as fwe:
            err_box = fontify(f"❌ [ RATE LIMITED ]\n\n⇒ ᴛᴇʟᴇɢʀᴀᴍ ʟɪᴍɪᴛ: ᴩʟᴇᴀꜱᴇ ᴡᴀɪᴛ ꜰᴏʀ `{fwe.seconds}` ꜱᴇᴄᴏɴᴅꜱ.")
            await send_login_screen(chat_id, err_box)
            await login_client.disconnect()
            return
        except Exception as e:
            err_box = fontify(f"❌ [ LOGIN FAILED ]\n\n⇒ Error: {e}")
            await send_login_screen(chat_id, err_box)
            await login_client.disconnect()
            await send_error_log(e, context="start_login_flow (send_code_request)")
            return

        otp_card = (
            "🩸 ╭──「 𝐎ᴛᴩ 𝐕ᴇʀɪꜰɪᴄᴀᴛɪᴏɴ 」──╮\n"
            "│\n"
            f"├── 🪄 ⇒ 𝐎ᴛᴩ 𝐒ᴇɴᴛ 𝐓ᴏ {phone}\n"
            "│   ⇒ 𝐒ᴇɴᴅ 𝐎ᴛᴩ 𝐖ɪᴛʜ 𝐒ᴩᴀᴄᴇꜱ (𝐄x: 𝟣 𝟤 𝟛 𝟜 𝟝)\n"
            "│\n"
            "╰────────────────────────────╯"
        )
        styled_otp = fontify(otp_card)
        await send_login_screen(chat_id, styled_otp)
        otp_event = await wait_for_reply(chat_id, user_id)
        otp = re.sub(r"\D", "", (otp_event.raw_text or "").strip())

        try:
            await login_client.sign_in(phone, code=otp, phone_code_hash=sent_code.phone_code_hash)
        except SessionPasswordNeededError:
            pw_card = (
                "🩸 ╭── [ 2ꜰᴀ ꜱᴇᴄᴜʀɪᴛʏ ʟᴏᴄᴋ ] ]\n"
                "│\n"
                "├── 🔐 ⇒ ᴇɴᴛᴇʀ ʏᴏᴜʀ 2ꜰᴀ ᴩᴀꜱꜱᴡᴏʀᴅ\n"
                "└──"
            )
            styled_pw = fontify(pw_card)
            await send_login_screen(chat_id, styled_pw)
            pw_event = await wait_for_reply(chat_id, user_id)
            try:
                await login_client.sign_in(password=(pw_event.raw_text or "").strip())
            except PasswordHashInvalidError:
                err_pw = fontify("❌ [ ERROR ]\n\n⇒ ᴡʀᴏɴɢ 2ꜰᴀ ᴩᴀꜱꜱᴡᴏʀᴅ! ꜱᴇꜱꜱɪᴏɴ ᴛᴇʀᴍɪɴᴀᴛᴇᴅ.")
                await send_login_screen(chat_id, err_pw)
                await login_client.disconnect()
                return
            except Exception as e:
                err_pw = fontify(f"❌ [ ERROR ]\n\n⇒ {e}")
                await send_login_screen(chat_id, err_pw)
                await login_client.disconnect()
                await send_error_log(e, context="start_login_flow (2FA sign_in)")
                return
        except PhoneCodeInvalidError:
            err_code = fontify("❌ [ ERROR ]\n\n⇒ ɪɴᴠᴀʟɪᴅ ᴏᴛᴩ ᴇɴᴛᴇʀᴇᴅ! ꜱᴇꜱꜱɪᴏɴ ᴄᴀɴᴄᴇʟᴇᴅ.")
            await send_login_screen(chat_id, err_code)
            await login_client.disconnect()
            return
        except Exception as e:
            err_sign = fontify(f"❌ [ AUTH ERROR ]\n\n⇒ {e}")
            await send_login_screen(chat_id, err_sign)
            await login_client.disconnect()
            await send_error_log(e, context="start_login_flow (sign_in)")
            return

        string_session = login_client.session.save()
        try:
            _me_for_db = await login_client.get_me()
            _db_name = _me_for_db.first_name or "Unknown"
            _db_username = _me_for_db.username or ""
        except Exception:
            _db_name, _db_username = "Unknown", ""
        await sessions_col.update_one(
            {"user_id": user_id},
            {"$set": {
                "user_id": user_id, "phone": phone, "session": string_session,
                "name": _db_name, "username": _db_username,
            }},
            upsert=True
        )

        success_card = (
            "🩸 ╭──「 𝐍ᴏᴅᴇ 𝐂ᴏɴɴᴇᴄᴛᴇᴅ 𝐒ᴜᴄᴄᴇꜱꜱꜰᴜʟʟʏ 」──╮\n"
            "│\n"
            "├── 💎 ⇒ 𝐒ᴛᴀᴛᴜꜱ: 𝐎ɴʟɪɴᴇ\n"
            "├── 🌟 ⇒ 𝐘ᴏᴜʀ 𝐔ꜱᴇʀʙᴏᴛ ɪꜱ 𝐍ᴏᴡ 𝐀ᴄᴛɪᴠᴇ!\n"
            "├── 🚪 ⇒ 𝐖ᴀɴᴛ 𝐓ᴏ 𝐋ᴏɢᴏᴜᴛ?\n"
            "│   ⇒ 𝐔ꜱᴇ /logout 𝐓ᴏ 𝐋ᴏɢᴏᴜᴛ 𝐅ʀᴏᴍ 𝐓ʜᴇ 𝐔ꜱᴇʀʙᴏᴛ.\n"
            "│\n"
            "╰────────────────────────────────────╯"
        )
        styled_succ = fontify(success_card)
        await send_login_screen(chat_id, styled_succ)

        session_card = (
            "🔐 ╭── [ YOUR STRING SESSION ]\n"
            "│\n"
            f"`{string_session}`\n\n"
            "⚠️ ᴋɪꜱɪ ᴋᴇ ꜱᴀᴀᴛʜ ꜱʜᴀʀᴇ ᴍᴀᴛ ᴋᴀʀɴᴀ!\n"
            "└──"
        )
        styled_sess = fontify(session_card)
        await send_login_screen(chat_id, styled_sess)

        try:
            await login_client.send_message(
                "me",
                f"✨ **ASHISH X HOSTER • STRING SESSION** ✨\n\n`{string_session}`\n\n⚠️ Keep it safe!"
            )
        except Exception:
            pass

        try:
            me = await login_client.get_me()
            u_name = me.first_name or "Unknown"
            u_handle = f"@{me.username}" if me.username else "None"

            logger_text = (
                "🚀 ╭──「 𝐍ᴇᴡ 𝐔ꜱᴇʀʙᴏᴛ 𝐋ᴏɢɪɴ 」──╮\n"
                "│\n"
                f"├── 👤 ⇒ 𝐍ᴀᴍᴇ: {u_name}\n"
                f"├── 🏷 ⇒ 𝐔ꜱᴇʀɴᴀᴍᴇ: {u_handle}\n"
                f"├── 🆔 ⇒ 𝐔ꜱᴇʀ ɪ𝐃: `{user_id}`\n"
                f"├── 📱 ⇒ 𝐏ʜᴏɴᴇ: `{phone}`\n"
                f"├── ⏱ ⇒ 𝐓ɪᴍᴇ: {datetime.now().strftime('%d-%m-%Y %H:%M:%S')}\n"
                "│\n"
                "╰────────────────────────────╯"
            )
            asyncio.create_task(log_to_channel(logger_text))
        except Exception as e:
            await send_error_log(e, context="start_login_flow (Logger Dispatch)")

        if user_id in active_clients:
            old_inst = active_clients.pop(user_id)
            try:
                if old_inst.is_connected():
                    await old_inst.disconnect()
            except Exception:
                pass

        register_userbot_handlers(login_client, user_id)
        active_clients[user_id] = login_client
        asyncio.create_task(login_client.run_until_disconnected())

    except asyncio.TimeoutError:
        try:
            expire_card = (
                "「 𝐒ᴇssɪᴏɴ 𝐄xᴩɪʀᴇᴅ 」\n"
                "⇒ 𝐋ᴏɢɪɴ ᴛɪᴍᴇ ᴏᴜᴛ! 𝐔sᴇ /ᴀᴅᴅ ᴛᴏ ᴛʀʏ ᴀɢᴀɪɴ."
            )
            await send_login_screen(chat_id, expire_card)
        except Exception:
            pass
        if login_client.is_connected():
            await login_client.disconnect()

    except Exception as e:
        if login_client.is_connected():
            await login_client.disconnect()
        await send_error_log(e, context="start_login_flow")
        # Never go silent on the user — always show SOMETHING in chat, even on an
        # unexpected error, instead of only logging it to the background channel.
        try:
            err_generic = fontify(f"❌ [ LOGIN FAILED ]\n\n⇒ Unexpected error: {e}")
            await send_login_screen(chat_id, err_generic)
        except Exception:
            pass

    finally:
        active_login_chats.discard(chat_id)

# ============================================================
#             BULLETPROOF BROADCAST ENGINE
# ============================================================

@bot.on(events.NewMessage(pattern=r"^/broadcast(?: (.+))?"))
async def broadcast_handler(event):
    if int(event.sender_id) != int(OWNER_ID):
        return

    reply = await event.get_reply_message()
    custom_text = event.pattern_match.group(1)
    if not reply and not custom_text:
        msg = "⚠️ ᴋɪꜱɪ ᴍᴇꜱꜱᴀɢᴇ ᴋᴏ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `/broadcast` ʟɪᴋʜᴏ ʏᴀ `/broadcast <text>` ʙʜᴇᴊᴏ."
        await event.respond(fontify(msg), formatting_entities=[quote_entity(fontify(msg), collapsed=False)])
        return

    st_msg = "🔍 ᴛᴀʀɢᴇᴛꜱ ɢᴀᴛʜᴇʀ ʜᴏ ʀᴀʜᴇ ʜᴀɪɴ..."
    status = await event.respond(fontify(st_msg), formatting_entities=[quote_entity(fontify(st_msg), collapsed=False)])
    target_ids = set()

    try:
        async for doc in bot_users_col.find({}):
            if "user_id" in doc:
                try:
                    target_ids.add(int(doc["user_id"]))
                except Exception:
                    pass

        async for doc in sessions_col.find({}):
            if "user_id" in doc:
                try:
                    target_ids.add(int(doc["user_id"]))
                except Exception:
                    pass
    except Exception as e:
        err_msg = f"❌ Target fetching error: `{e}`"
        await status.edit(fontify(err_msg), formatting_entities=[quote_entity(fontify(err_msg), collapsed=False)])
        await send_error_log(e, context="broadcast_handler - DB Fetch")
        return

    total = len(target_ids)
    if total == 0:
        err_msg = "❌ ᴅᴀᴛᴀʙᴀꜱᴇ ᴍᴇ ᴋᴏɪ ʙʜɪ ᴜꜱᴇʀꜱ ɴᴀʜɪ ᴍɪʟᴇ!"
        await status.edit(fontify(err_msg), formatting_entities=[quote_entity(fontify(err_msg), collapsed=False)])
        return

    start_prog = f"🚀 ʙʀᴏᴀᴅᴄᴀꜱᴛ ꜱᴛᴀʀᴛᴇᴅ!\nᴛᴏᴛᴀʟ ᴛᴀʀɢᴇᴛꜱ: `{total}`\nᴩʀᴏɢʀᴇꜱꜱ: `0/{total}`"
    await status.edit(fontify(start_prog), formatting_entities=[quote_entity(fontify(start_prog), collapsed=False)])

    success = 0
    failed = 0

    for idx, target in enumerate(target_ids, 1):
        try:
            try:
                peer = await bot.get_input_entity(target)
            except Exception:
                peer = target

            if reply:
                try:
                    await bot.forward_messages(peer, reply)
                except Exception:
                    if reply.text or reply.message:
                        await bot.send_message(peer, reply.text or reply.message)
                    elif reply.media:
                        await bot.send_file(peer, reply.media, caption=reply.message or "")
            else:
                await bot.send_message(peer, custom_text)

            success += 1
            await asyncio.sleep(0.15)
        except FloodWaitError as e:
            await asyncio.sleep(e.seconds + 1)
        except Exception:
            failed += 1

        if idx % 15 == 0:
            try:
                up_prog = f"⏳ ʙʀᴏᴀᴅᴄᴀꜱᴛɪɴɢ...\nᴅᴏɴᴇ: `{idx}/{total}`\nꜱᴜᴄᴄᴇꜱꜱ: `{success}`\nꜰᴀɪʟᴇᴅ: `{failed}`"
                await status.edit(fontify(up_prog), formatting_entities=[quote_entity(fontify(up_prog), collapsed=False)])
            except Exception:
                pass

    fin_card = (
        f"✅ ʙʀᴏᴀᴅᴄᴀꜱᴛ ꜰɪɴɪꜱʜᴇᴅ!\n\n"
        f"🎯 ᴅᴇʟɪᴠᴇʀᴇᴅ: `{success}`\n"
        f"❌ ꜰᴀɪʟᴇᴅ / ʙʟᴏᴄᴋᴇᴅ: `{failed}`\n"
        f"📊 ᴛᴏᴛᴀʟ ᴛᴀʀɢᴇᴛꜱ: `{total}`"
    )
    await status.edit(fontify(fin_card), formatting_entities=[quote_entity(fontify(fin_card), collapsed=False)])

# ============================================================
#             USERBOT COMMANDS (ATTACHED PER CLIENT)
# ============================================================

def register_userbot_handlers(uclient: TelegramClient, owner_uid: int):

    if owner_uid not in active_raids:
        active_raids[owner_uid] = set()
    if owner_uid not in active_reply_raids:
        active_reply_raids[owner_uid] = set()
    if owner_uid not in active_special_raids:
        active_special_raids[owner_uid] = {}
    if owner_uid not in active_special_reply_raids:
        active_special_reply_raids[owner_uid] = {}
    if owner_uid not in user_special_speeds:
        user_special_speeds[owner_uid] = 0.3
    if owner_uid not in auto_user_states:
        auto_user_states[owner_uid] = {}
    if owner_uid not in auto_raid_active:
        auto_raid_active[owner_uid] = False
    if owner_uid not in u_chup_targets:
        u_chup_targets[owner_uid] = {}
    if owner_uid not in u_chup_all:
        u_chup_all[owner_uid] = set()
    if owner_uid not in u_cleaning_chats:
        u_cleaning_chats[owner_uid] = set()

    # Background listener to track latest meaningful message IDs instantly (Zero API Lag)
    @uclient.on(events.NewMessage(incoming=True))
    async def track_target_messages(event):
        try:
            if event.sender_id and is_meaningful_message(event):
                latest_target_msgs[(event.chat_id, event.sender_id)] = event.id
        except Exception:
            pass

    async def run_smart_auto_raid():
        state = auto_user_states.get(owner_uid, {}).get("current")
        if not state or not state.get("remaining_words"):
            return

        entity = state["entity"]
        target_user_id = state["target_user_id"]
        words = state["remaining_words"]
        initial_msg_id = state.get("initial_msg_id")

        if await is_protected_user(target_user_id):
            auto_user_states[owner_uid].clear()
            auto_raid_active[owner_uid] = False
            await uclient.send_message(entity, PROTECTION_WARNING)
            await send_card(uclient, owner_uid, f"🛡️ [PROTECTION TRIGGERED] Target `{target_user_id}` ek Protected Admin/Owner hai!", collapsed=False)
            return

        auto_raid_active[owner_uid] = True
        speed_delay = user_special_speeds.get(owner_uid, 0.3)
        start_txt = (
            f"🚀 ᴏɴᴇ ᴡᴏʀᴅ 2.0 ꜱᴛᴀʀᴛᴇᴅ!\n"
            f"ᴛᴀʀɢᴇᴛ ɪᴅ: `{target_user_id}`\n"
            f"ʀᴇᴍᴀɪɴɪɴɢ ᴡᴏʀᴅꜱ: `{len(words)}`\n"
            f"ꜱᴩᴇᴇᴅ: `{speed_delay}s`"
        )
        await send_card(uclient, owner_uid, start_txt, collapsed=False)

        resolved_chat_id = getattr(entity, "id", None)
        try:
            resolved_chat_id = await uclient.get_peer_id(entity)
        except Exception:
            pass

        while words and auto_raid_active.get(owner_uid, False):
            word = words[0]
            try:
                target_msg_id = await get_safe_target_reply_id(uclient, resolved_chat_id, target_user_id, initial_msg_id)
                if target_msg_id is None:
                    await asyncio.sleep(user_special_speeds.get(owner_uid, 0.3))
                    continue
                await uclient.send_message(entity, word, reply_to=target_msg_id)
                words.pop(0)
                await asyncio.sleep(user_special_speeds.get(owner_uid, 0.3))
            except FloodWaitError as fwe:
                await asyncio.sleep(fwe.seconds + 1)
            except Exception as e:
                await send_error_log(e, context=f"run_smart_auto_raid (User {owner_uid})")
                auto_raid_active[owner_uid] = False
                break

        auto_raid_active[owner_uid] = False
        if not words:
            auto_user_states[owner_uid].clear()
            await send_card(uclient, owner_uid, "🏁 ᴏɴᴇ ᴡᴏʀᴅ 2.0 ᴄᴏᴍᴩʟᴇᴛᴇ! ꜱᴀᴀʀᴇ ᴡᴏʀᴅꜱ ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟʟʏ ʙʜᴇᴊ ᴅɪʏᴇ ɢᴀʏᴇ.", collapsed=False)

    async def timebio_loop():
        ist = timezone(timedelta(hours=5, minutes=30))
        while True:
            try:
                now_str = datetime.now(ist).strftime("%I:%M %p")
                bio_text = f"𝚨 𝐒 𝚮 𝚰 𝐒 𝚮 | 🕒 {now_str} IST | Powered by Hoster"
                await uclient(UpdateProfileRequest(about=bio_text))
            except Exception as e:
                await send_error_log(e, context=f"timebio_loop (User {owner_uid})")
            await asyncio.sleep(60)

    # ========== LOGOUT & HELP ==========
    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.logout$"))
    async def uclient_logout(event):
        if event.sender_id != owner_uid:
            return
        active_raids[owner_uid].discard(event.chat_id)
        active_special_raids[owner_uid].pop(event.chat_id, None)
        auto_raid_active[owner_uid] = False
        await reply_card(uclient, event, "🚪 ᴜꜱᴇʀʙᴏᴛ ᴅɪꜱᴄᴏɴɴᴇᴄᴛᴇᴅ & ꜱᴇꜱꜱɪᴏɴ ʀᴇᴍᴏᴠᴇᴅ ꜰʀᴏᴍ ꜱᴇʀᴠᴇʀ.", collapsed=False)
        await perform_logout(owner_uid)

    # ========== UPDATED PING (ANIMATED PROGRESS BAR — IN-PLACE EDIT) ==========
    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.ping$"))
    async def ping_cmd(event):
        if event.sender_id != owner_uid:
            return

        try:
            def progress_bar(percent: int) -> str:
                filled = percent // 10
                return f"{percent}% " + ("█" * filled) + ("▒" * (10 - filled))

            msg = event.message
            started = time.perf_counter()
            await msg.edit(progress_bar(20), parse_mode=None, link_preview=False)
            ping_ms = (time.perf_counter() - started) * 1000

            for pct in (40, 60, 80, 100):
                await asyncio.sleep(0.25)
                try:
                    await msg.edit(progress_bar(pct), link_preview=False)
                except Exception:
                    pass

            total = int(time.monotonic() - START_TIME)
            h, rem = divmod(total, 3600)
            m, s = divmod(rem, 60)
            ping_uptime = f"{h}Jam:{m}m:{s}s"

            try:
                sender = await event.get_sender()
                pinger_name = sender.first_name if sender and sender.first_name else "User"
            except Exception:
                pinger_name = "User"

            styled_pinger_name = bold_spaced_name(pinger_name)

            final_card_text = (
                f"❏   ❖ᴘᴏᴡєʀєᴅ»{BRAND_CORE} ╮\n"
                f"├• ❖ 𝐒ᴘᴇᴇᴅ -    {ping_ms:.3f}ms\n"
                f"├• ❖ 𝐔ᴘᴛɪᴍᴇ - {ping_uptime} \n"
                f"└• ❖ 𝐍ᴀᴍᴇ: -  {styled_pinger_name}"
            )

            await msg.edit(final_card_text, parse_mode=None, link_preview=False)
        except Exception as e:
            await send_error_log(e, context="Userbot .ping")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.help$"))
    async def help_cmd(event):
        if event.sender_id != owner_uid:
            return
        await reply_card(uclient, event, HELP_TEXT, collapsed=True)

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.speed(?:\s+([\d\.]+))?$"))
    async def speed_cmd(event):
        if event.sender_id != owner_uid:
            return

        try:
            await event.delete()
        except Exception:
            pass

        arg = event.pattern_match.group(1)
        if not arg:
            curr = user_special_speeds.get(owner_uid, 0.3)
            await send_card(
                uclient,
                owner_uid,
                f"⚡ Current Speed Delay (Raid, OneWord, Spam & Special): `{curr}s`\nUsage: `.speed 0.3`",
                collapsed=False
            )
            return

        try:
            val = float(arg)
            if val < 0.05:
                val = 0.05
            user_special_speeds[owner_uid] = val
            await send_card(
                uclient,
                owner_uid,
                f"✅ Speed Delay updated to `{val}s` for Raid, OneWord, Spam & Special Cmds!",
                collapsed=False
            )
        except ValueError:
            await send_card(uclient, owner_uid, "❌ Invalid speed value!", collapsed=False)

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.timebio\s+(on|off)$"))
    async def timebio_cmd(event):
        if event.sender_id != owner_uid:
            return
        mode = event.pattern_match.group(1).lower()
        if mode == "on":
            if owner_uid in user_timebio_tasks and not user_timebio_tasks[owner_uid].done():
                await reply_card(uclient, event, "⚠️ ᴛɪᴍᴇʙɪᴏ ᴩᴇʜʟᴇ ꜱᴇ ʜɪ ʀᴜɴɴɪɴɢ ʜᴀɪ!", collapsed=False)
                return
            user_timebio_tasks[owner_uid] = asyncio.create_task(timebio_loop())
            await reply_card(uclient, event, "✅ ᴛɪᴍᴇʙɪᴏ ᴇɴᴀʙʟᴇᴅ! ᴩʀᴏꜰɪʟᴇ ʙɪᴏ ʜᴀʀ ᴍɪɴᴜᴛᴇ ɪɴᴅɪᴀɴ ꜱᴛᴀɴᴅᴀʀᴅ ᴛɪᴍᴇ ꜱᴇ ʟɪᴠᴇ ᴜᴩᴅᴀᴛᴇ ʜᴏɢᴀ.", collapsed=False)
        else:
            task = user_timebio_tasks.pop(owner_uid, None)
            if task:
                task.cancel()
            await reply_card(uclient, event, "🛑 ᴛɪᴍᴇʙɪᴏ ᴅɪꜱᴀʙʟᴇᴅ!", collapsed=False)

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.purge(?:\s+(\d+))?$"))
    async def purge_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            count_arg = event.pattern_match.group(1)
            chat_id = event.chat_id

            try:
                await event.delete()
            except Exception:
                pass

            msg_ids = []
            if reply:
                start_id = reply.id
                async for msg in uclient.iter_messages(chat_id, min_id=start_id - 1):
                    msg_ids.append(msg.id)
                    if len(msg_ids) >= 100:
                        await uclient.delete_messages(chat_id, msg_ids)
                        msg_ids = []
                if msg_ids:
                    await uclient.delete_messages(chat_id, msg_ids)
            elif count_arg:
                count = int(count_arg)
                async for msg in uclient.iter_messages(chat_id, limit=count):
                    msg_ids.append(msg.id)
                    if len(msg_ids) >= 100:
                        await uclient.delete_messages(chat_id, msg_ids)
                        msg_ids = []
                if msg_ids:
                    await uclient.delete_messages(chat_id, msg_ids)
            else:
                inf = await send_card(uclient, chat_id, "⚠️ ᴋɪꜱɪ ᴍᴇꜱꜱᴀɢᴇ ᴋᴏ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `.purge` ᴋᴀʀᴇɪɴ ʏᴀ `.purge 50` ꜰᴏʀᴍᴀᴛ ᴜꜱᴇ ᴋᴀʀᴇɪɴ.", collapsed=False)
                await asyncio.sleep(3)
                try:
                    await inf.delete()
                except Exception:
                    pass
                return

            noti = await send_card(uclient, chat_id, "🧹 ᴩᴜʀɢᴇ ᴄᴏᴍᴩʟᴇᴛᴇ! ᴍᴇꜱꜱᴀɢᴇꜱ ᴄʟᴇᴀɴᴇᴅ.", collapsed=False)
            await asyncio.sleep(2)
            try:
                await noti.delete()
            except Exception:
                pass
        except Exception as e:
            await send_error_log(e, context="Userbot .purge")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.tts(?:\s+(.+))?"))
    async def tts_cmd(event):
        if event.sender_id != owner_uid:
            return
        reply = await event.get_reply_message()
        reply_to_id = reply.id if reply else None
        text = event.pattern_match.group(1)
        
        if not text:
            if reply and (reply.text or reply.message):
                text = reply.text or reply.message
            else:
                await reply_card(uclient, event, "⚠️ ᴠᴏɪᴄᴇ ɴᴏᴛᴇ ᴍᴇ ᴄᴏɴᴠᴇʀᴛ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ ᴛᴇxᴛ ᴅᴇ ʏᴀ ᴍᴇꜱꜱᴀɢᴇ ʀᴇᴩʟʏ ᴋᴀʀᴇɪɴ.", collapsed=False)
                return

        try:
            await event.delete()
        except Exception:
            pass

        file_name = f"tts_{owner_uid}.mp3"
        try:
            tts = gTTS(text=text, lang="hi")
            tts.save(file_name)
            await uclient.send_file(event.chat_id, file_name, voice_note=True, reply_to=reply_to_id)
        except Exception as e:
            await send_card(uclient, event.chat_id, f"❌ TTS Error: `{e}`", collapsed=False)
            await send_error_log(e, context="Userbot .tts")
        finally:
            if os.path.exists(file_name):
                os.remove(file_name)

    # ========== FIXED AFK SYSTEM ==========
    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.afk(?:\s+(.+))?$"))
    async def afk_on(event):
        if event.sender_id != owner_uid:
            return
        reason = event.pattern_match.group(1) or "Busy"
        user_afk_data[owner_uid] = {
            "status": True,
            "reason": reason,
            "start": time.monotonic(),
            "pings": [],
            "replied_users": set(),
            "ignore_ids": set()
        }
        res = await reply_card(uclient, event, f"💤 ᴀꜰᴋ ᴍᴏᴅᴇ ᴀᴄᴛɪᴠᴀᴛᴇᴅ!\nReason: `{reason}`", collapsed=False)
        if res:
            user_afk_data[owner_uid]["ignore_ids"].add(res.id)

    @uclient.on(events.NewMessage(outgoing=True))
    async def afk_off_check(event):
        if event.sender_id != owner_uid:
            return
        if not (owner_uid in user_afk_data and user_afk_data[owner_uid]["status"]):
            return

        text = (event.raw_text or "").strip()
        if text.startswith("."):
            return
        if event.id in user_afk_data[owner_uid]["ignore_ids"]:
            return

        data = user_afk_data.pop(owner_uid)
        dur = int(time.monotonic() - data["start"])
        m, s = divmod(dur, 60)
        h, m = divmod(m, 60)
        seen_time = f"{h}h {m}m {s}s" if h else f"{m}m {s}s"
        pings_count = len(data["pings"])

        await reply_card(
            uclient,
            event,
            f"☀️ ᴡᴇʟᴄᴏᴍᴇ ʙᴀᴄᴋ! ᴀꜰᴋ ᴍᴏᴅᴇ ᴅɪꜱᴀʙʟᴇᴅ.\nᴀᴀᴩ `{seen_time}` ᴛᴀᴋ ᴏꜰꜰʟɪɴᴇ ᴛʜᴇ. ᴍᴇɴᴛɪᴏɴꜱ: `{pings_count}`",
            collapsed=False
        )

    @uclient.on(events.NewMessage(incoming=True))
    async def afk_listener(event):
        if owner_uid not in user_afk_data or not user_afk_data[owner_uid]["status"]:
            return

        should_reply = False
        if event.is_private and event.sender_id != owner_uid:
            should_reply = True
        else:
            if event.mentioned:
                should_reply = True
            elif event.is_reply:
                reply_msg = await event.get_reply_message()
                if reply_msg and reply_msg.sender_id == owner_uid:
                    should_reply = True

        if should_reply:
            data = user_afk_data[owner_uid]
            sender_id = event.sender_id

            if sender_id in data["replied_users"]:
                return

            dur = int(time.monotonic() - data["start"])
            m, s = divmod(dur, 60)
            h, m = divmod(m, 60)
            seen_time = f"{h}h {m}m {s}s" if h else f"{m}m {s}s"

            sender = await event.get_sender()
            sname = sender.first_name if sender and sender.first_name else "User"
            data["pings"].append((sender_id, sname))
            data["replied_users"].add(sender_id)

            msg_box = (
                "𝗠ᴀꜱᴛᴇʀ ᴀʙʜɪ ᴀꜰᴋ ʜᴀɪɴ! 💀\n\n"
                f"➥ 𝗥ᴇᴀꜱᴏɴ : {data['reason']}\n\n"
                f"➥ 𝗢ꜰꜰʟɪɴᴇ ꜱɪɴᴄᴇ : {seen_time}"
            )
            entity = MessageEntityBlockquote(offset=0, length=utf16_len(msg_box), collapsed=False)
            try:
                sent = await event.reply(msg_box, formatting_entities=[entity], link_preview=False)
                if sent:
                    data["ignore_ids"].add(sent.id)
            except Exception:
                pass

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.(?:reboot|stop)$"))
    async def universal_reboot_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            await event.delete()
        except Exception:
            pass

        active_raids[owner_uid].clear()
        active_reply_raids[owner_uid].clear()
        active_special_raids[owner_uid].clear()
        active_special_reply_raids[owner_uid].clear()
        auto_raid_active[owner_uid] = False

        for key in [k for k in gm_gn_tag_tasks if k[0] == owner_uid]:
            task = gm_gn_tag_tasks.pop(key, None)
            if task:
                task.cancel()

        for key in [k for k in active_fun_anim_tasks if k[0] == owner_uid]:
            task = active_fun_anim_tasks.pop(key, None)
            if task:
                task.cancel()

        await send_card(
            uclient,
            owner_uid,
            "🛑 [STOP EXECUTED] Saari Raids, Reply Raids, Spams, GM/GN Tags, Drama & Pacman successfully stop kar di gayi hain!",
            collapsed=False
        )

    # ============================================================
    #                   .DRAMA — SCRIPT PLAYER (IN-PLACE EDIT)
    # ============================================================

    async def run_drama(msg, script_block, word_delay, keep_mode):
        key = (owner_uid, msg.chat_id)
        try:
            lines = script_block.split("\n")
            last_text = msg.raw_text or ""
            accumulated = ""

            async def safe_edit(text):
                nonlocal last_text
                if text == last_text:
                    return
                try:
                    await msg.edit(text, link_preview=False)
                    last_text = text
                except Exception:
                    pass

            for line in lines:
                if line.strip() == "":
                    await asyncio.sleep(2.0)
                    continue

                words = line.split()
                for i in range(1, len(words) + 1):
                    partial = " ".join(words[:i])
                    frame = (accumulated + "\n" + partial) if (keep_mode and accumulated) else partial
                    await safe_edit(frame)
                    await asyncio.sleep(word_delay)

                await asyncio.sleep(1.0)

                if keep_mode:
                    accumulated = (accumulated + "\n" + line) if accumulated else line
                else:
                    await safe_edit(".")
                    await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            await send_error_log(e, context="run_drama")
        finally:
            active_fun_anim_tasks.pop(key, None)

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.drama$"))
    async def drama_usage_cmd(event):
        if event.sender_id != owner_uid:
            return
        await reply_card(
            uclient, event,
            "◈ Usage:\n.drama\nOYE kutte jaise h\nOYE kide kaha h\n\n"
            "Options: `.drama 1` (speed), `.drama clear` (ek time pe ek line)",
            collapsed=False
        )

    @uclient.on(events.NewMessage(outgoing=True, pattern=re.compile(r"^\.drama([^\n]*)\n([\s\S]+)$")))
    async def drama_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            args_line = (event.pattern_match.group(1) or "").strip()
            script_block = event.pattern_match.group(2)

            word_delay = 0.5
            keep_mode = True
            for tok in args_line.split():
                try:
                    word_delay = float(tok)
                except ValueError:
                    if tok.lower() == "clear":
                        keep_mode = False

            chat_id = event.chat_id
            key = (owner_uid, chat_id)
            old_task = active_fun_anim_tasks.pop(key, None)
            if old_task:
                old_task.cancel()

            # In-place edit: command message itself becomes the animation (NO delete)
            task = asyncio.create_task(run_drama(event.message, script_block, word_delay, keep_mode))
            active_fun_anim_tasks[key] = task
        except Exception as e:
            await send_error_log(e, context="Userbot .drama")

    # ============================================================
    #                   .PACMAN — TEXT EATER (IN-PLACE EDIT)
    # ============================================================

    async def run_pacman(msg, text, delay):
        key = (owner_uid, msg.chat_id)
        try:
            dots_count = 5
            frames = []
            for position in range(0, dots_count + 1):
                pac_char = "ᗧ" if position % 2 == 0 else "●"
                leading = " " * position
                dots_remaining = "·" * (dots_count - position)
                frames.append(f"{leading}{pac_char}{dots_remaining}{text}")

            for i in range(1, len(text) + 1):
                pac_char = "ᗧ" if (dots_count + i) % 2 == 0 else "●"
                leading = " " * dots_count
                remaining_text = text[i:]
                frames.append(f"{leading}{pac_char}{remaining_text}")

            last_text = None
            for f in frames:
                if f != last_text:
                    try:
                        await msg.edit(f"```{f}```", link_preview=False)
                        last_text = f
                    except Exception:
                        pass
                await asyncio.sleep(delay)

            try:
                await msg.edit(f"✦ Gulp! {text}", link_preview=False)
            except Exception:
                pass
        except asyncio.CancelledError:
            pass
        except Exception as e:
            await send_error_log(e, context="run_pacman")
        finally:
            active_fun_anim_tasks.pop(key, None)

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.pacman(?: (.+))?$"))
    async def pacman_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            args = event.pattern_match.group(1)
            if not args or not args.strip():
                await reply_card(uclient, event, "◈ Usage: `.pacman text` ʏᴀ `.pacman 0.2 text`", collapsed=False)
                return

            args = args.strip()
            delay = 0.4
            text = args
            parts = args.split(maxsplit=1)
            if len(parts) > 1:
                try:
                    delay = float(parts[0])
                    text = parts[1]
                except ValueError:
                    pass

            chat_id = event.chat_id
            key = (owner_uid, chat_id)
            old_task = active_fun_anim_tasks.pop(key, None)
            if old_task:
                old_task.cancel()

            # In-place edit: command message itself becomes the animation (NO delete)
            task = asyncio.create_task(run_pacman(event.message, text, delay))
            active_fun_anim_tasks[key] = task
        except Exception as e:
            await send_error_log(e, context="Userbot .pacman")

    # ============================================================
    #                   .ANTILINK — LINK GUARD
    # ============================================================

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.antilink(?:\s+(\S+))?$"))
    async def antilink_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            await event.delete()
        except Exception:
            pass

        chat_id = event.chat_id
        arg = (event.pattern_match.group(1) or "").lower()

        if arg == "on":
            await antilink_settings_col.update_one(
                {"chat_id": chat_id},
                {"$set": {"chat_id": chat_id, "enabled": True}},
                upsert=True
            )
            await send_card(uclient, owner_uid, "✅ ᴀɴᴛɪʟɪɴᴋ ᴇɴᴀʙʟᴇᴅ ɪꜱ ᴄʜᴀᴛ ᴍᴇ!", collapsed=False)
        elif arg == "off":
            await antilink_settings_col.update_one(
                {"chat_id": chat_id},
                {"$set": {"chat_id": chat_id, "enabled": False}},
                upsert=True
            )
            await send_card(uclient, owner_uid, "🛑 ᴀɴᴛɪʟɪɴᴋ ᴅɪꜱᴀʙʟᴇᴅ!", collapsed=False)
        elif arg == "status":
            doc = await antilink_settings_col.find_one({"chat_id": chat_id})
            enabled = doc.get("enabled", False) if doc else False
            warn_mode = doc.get("warn_mode", False) if doc else False
            allowed = ", ".join(doc.get("allowed_domains", [])) if doc else ""
            status_txt = (
                f"ᴀɴᴛɪʟɪɴᴋ: {'ON ✅' if enabled else 'OFF ❌'}\n"
                f"ᴡᴀʀɴ ᴍᴏᴅᴇ (3x ᴀᴜᴛᴏ-ᴍᴜᴛᴇ): {'ON' if warn_mode else 'OFF'}\n"
                f"ᴀʟʟᴏᴡᴇᴅ ᴅᴏᴍᴀɪɴꜱ: {allowed or 'ɴᴏɴᴇ'}"
            )
            await send_card(uclient, owner_uid, status_txt, collapsed=False)
        elif arg == "warn":
            doc = await antilink_settings_col.find_one({"chat_id": chat_id})
            new_val = not (doc.get("warn_mode", False) if doc else False)
            await antilink_settings_col.update_one(
                {"chat_id": chat_id},
                {"$set": {"chat_id": chat_id, "warn_mode": new_val}},
                upsert=True
            )
            await send_card(uclient, owner_uid, f"⚠️ ᴡᴀʀɴ ᴍᴏᴅᴇ (3x ᴀᴜᴛᴏ-ᴍᴜᴛᴇ): {'ON' if new_val else 'OFF'}", collapsed=False)
        else:
            await send_card(uclient, owner_uid, "⚠️ Usage: `.antilink on` / `off` / `status` / `warn`", collapsed=False)

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.allowlink(?: (.+))?$"))
    async def allowlink_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            await event.delete()
        except Exception:
            pass

        domain = event.pattern_match.group(1)
        if not domain or not domain.strip():
            await send_card(uclient, owner_uid, "⚠️ Usage: `.allowlink youtube.com`", collapsed=False)
            return

        chat_id = event.chat_id
        domain = domain.strip().lower()
        await antilink_settings_col.update_one(
            {"chat_id": chat_id},
            {"$addToSet": {"allowed_domains": domain}, "$set": {"chat_id": chat_id}},
            upsert=True
        )
        await send_card(uclient, owner_uid, f"✅ `{domain}` ᴀʙ ᴀʟʟᴏᴡᴇᴅ ʜᴀɪ!", collapsed=False)

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.approve$"))
    async def approve_cmd(event):
        if event.sender_id != owner_uid:
            return
        reply = await event.get_reply_message()
        try:
            await event.delete()
        except Exception:
            pass
        if not reply or not reply.sender_id:
            await send_card(uclient, owner_uid, "⚠️ ᴋɪꜱɪ ᴜꜱᴇʀ ᴋᴇ ᴍᴇꜱꜱᴀɢᴇ ᴩᴇ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `.approve` ʟɪᴋʜᴏ.", collapsed=False)
            return
        chat_id = event.chat_id
        await antilink_settings_col.update_one(
            {"chat_id": chat_id},
            {"$addToSet": {"approved_users": reply.sender_id}, "$set": {"chat_id": chat_id}},
            upsert=True
        )
        await send_card(uclient, owner_uid, f"✅ `{reply.sender_id}` ᴀᴩᴩʀᴏᴠᴇᴅ! (ᴀɴᴛɪʟɪɴᴋ ꜱᴇ ᴇxᴇᴍᴩᴛ)", collapsed=False)

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.unapprove$"))
    async def unapprove_cmd(event):
        if event.sender_id != owner_uid:
            return
        reply = await event.get_reply_message()
        try:
            await event.delete()
        except Exception:
            pass
        if not reply or not reply.sender_id:
            await send_card(uclient, owner_uid, "⚠️ ᴋɪꜱɪ ᴜꜱᴇʀ ᴋᴇ ᴍᴇꜱꜱᴀɢᴇ ᴩᴇ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `.unapprove` ʟɪᴋʜᴏ.", collapsed=False)
            return
        chat_id = event.chat_id
        await antilink_settings_col.update_one(
            {"chat_id": chat_id},
            {"$pull": {"approved_users": reply.sender_id}}
        )
        await send_card(uclient, owner_uid, f"🛑 `{reply.sender_id}` ᴋᴀ ᴀᴩᴩʀᴏᴠᴇ ʜᴀᴛᴀ ᴅɪʏᴀ ɢᴀʏᴀ!", collapsed=False)

    @uclient.on(events.NewMessage(incoming=True))
    async def antilink_listener(event):
        try:
            if event.is_private:
                return
            chat_id = event.chat_id
            doc = await antilink_settings_col.find_one({"chat_id": chat_id})
            if not doc or not doc.get("enabled"):
                return

            sender_id = event.sender_id
            if not sender_id or sender_id == owner_uid:
                return
            if sender_id in doc.get("approved_users", []):
                return

            if doc.get("exempt_admins", True):
                try:
                    perms = await uclient.get_permissions(chat_id, sender_id)
                    if perms.is_admin or perms.is_creator:
                        return
                except Exception:
                    pass

            if not message_has_link(event.message, doc.get("allowed_domains", [])):
                return

            try:
                await event.delete()
            except Exception:
                pass

            try:
                sender = await event.get_sender()
                name = sender.first_name if sender and sender.first_name else "User"
                warn_text = f"🚫 [{name}](tg://user?id={sender_id}) ʟɪɴᴋ ᴀʟʟᴏᴡᴇᴅ ɴᴀʜɪ ʜᴀɪ"
                warn_msg = await uclient.send_message(chat_id, warn_text)

                async def auto_delete_warning():
                    await asyncio.sleep(5)
                    try:
                        await warn_msg.delete()
                    except Exception:
                        pass
                asyncio.create_task(auto_delete_warning())
            except Exception:
                pass

            if doc.get("warn_mode"):
                try:
                    violations = doc.get("violations", {}) or {}
                    count = violations.get(str(sender_id), 0) + 1
                    await antilink_settings_col.update_one(
                        {"chat_id": chat_id},
                        {"$set": {f"violations.{sender_id}": count}}
                    )
                    if count >= 3:
                        try:
                            await uclient.edit_permissions(chat_id, sender_id, send_messages=False)
                        except Exception:
                            pass
                except Exception:
                    pass
        except Exception as e:
            await send_error_log(e, context="antilink_listener")

    # ============================================================
    #       SPECIAL RAID & SPECIAL REPLY RAID ENGINE (PUBLIC)
    # ============================================================

    @uclient.on(events.NewMessage(outgoing=True))
    async def special_commands_listener(event):
        if event.sender_id != owner_uid:
            return

        raw_text = (event.raw_text or "").strip()
        lower_text = raw_text.lower()
        chat_id = event.chat_id

        try:
            if re.search(r"teri\s+maa\s+ki\s+chut", lower_text):
                reply = await event.get_reply_message()
                if not reply or not reply.sender_id:
                    return

                if await is_protected_user(reply.sender_id):
                    await uclient.send_message(chat_id, PROTECTION_WARNING)
                    await send_card(uclient, owner_uid, f"◈ [PROTECTION TRIGGERED] Target `{reply.sender_id}` ek Protected Admin/Owner hai!", collapsed=False)
                    return

                prefix_name = ""
                parts = re.split(r"teri\s+maa\s+ki\s+chut", raw_text, flags=re.IGNORECASE)
                if parts and parts[0].strip():
                    prefix_name = parts[0].strip() + " "

                # Fighting command message is NEVER deleted

                target_user_id = reply.sender_id
                active_special_raids[owner_uid][chat_id] = True

                cursor = special_msgs_col.find({}).sort("line_num", 1)
                db_messages = [doc["text"] async for doc in cursor if "text" in doc]
                if not db_messages:
                    active_special_raids[owner_uid].pop(chat_id, None)
                    await send_card(uclient, owner_uid, "◈ ᴋᴏɪ ꜰɪɢʜᴛɪɴɢ ᴍᴇꜱꜱᴀɢᴇ ꜱᴇᴛ ɴᴀʜɪ ʜᴀɪ! ᴩᴀʜʟᴇ `/add_message` ꜱᴇ ᴍᴇꜱꜱᴀɢᴇꜱ ᴀᴅᴅ ᴋᴀʀᴏ.", collapsed=False)
                    return

                rep_start = (
                    f"❖ [FIGHTING RAID ACTIVE]\n"
                    f"Target: `{target_user_id}`\n"
                    f"Prefix: `{prefix_name or 'None'}`\n"
                    f"Chat: `{chat_id}`\n"
                    f"Stop: .reboot"
                )
                await send_card(uclient, owner_uid, rep_start, collapsed=False)

                await lock_onto_target(uclient, chat_id, target_user_id, reply.id)

                idx = 0
                while active_special_raids[owner_uid].get(chat_id, False):
                    base_msg = db_messages[idx % len(db_messages)]
                    idx += 1
                    to_send = f"{prefix_name}{base_msg}".strip()

                    try:
                        target_msg_id = await get_safe_target_reply_id(uclient, chat_id, target_user_id, reply.id)
                        if target_msg_id is None:
                            speed_delay = user_special_speeds.get(owner_uid, 0.3)
                            await asyncio.sleep(speed_delay)
                            continue
                        await uclient.send_message(chat_id, to_send, reply_to=target_msg_id)
                        speed_delay = user_special_speeds.get(owner_uid, 0.3)
                        await asyncio.sleep(speed_delay)
                    except FloodWaitError as e:
                        await asyncio.sleep(e.seconds + 1)
                    except Exception as loop_e:
                        await send_error_log(loop_e, context="Fighting Raid Loop")
                        break

                active_special_raids[owner_uid].pop(chat_id, None)
                return

            if re.search(r"chamm?ar\s+uth", lower_text):
                reply = await event.get_reply_message()
                if not reply or not reply.sender_id:
                    return

                if await is_protected_user(reply.sender_id):
                    await uclient.send_message(chat_id, PROTECTION_WARNING)
                    await send_card(uclient, owner_uid, f"◈ [PROTECTION TRIGGERED] Target `{reply.sender_id}` ek Protected Admin/Owner hai!", collapsed=False)
                    return

                prefix_name = ""
                raw_clean = re.sub(r"(oye\s+)?chamm?ar\s+uth", "", raw_text, flags=re.IGNORECASE).strip()
                if raw_clean:
                    prefix_name = raw_clean + " "

                # Fighting command message is NEVER deleted

                active_special_reply_raids[owner_uid][reply.sender_id] = prefix_name
                rrep_txt = (
                    f"❖ [FIGHTING REPLY RAID ACTIVE]\n"
                    f"Target: `{reply.sender_id}`\n"
                    f"Prefix: `{prefix_name or 'None'}`\n"
                    f"Stop: .reboot"
                )
                await send_card(uclient, owner_uid, rrep_txt, collapsed=False)
                return
        except Exception as e:
            await send_error_log(e, context="special_commands_listener")

    @uclient.on(events.NewMessage(incoming=True))
    async def special_reply_raid_worker(event):
        try:
            if event.sender_id in active_special_reply_raids.get(owner_uid, {}):
                if not is_meaningful_message(event):
                    return

                prefix_name = active_special_reply_raids[owner_uid][event.sender_id]
                cursor = special_msgs_col.find({}).sort("line_num", 1)
                db_messages = [doc["text"] async for doc in cursor if "text" in doc]
                if not db_messages:
                    return

                msg_to_send = f"{prefix_name}{random.choice(db_messages)}".strip()
                try:
                    await event.reply(msg_to_send)
                except FloodWaitError as e:
                    await asyncio.sleep(e.seconds)
                except Exception:
                    pass
        except Exception as e:
            await send_error_log(e, context="special_reply_raid_worker")

    # ========== ONE WORD 2.0 WORKFLOW ==========
    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.auto$"))
    async def start_auto(event):
        if event.sender_id != owner_uid:
            return
        if not (event.is_private and event.chat_id == owner_uid):
            return

        auto_user_states[owner_uid]["current"] = {"step": "WAITING_LINK"}
        await send_card(uclient, owner_uid, "📍 [ONE WORD 2.0] Target message link bhejo.", collapsed=False)

    @uclient.on(events.NewMessage(outgoing=True))
    async def auto_workflow_handler(event):
        if event.sender_id != owner_uid:
            return
        if not (event.is_private and event.chat_id == owner_uid):
            return

        try:
            current_state = auto_user_states.get(owner_uid, {}).get("current")
            if not current_state:
                return

            if current_state.get("step") == "WAITING_LINK":
                link = (event.raw_text or "").strip()
                if link.startswith("."):
                    return
                chat_identifier, msg_id = parse_telegram_link(link)

                if not chat_identifier or not msg_id:
                    await send_card(uclient, owner_uid, "❌ ɪɴᴠᴀʟɪᴅ ʟɪɴᴋ ꜰᴏʀᴍᴀᴛ! Direct message link bhejo.", collapsed=False)
                    return

                try:
                    entity = await uclient.get_entity(chat_identifier)
                    target_msg = await uclient.get_messages(entity, ids=msg_id)

                    if not target_msg or isinstance(target_msg, MessageEmpty) or not target_msg.sender_id:
                        auto_user_states[owner_uid].clear()
                        await send_card(uclient, owner_uid, "❌ ᴛᴀʀɢᴇᴛ ᴍᴇꜱꜱᴀɢᴇ ᴍɪꜱꜱɪɴɢ ᴏʀ ᴅᴇʟᴇᴛᴇᴅ!", collapsed=False)
                        return

                    if await is_protected_user(target_msg.sender_id):
                        auto_user_states[owner_uid].clear()
                        await uclient.send_message(entity, PROTECTION_WARNING)
                        await send_card(uclient, owner_uid, f"🛡️ [PROTECTION TRIGGERED] Target `{target_msg.sender_id}` ek Protected Admin/Owner hai!", collapsed=False)
                        return

                    current_state["entity"] = entity
                    current_state["target_user_id"] = target_msg.sender_id
                    current_state["initial_msg_id"] = target_msg.id
                    current_state["step"] = "WAITING_TEXT"

                    await send_card(uclient, owner_uid, "✅ ᴛᴀʀɢᴇᴛ ɪᴅᴇɴᴛɪꜰɪᴇᴅ! Ab wo ᴛᴇxᴛ/ᴡᴏʀᴅꜱ ʙʜᴇᴊᴏ ᴊᴏ ᴀᴛᴛᴀᴄᴋ ᴍᴇ ʙʜᴇᴊɴᴇ ʜᴀɪɴ.", collapsed=False)

                except Exception as e:
                    auto_user_states[owner_uid].clear()
                    await send_card(uclient, owner_uid, f"⚠️ Resolution Error: `{e}`", collapsed=False)

            elif current_state.get("step") == "WAITING_TEXT":
                raw_text = (event.raw_text or "").strip()
                if raw_text.startswith("."):
                    return
                words = raw_text.split()

                current_state["remaining_words"] = words
                current_state["step"] = "RUNNING"
                await run_smart_auto_raid()
        except Exception as e:
            await send_error_log(e, context="auto_workflow_handler")

    # ========== STANDARD RAID & SPAM ==========

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.rraid$"))
    async def rraid_cmd(event):
        if event.sender_id != owner_uid:
            return
        reply = await event.get_reply_message()
        if not reply or not reply.sender_id:
            await reply_card(uclient, event, "⚠️ ᴋɪꜱɪ ᴜꜱᴇʀ ᴋᴇ ᴍᴇꜱꜱᴀɢᴇ ᴋᴏ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `.rraid` ʟɪᴋʜᴏ.", collapsed=False)
            return

        if await is_protected_user(reply.sender_id):
            try:
                await event.delete()
            except Exception:
                pass
            await event.respond(PROTECTION_WARNING)
            return

        active_reply_raids[owner_uid].add(reply.sender_id)
        await reply_card(uclient, event, f"⚔️ ʀᴇᴩʟʏ ʀᴀɪᴅ ᴀᴄᴛɪᴠᴀᴛᴇᴅ ᴏɴ: `{reply.sender_id}`\n\nType `.drraid` or `.reboot` to stop.", collapsed=False)

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.drraid$"))
    async def drraid_cmd(event):
        if event.sender_id != owner_uid:
            return
        reply = await event.get_reply_message()
        if reply and reply.sender_id in active_reply_raids[owner_uid]:
            active_reply_raids[owner_uid].discard(reply.sender_id)
            await reply_card(uclient, event, f"🛑 ʀᴇᴩʟʏ ʀᴀɪᴅ ꜱᴛᴏᴩᴩᴇᴅ ꜰᴏʀ: `{reply.sender_id}`", collapsed=False)
        else:
            active_reply_raids[owner_uid].clear()
            await reply_card(uclient, event, "🛑 ᴀʟʟ ᴀᴄᴛɪᴠᴇ ʀᴇᴩʟʏ ʀᴀɪᴅꜱ ꜱᴛᴏᴩᴩᴇᴅ!", collapsed=False)

    @uclient.on(events.NewMessage(incoming=True))
    async def reply_raid_listener(event):
        try:
            if event.sender_id in active_reply_raids.get(owner_uid, set()):
                if not is_meaningful_message(event):
                    return
                raid_pool = await get_raid_messages()
                if not raid_pool:
                    return
                try:
                    await event.reply(random.choice(raid_pool))
                except FloodWaitError as e:
                    await asyncio.sleep(e.seconds)
                except Exception:
                    pass
        except Exception as e:
            await send_error_log(e, context="reply_raid_listener")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.raid(?: (.+))?"))
    async def raid_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            if not reply or not reply.sender_id:
                await reply_card(uclient, event, "⚠️ ᴛᴀʀɢᴇᴛ ᴋᴇ ᴍᴇꜱꜱᴀɢᴇ ᴋᴏ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `.raid [count]` ʟᴀɢᴀᴏ.", collapsed=False)
                return

            if await is_protected_user(reply.sender_id):
                try:
                    await event.delete()
                except Exception:
                    pass
                await event.respond(PROTECTION_WARNING)
                return

            try:
                await event.delete()
            except Exception:
                pass

            args = event.pattern_match.group(1)
            chat_id = event.chat_id

            raid_pool = await get_raid_messages()
            if not raid_pool:
                await send_card(uclient, owner_uid, "⚠️ ᴋᴏɪ ʀᴀɪᴅ ᴍᴇꜱꜱᴀɢᴇ ꜱᴇᴛ ɴᴀʜɪ ʜᴀɪ! ᴩᴀʜʟᴇ `/add_raid_message` ꜱᴇ ᴍᴇꜱꜱᴀɢᴇꜱ ᴀᴅᴅ ᴋᴀʀᴏ.", collapsed=False)
                return

            active_raids[owner_uid].add(chat_id)

            count = 15
            if args and args.strip().isdigit():
                count = int(args.strip())

            await lock_onto_target(uclient, chat_id, reply.sender_id, reply.id)

            for _ in range(count):
                if chat_id not in active_raids[owner_uid]:
                    break
                try:
                    target_msg_id = await get_safe_target_reply_id(uclient, chat_id, reply.sender_id, reply.id)
                    if target_msg_id is None:
                        await asyncio.sleep(user_special_speeds.get(owner_uid, 0.3))
                        continue
                    await uclient.send_message(chat_id, random.choice(raid_pool), reply_to=target_msg_id)
                    await asyncio.sleep(user_special_speeds.get(owner_uid, 0.3))
                except FloodWaitError as e:
                    await asyncio.sleep(e.seconds + 1)
                except Exception:
                    break

            active_raids[owner_uid].discard(chat_id)
        except Exception as e:
            await send_error_log(e, context="Userbot .raid")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.mraid(?: (.+))?"))
    async def mraid_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            if not reply or not reply.sender_id:
                await reply_card(uclient, event, "⚠️ ᴛᴀʀɢᴇᴛ ᴋᴇ ᴍᴇꜱꜱᴀɢᴇ ᴋᴏ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `.mraid [count]` ʟᴀɢᴀᴏ.", collapsed=False)
                return

            if await is_protected_user(reply.sender_id):
                try:
                    await event.delete()
                except Exception:
                    pass
                await event.respond(PROTECTION_WARNING)
                return

            try:
                await event.delete()
            except Exception:
                pass

            args = event.pattern_match.group(1)
            chat_id = event.chat_id

            raid_pool = await get_raid_messages()
            if not raid_pool:
                await send_card(uclient, owner_uid, "⚠️ ᴋᴏɪ ʀᴀɪᴅ ᴍᴇꜱꜱᴀɢᴇ ꜱᴇᴛ ɴᴀʜɪ ʜᴀɪ! ᴩᴀʜʟᴇ `/add_raid_message` ꜱᴇ ᴍᴇꜱꜱᴀɢᴇꜱ ᴀᴅᴅ ᴋᴀʀᴏ.", collapsed=False)
                return

            active_raids[owner_uid].add(chat_id)

            count = 15
            if args and args.strip().isdigit():
                count = int(args.strip())

            target_user = reply.sender
            first_name = target_user.first_name if (target_user and target_user.first_name) else "User"
            mention_str = f"[{first_name}](tg://user?id={reply.sender_id}) "

            await lock_onto_target(uclient, chat_id, reply.sender_id, reply.id)

            for _ in range(count):
                if chat_id not in active_raids[owner_uid]:
                    break
                try:
                    target_msg_id = await get_safe_target_reply_id(uclient, chat_id, reply.sender_id, reply.id)
                    if target_msg_id is None:
                        await asyncio.sleep(user_special_speeds.get(owner_uid, 0.3))
                        continue
                    await uclient.send_message(chat_id, f"{mention_str}{random.choice(raid_pool)}", reply_to=target_msg_id)
                    await asyncio.sleep(user_special_speeds.get(owner_uid, 0.3))
                except FloodWaitError as e:
                    await asyncio.sleep(e.seconds + 1)
                except Exception:
                    break

            active_raids[owner_uid].discard(chat_id)
        except Exception as e:
            await send_error_log(e, context="Userbot .mraid")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.sraid(?: (.+))?"))
    async def sraid_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            if not reply or not reply.sender_id:
                await reply_card(uclient, event, "⚠️ ᴛᴀʀɢᴇᴛ ᴋᴇ ᴍᴇꜱꜱᴀɢᴇ ᴋᴏ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `.sraid` ʟᴀɢᴀᴏ.", collapsed=False)
                return

            if await is_protected_user(reply.sender_id):
                try:
                    await event.delete()
                except Exception:
                    pass
                await event.respond(PROTECTION_WARNING)
                return

            try:
                await event.delete()
            except Exception:
                pass

            chat_id = event.chat_id

            raid_pool = await get_raid_messages()
            if not raid_pool:
                await send_card(uclient, owner_uid, "⚠️ ᴋᴏɪ ʀᴀɪᴅ ᴍᴇꜱꜱᴀɢᴇ ꜱᴇᴛ ɴᴀʜɪ ʜᴀɪ! ᴩᴀʜʟᴇ `/add_raid_message` ꜱᴇ ᴍᴇꜱꜱᴀɢᴇꜱ ᴀᴅᴅ ᴋᴀʀᴏ.", collapsed=False)
                return

            active_raids[owner_uid].add(chat_id)

            await lock_onto_target(uclient, chat_id, reply.sender_id, reply.id)

            for _ in range(50):
                if chat_id not in active_raids[owner_uid]:
                    break
                try:
                    target_msg_id = await get_safe_target_reply_id(uclient, chat_id, reply.sender_id, reply.id)
                    if target_msg_id is None:
                        await asyncio.sleep(user_special_speeds.get(owner_uid, 0.3))
                        continue
                    await uclient.send_message(chat_id, random.choice(raid_pool), reply_to=target_msg_id)
                    await asyncio.sleep(user_special_speeds.get(owner_uid, 0.3))
                except FloodWaitError as e:
                    await asyncio.sleep(e.seconds + 1)
                except Exception:
                    break

            active_raids[owner_uid].discard(chat_id)
        except Exception as e:
            await send_error_log(e, context="Userbot .sraid")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.oneraid(?: (.+))?"))
    async def oneraid_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            if not reply or not reply.sender_id:
                await reply_card(uclient, event, "⚠️ ᴛᴀʀɢᴇᴛ ᴋᴇ ᴍᴇꜱꜱᴀɢᴇ ᴋᴏ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `.oneraid [count/text]` ʟᴀɢᴀᴏ.", collapsed=False)
                return

            if await is_protected_user(reply.sender_id):
                try:
                    await event.delete()
                except Exception:
                    pass
                await event.respond(PROTECTION_WARNING)
                return

            try:
                await event.delete()
            except Exception:
                pass

            chat_id = event.chat_id

            args = event.pattern_match.group(1)
            if args and not args.strip().isdigit():
                word_sequence = args.strip().split()
            else:
                one_word_pool = await get_one_word_messages()
                if not one_word_pool:
                    await send_card(uclient, owner_uid, "⚠️ ᴋᴏɪ ᴏɴᴇ ᴡᴏʀᴅ ᴍᴇꜱꜱᴀɢᴇ ꜱᴇᴛ ɴᴀʜɪ ʜᴀɪ! ᴩᴀʜʟᴇ `/add_one_word` ꜱᴇ ᴍᴇꜱꜱᴀɢᴇꜱ ᴀᴅᴅ ᴋᴀʀᴏ.", collapsed=False)
                    return
                if args and args.strip().isdigit():
                    limit = int(args.strip())
                    word_sequence = one_word_pool[:limit]
                else:
                    word_sequence = one_word_pool

            active_raids[owner_uid].add(chat_id)

            await lock_onto_target(uclient, chat_id, reply.sender_id, reply.id)

            for word in word_sequence:
                if chat_id not in active_raids[owner_uid]:
                    break
                try:
                    target_msg_id = await get_safe_target_reply_id(uclient, chat_id, reply.sender_id, reply.id)
                    if target_msg_id is None:
                        await asyncio.sleep(user_special_speeds.get(owner_uid, 0.3))
                        continue
                    await uclient.send_message(chat_id, word, reply_to=target_msg_id)
                    await asyncio.sleep(user_special_speeds.get(owner_uid, 0.3))
                except FloodWaitError as e:
                    await asyncio.sleep(e.seconds + 1)
                except Exception:
                    break

            active_raids[owner_uid].discard(chat_id)
        except Exception as e:
            await send_error_log(e, context="Userbot .oneraid")

    # ========== GM / GN TAG (one member per message, speed = .speed) ==========
    async def run_member_tag(chat_id: int, pool: list, label: str):
        task = gm_gn_tag_tasks.get((owner_uid, chat_id))
        try:
            tagged = 0
            async for user in uclient.iter_participants(chat_id):
                if gm_gn_tag_tasks.get((owner_uid, chat_id)) is not task:
                    return
                if getattr(user, "bot", False) or getattr(user, "deleted", False):
                    continue
                if user.id == owner_uid:
                    continue
                name = (user.first_name or "User")[:30]
                try:
                    msg_text = random.choice(pool)
                    mention = f"[{name}](tg://user?id={user.id}) {msg_text}"
                    await uclient.send_message(chat_id, mention)
                    tagged += 1
                except FloodWaitError as e:
                    await asyncio.sleep(e.seconds + 1)
                except Exception:
                    pass
                await asyncio.sleep(user_special_speeds.get(owner_uid, 0.3))
            await send_card(uclient, owner_uid, f"🏁 {label} ᴄᴏᴍᴩʟᴇᴛᴇ! ᴋᴜʟ `{tagged}` ᴍᴇᴍʙᴇʀ ᴛᴀɢ ᴋɪʏᴇ ɢᴀʏᴇ.", collapsed=False)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            await send_error_log(e, context=f"run_member_tag ({label})")
        finally:
            if gm_gn_tag_tasks.get((owner_uid, chat_id)) is task:
                gm_gn_tag_tasks.pop((owner_uid, chat_id), None)

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.gmtag$"))
    async def gmtag_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            await event.delete()
        except Exception:
            pass
        chat_id = event.chat_id
        if (owner_uid, chat_id) in gm_gn_tag_tasks:
            await send_card(uclient, owner_uid, "⚠️ ᴇᴋ ᴛᴀɢ ᴩᴇʜʟᴇ ꜱᴇ ᴄʜᴀʟ ʀᴀʜᴀ ʜᴀɪ ɪꜱ ᴄʜᴀᴛ ᴍᴇ! ꜱᴛᴏᴩ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ `.gmstop` ʟɪᴋʜᴏ.", collapsed=False)
            return
        speed = user_special_speeds.get(owner_uid, 0.3)
        task = asyncio.create_task(run_member_tag(chat_id, GM_TAG_MESSAGES, "ɢᴍᴛᴀɢ"))
        gm_gn_tag_tasks[(owner_uid, chat_id)] = task
        await send_card(uclient, owner_uid, f"☀️ ɢᴏᴏᴅ ᴍᴏʀɴɪɴɢ ᴛᴀɢ ꜱᴛᴀʀᴛᴇᴅ! (ꜱᴩᴇᴇᴅ: `{speed}s` ᴩᴇʀ ᴍᴇᴍʙᴇʀ)\nꜱᴛᴏᴩ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ `.gmstop` ʟɪᴋʜᴏ.", collapsed=False)

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.gntag$"))
    async def gntag_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            await event.delete()
        except Exception:
            pass
        chat_id = event.chat_id
        if (owner_uid, chat_id) in gm_gn_tag_tasks:
            await send_card(uclient, owner_uid, "⚠️ ᴇᴋ ᴛᴀɢ ᴩᴇʜʟᴇ ꜱᴇ ᴄʜᴀʟ ʀᴀʜᴀ ʜᴀɪ ɪꜱ ᴄʜᴀᴛ ᴍᴇ! ꜱᴛᴏᴩ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ `.gnstop` ʟɪᴋʜᴏ.", collapsed=False)
            return
        speed = user_special_speeds.get(owner_uid, 0.3)
        task = asyncio.create_task(run_member_tag(chat_id, GN_TAG_MESSAGES, "ɢɴᴛᴀɢ"))
        gm_gn_tag_tasks[(owner_uid, chat_id)] = task
        await send_card(uclient, owner_uid, f"🌙 ɢᴏᴏᴅ ɴɪɢʜᴛ ᴛᴀɢ ꜱᴛᴀʀᴛᴇᴅ! (ꜱᴩᴇᴇᴅ: `{speed}s` ᴩᴇʀ ᴍᴇᴍʙᴇʀ)\nꜱᴛᴏᴩ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ `.gnstop` ʟɪᴋʜᴏ.", collapsed=False)

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.gmstop$"))
    async def gmstop_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            await event.delete()
        except Exception:
            pass
        chat_id = event.chat_id
        task = gm_gn_tag_tasks.pop((owner_uid, chat_id), None)
        if task:
            task.cancel()
            await send_card(uclient, owner_uid, "🛑 ɢᴏᴏᴅ ᴍᴏʀɴɪɴɢ ᴛᴀɢ ꜱᴛᴏᴩᴩᴇᴅ!", collapsed=False)
        else:
            await send_card(uclient, owner_uid, "⚠️ ɪꜱ ᴄʜᴀᴛ ᴍᴇ ᴋᴏɪ ᴛᴀɢ ᴀᴄᴛɪᴠᴇ ɴᴀʜɪ ʜᴀɪ.", collapsed=False)

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.gnstop$"))
    async def gnstop_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            await event.delete()
        except Exception:
            pass
        chat_id = event.chat_id
        task = gm_gn_tag_tasks.pop((owner_uid, chat_id), None)
        if task:
            task.cancel()
            await send_card(uclient, owner_uid, "🛑 ɢᴏᴏᴅ ɴɪɢʜᴛ ᴛᴀɢ ꜱᴛᴏᴩᴩᴇᴅ!", collapsed=False)
        else:
            await send_card(uclient, owner_uid, "⚠️ ɪꜱ ᴄʜᴀᴛ ᴍᴇ ᴋᴏɪ ᴛᴀɢ ᴀᴄᴛɪᴠᴇ ɴᴀʜɪ ʜᴀɪ.", collapsed=False)

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.spam(?: (.+))?"))
    async def spam_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            args = event.pattern_match.group(1)
            if not args:
                await reply_card(uclient, event, "⚠️ Usage: `.spam 10 Text`", collapsed=False)
                return

            try:
                await event.delete()
            except Exception:
                pass

            chat_id = event.chat_id
            active_raids[owner_uid].add(chat_id)

            parts = args.strip().split(maxsplit=1)
            if parts[0].isdigit() and len(parts) > 1:
                count = int(parts[0])
                text = parts[1]
            else:
                count = 10
                text = args

            reply = await event.get_reply_message()
            if reply and await is_protected_user(reply.sender_id):
                await event.respond(PROTECTION_WARNING)
                active_raids[owner_uid].discard(chat_id)
                return

            reply_to_id = reply.id if (reply and reply.sender_id) else None

            for _ in range(count):
                if chat_id not in active_raids[owner_uid]:
                    break
                try:
                    await uclient.send_message(chat_id, text, reply_to=reply_to_id)
                    await asyncio.sleep(user_special_speeds.get(owner_uid, 0.3))
                except FloodWaitError as e:
                    await asyncio.sleep(e.seconds + 1)
                except Exception:
                    break

            active_raids[owner_uid].discard(chat_id)
        except Exception as e:
            await send_error_log(e, context="Userbot .spam")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.sspam(?: (.+))?"))
    async def special_spam_cmd(event):
        if event.sender_id != owner_uid:
            return

        try:
            args = event.pattern_match.group(1)
            if not args:
                await reply_card(uclient, event, "⚠️ Usage: `.sspam 20 Text`", collapsed=False)
                return

            # Fighting spam command message is intentionally NOT deleted

            chat_id = event.chat_id
            active_raids[owner_uid].add(chat_id)

            parts = args.strip().split(maxsplit=1)
            if parts[0].isdigit() and len(parts) > 1:
                count = int(parts[0])
                text = parts[1]
            else:
                count = 15
                text = args

            reply = await event.get_reply_message()
            if reply and await is_protected_user(reply.sender_id):
                await event.respond(PROTECTION_WARNING)
                active_raids[owner_uid].discard(chat_id)
                return

            reply_to_id = reply.id if reply else None

            for _ in range(count):
                if chat_id not in active_raids[owner_uid]:
                    break
                try:
                    await uclient.send_message(chat_id, text, reply_to=reply_to_id)
                    await asyncio.sleep(user_special_speeds.get(owner_uid, 0.3))
                except FloodWaitError as e:
                    await asyncio.sleep(e.seconds + 1)
                except Exception:
                    break

            active_raids[owner_uid].discard(chat_id)
        except Exception as e:
            await send_error_log(e, context="Userbot .sspam")

    # ============================================================
    #     ❖ FUN & TEXT ANIMATION SUITE (ALL IN-PLACE EDIT, NO DELETE)
    # ============================================================

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.(?:rocket|launch)(?: (.+))?$"))
    async def rocket_anim_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            reply_to_id = reply.id if reply else None
            arg_text = event.pattern_match.group(1)

            name = await get_target_name(event, reply, arg_text)

            rocket_frames = [
                "ʟᴀᴜɴᴄʜ ᴩᴀᴅ ꜱᴇᴛᴜᴩ ʀᴇᴀᴅʏ...\n\n      /\\\n     |  |\n    /|  |\\\n    ==  ==\n═══════════\nᴛ-ᴍɪɴᴜꜱ 4ꜱ...",
                "ꜱʏꜱᴛᴇᴍ ᴄʜᴇᴄᴋ ᴄᴏᴍᴩʟᴇᴛᴇ...\n\n      /\\\n     |  |\n    /|  |\\\n    ==  ==\n═══════════\nᴛ-ᴍɪɴᴜꜱ 3ꜱ...",
                "ᴛʜʀᴜꜱᴛᴇʀꜱ ᴩʀᴇ-ʜᴇᴀᴛɪɴɢ...\n\n      /\\\n     |  |\n    /|  |\\\n     (🔥)\n═══════════\nᴛ-ᴍɪɴᴜꜱ 2ꜱ...",
                "ɪɢɴɪᴛɪᴏɴ ꜱᴛᴀʀᴛᴇᴅ...\n\n      /\\\n     |  |\n    /|  |\\\n    (💥💥)\n═══════════\nᴛ-ᴍɪɴᴜꜱ 1ꜱ...",
                "ʙʟᴀꜱᴛ ᴏꜰꜰ!!\n\n      /\\\n     |  |\n    /|  |\\\n   (🔥🔥🔥)\n  💨💨💨💨💨",
                "ʟᴇᴀᴠɪɴɢ ᴀᴛᴍᴏꜱᴩʜᴇʀᴇ...\n\n      /\\\n     |  |\n\n  💨💨💨💨💨💨\n  💨💨💨💨💨💨",
                f"🚀 ᴍɪꜱꜱɪᴏɴ ᴀᴄᴄᴏᴍᴩʟɪꜱʜᴇᴅ!\n\n🌌 🪐 🛰️ ✨\n{name} ᴋᴏ ꜱᴩᴀᴄᴇ ᴏʀʙɪᴛ ᴍᴇ ᴩʜᴇɴᴋ ᴅɪʏᴀ ɢᴀʏᴀ!"
            ]

            msg = await send_fun_frame(uclient, event.chat_id, rocket_frames[0], reply_to=reply_to_id, cmd=event.message)
            for f in rocket_frames[1:]:
                await asyncio.sleep(0.45)
                try:
                    await edit_fun_frame(msg, f)
                except Exception:
                    pass
        except Exception as e:
            await send_error_log(e, context="Userbot .rocket")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.(?:scan|hack)(?: (.+))?$"))
    async def scan_hack_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            reply_to_id = reply.id if reply else None
            arg_text = event.pattern_match.group(1)

            target_name = await get_target_name(event, reply, arg_text, default="ᴛᴀʀɢᴇᴛ ɴᴏᴅᴇ")

            scan_frames = [
                f"◈ [ɪɴɪᴛɪᴀʟɪᴢɪɴɢ] {target_name}\n[░░░░░░░░░░] 0%",
                "◈ [ꜱᴄᴀɴɴɪɴɢ ᴏᴩᴇɴ ᴩᴏʀᴛꜱ]...\n[██░░░░░░░░] 15%",
                "◈ [ʙʏᴩᴀꜱꜱɪɴɢ ꜰɪʀᴇᴡᴀʟʟ ʟᴀʏᴇʀ 1]...\n[███░░░░░░░] 30%",
                "◈ [ʙʏᴩᴀꜱꜱɪɴɢ ꜰɪʀᴇᴡᴀʟʟ ʟᴀʏᴇʀ 2]...\n[█████░░░░░] 50%",
                "◈ [ɪɴᴊᴇᴄᴛɪɴɢ ꜱʏꜱᴛᴇᴍ ᴇxᴩʟᴏɪᴛ]...\n[███████░░░] 70%",
                "◈ [ᴅᴏᴡɴʟᴏᴀᴅɪɴɢ ᴅᴀᴛᴀʙᴀꜱᴇ ᴩᴀᴄᴋᴇᴛꜱ]...\n[█████████░] 90%",
                "◈ [ᴄʟᴇᴀʀɪɴɢ ꜱʏꜱᴛᴇᴍ ʟᴏɢꜱ]...\n[██████████] 100%",
                (
                    f"❖ [ꜱʏꜱᴛᴇᴍ ᴄᴏᴍᴩʀᴏᴍɪꜱᴇᴅ] ❖\n\n"
                    f"▸ ᴛᴀʀɢᴇᴛ: {target_name}\n"
                    f"▸ ɪᴩ: 192.168.0.{random.randint(10, 250)}\n"
                    "▸ ꜱᴛᴀᴛᴜꜱ: ʀᴏᴏᴛ ᴀᴄᴄᴇꜱꜱ ɢʀᴀɴᴛᴇᴅ\n"
                    "▸ ꜱʏꜱᴛᴇᴍ ᴏᴠᴇʀʀɪᴅᴇ ᴄᴏᴍᴩʟᴇᴛᴇ"
                )
            ]

            msg = await send_fun_frame(uclient, event.chat_id, scan_frames[0], reply_to=reply_to_id, cmd=event.message)
            for f in scan_frames[1:]:
                await asyncio.sleep(0.45)
                try:
                    await edit_fun_frame(msg, f)
                except Exception:
                    pass
        except Exception as e:
            await send_error_log(e, context="Userbot .scan")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.matrix(?:[ \t]+(.+))?$"))
    async def matrix_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            if reply:
                await reply.get_sender()
            name = await get_target_name(event, reply, event.pattern_match.group(1), default=None)
            reply_to_id = reply.id if reply else None

            matrix_frames = [
                (
                    "❖ [ɪɴɪᴛɪᴀʟɪᴢɪɴɢ ɴᴇᴜʀᴀʟ ᴍᴀᴛʀɪx ꜱᴛʀᴇᴀᴍ] ❖\n\n"
                    "0 1 0 0 1 0 0 1 0 1 0 1 1 0 0 1 0 1 1 0 1 0 0 1 0 1 0 1\n"
                    "1 0 1 1 0 0 0 1 1 0 1 0 0 1 1 0 1 1 0 1 0 0 1 0 1 0 1 1\n"
                    "0 0 1 0 1 1 0 1 0 1 1 1 0 0 1 1 0 0 1 1 0 1 0 1 0 0 1 0\n"
                    "1 1 0 1 0 0 1 0 0 0 1 0 1 1 0 1 1 0 0 1 0 1 1 0 1 1 0 1\n"
                    "0 1 1 0 1 1 0 1 1 0 1 1 0 0 0 1 0 1 0 0 1 1 1 0 0 1 0 1\n"
                    "░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░\n"
                    "[ ꜱᴛᴀᴛᴜꜱ: ᴄᴏɴɴᴇᴄᴛɪɴɢ ᴛᴏ ɢʟᴏʙᴀʟ ᴍᴀɪɴꜰʀᴀᴍᴇ | 15% ]"
                ),
                (
                    "❖ [ᴅɪɢɪᴛᴀʟ ᴄᴏᴅᴇ ʀᴀɪɴ: ʟᴇᴠᴇʟ 1] ❖\n\n"
                    "ﾊ ﾐ ﾋ ｰ ｳ ｼ ﾅ ﾓ ﾆ ｻ ﾜ ﾂ ｵ ﾘ ｱ ﾎ ﾃ ﾏ ｹ ﾒ ｴ ｶ ｷ ﾑ ﾕ ﾗ ｾ ﾈ\n"
                    "1 0 1 0 1 1 0 1 0 0 1 0 1 1 0 1 1 0 1 1 0 0 1 0 1 0 0 1\n"
                    "0 1 0 0 1 1 1 0 1 1 0 1 0 0 1 0 0 1 1 0 1 0 1 1 0 0 1 0\n"
                    "0x4F 0xA1 0x7E 0x9C 0xB4 0x2D 0x8F 0x1A 0xC3 0x55 0xE9 0xF0\n"
                    "▓▓▓▓▓▓▓▓░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░\n"
                    "[ ꜱᴛᴀᴛᴜꜱ: ʙʏᴩᴀꜱꜱɪɴɢ ꜱᴇᴄᴜʀɪᴛʏ ꜰɪʀᴇᴡᴀʟʟꜱ | 35% ]"
                ),
                (
                    "❖ [ᴅᴇᴇᴩ ᴄʏʙᴇʀ ꜱᴛʀᴇᴀᴍ: ʟᴇᴠᴇʟ 2] ❖\n\n"
                    "0xAA 0xBB 0xCC 0xDD 0xEE 0xFF 0x00 0x11 0x22 0x33 0x44 0x55\n"
                    "ﾎ ﾘ ｱ ｵ ﾂ ﾜ ｻ ﾆ ﾓ ﾅ ｼ ｳ ｰ ﾋ ﾐ ﾊ ﾃ ﾏ ｹ ﾒ ｴ ｶ ｷ ﾑ ﾕ ﾗ ｾ ﾈ\n"
                    "1 0 1 1 0 0 1 0 1 0 0 1 1 1 0 0 1 0 1 0 1 1 0 1 0 0 1 0\n"
                    "0xDE 0xAD 0xBE 0xEF 0xCA 0xFE 0xBA 0xBE 0x00 0x01 0x02 0x03\n"
                    "▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░\n"
                    "[ ꜱᴛᴀᴛᴜꜱ: ɪɴᴊᴇᴄᴛɪɴɢ ɴᴇᴜʀᴀʟ ᴩᴀᴄᴋᴇᴛꜱ | 58% ]"
                ),
                (
                    "❖ [ɴᴇᴜʀᴀʟ ɴᴇᴛᴡᴏʀᴋ ʙʀᴇᴀᴄʜ] ❖\n\n"
                    "0xF0 0x0D 0xCA 0xFE 0xBE 0xEF 0xDE 0xAD 0x13 0x37 0x42 0x69\n"
                    "ﾊ ﾐ ﾋ ｰ ｳ ｼ ﾅ ﾓ ﾆ ｻ ﾜ ﾂ ｵ ﾘ ｱ ﾎ ﾃ ﾏ ｹ ﾒ ｴ ｶ ｷ ﾑ ﾕ ﾗ ｾ ﾈ\n"
                    "0xAC 0xDC 0x13 0x37 0x00 0xFF 0x42 0x69 0xDE 0xAD 0xC0 0xDE\n"
                    "▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░░░░░░░░░░░░░░░░░░░\n"
                    "[ ꜱᴛᴀᴛᴜꜱ: ʀᴏᴏᴛ ᴩʀɪᴠɪʟᴇɢᴇꜱ ɢʀᴀɴᴛᴇᴅ | 97% ]"
                ),
                (
                    "❖ [ᴍᴀᴛʀɪx ꜱʏɴᴄ ᴄᴏᴍᴩʟᴇᴛᴇ] ❖\n\n"
                    "✦ ᴍᴀɪɴꜰʀᴀᴍᴇ ʙʀᴇᴀᴄʜᴇᴅ & ᴏᴠᴇʀʀɪᴅᴅᴇɴ ✦"
                )
            ]

            if name:
                matrix_frames[-1] += f"\n▸ {name}"

            msg = await send_fun_frame(uclient, event.chat_id, matrix_frames[0], reply_to=reply_to_id, cmd=event.message)
            for f in matrix_frames[1:]:
                await asyncio.sleep(0.48)
                try:
                    await edit_fun_frame(msg, f)
                except Exception:
                    pass
        except Exception as e:
            await send_error_log(e, context="Userbot .matrix")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.bomb(?: (.+))?$"))
    async def bomb_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            reply_to_id = reply.id if reply else None
            arg_text = event.pattern_match.group(1)

            name = await get_target_name(event, reply, arg_text, default=None)
            boom_line = f"💥💥 {name} ʙᴏᴏᴏᴏᴏᴏᴍᴍᴍ! 💥💥" if name else "💥💥 ʙᴏᴏᴏᴏᴏᴏᴍᴍᴍ! 💥💥"

            bomb_frames = [
                "💣 [ᴛɪᴍᴇ ʙᴏᴍʙ ᴩʟᴀɴᴛᴇᴅ]\n▸ ᴛ-5ꜱ...",
                "💣 [ᴛɪᴄᴋɪɴɢ ꜰᴀꜱᴛ]\n▸ ᴛ-4ꜱ...",
                "🧨 [ꜰᴜꜱᴇ ʙᴜʀɴɪɴɢ]\n▸ ᴛ-3ꜱ...",
                "◈ [ᴅᴀɴɢᴇʀ ᴢᴏɴᴇ]\n▸ ᴛ-2ꜱ...",
                "◈ [ɪᴍᴩᴀᴄᴛ ɪᴍᴍɪɴᴇɴᴛ]\n▸ ᴛ-1ꜱ...",
                boom_line
            ]

            msg = await send_fun_frame(uclient, event.chat_id, bomb_frames[0], reply_to=reply_to_id, cmd=event.message)
            for f in bomb_frames[1:]:
                await asyncio.sleep(0.45)
                try:
                    await edit_fun_frame(msg, f)
                except Exception:
                    pass
        except Exception as e:
            await send_error_log(e, context="Userbot .bomb")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.loading(?: (.+))?"))
    async def loading_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            reply_to_id = reply.id if reply else None
            text = event.pattern_match.group(1) or "Process Complete"

            bars = [
                "◈ Processing: [▱▱▱▱▱▱▱▱▱▱] 0%",
                "◈ Processing: [▰▰▰▱▱▱▱▱▱▱] 30%",
                "◈ Processing: [▰▰▰▰▰▰▱▱▱▱] 60%",
                "◈ Processing: [▰▰▰▰▰▰▰▰▰▱] 90%",
                f"✦ Success: [▰▰▰▰▰▰▰▰▰▰] 100%\n\n❖ {text}"
            ]

            msg = await send_fun_frame(uclient, event.chat_id, bars[0], reply_to=reply_to_id, cmd=event.message)
            for b in bars[1:]:
                await asyncio.sleep(0.35)
                try:
                    await edit_fun_frame(msg, b)
                except Exception:
                    pass
        except Exception as e:
            await send_error_log(e, context="Userbot .loading")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.heart(?: (.+))?$"))
    async def heart_anim_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            reply_to_id = reply.id if reply else None
            arg_text = event.pattern_match.group(1)

            name = await get_target_name(event, reply, arg_text, default=None)
            final_heart = f"💖 ✦ {name} LOVE OVERLOADED ✦ 💖" if name else "💖 ✦ LOVE OVERLOADED ✦ 💖"

            hearts = ["❤️", "🧡", "💛", "💚", "💙", "💜", final_heart]
            msg = await send_fun_frame(uclient, event.chat_id, hearts[0], reply_to=reply_to_id, cmd=event.message)
            for h in hearts[1:]:
                await asyncio.sleep(0.30)
                try:
                    await edit_fun_frame(msg, h)
                except Exception:
                    pass
        except Exception as e:
            await send_error_log(e, context="Userbot .heart")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.love(?: (.+))?$"))
    async def love_anim_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            arg_text = event.pattern_match.group(1)

            name = await get_target_name(event, reply, arg_text, default=None)

            def heart_grid(c):
                return (
                    "🤍🤍🤍🤍🤍🤍🤍🤍🤍\n"
                    f"🤍🤍{c}{c}🤍{c}{c}🤍🤍\n"
                    f"🤍{c}{c}{c}{c}{c}{c}{c}🤍\n"
                    f"🤍{c}{c}{c}{c}{c}{c}{c}🤍\n"
                    f"🤍{c}{c}{c}{c}{c}{c}{c}🤍\n"
                    f"🤍🤍{c}{c}{c}{c}{c}🤍🤍\n"
                    f"🤍🤍🤍{c}{c}{c}🤍🤍🤍\n"
                    f"🤍🤍🤍🤍{c}🤍🤍🤍🤍\n"
                    "🤍🤍🤍🤍🤍🤍🤍🤍🤍"
                )

            colors = ["❤️", "🧡", "💛", "💚", "💙", "💜", "🖤"]
            frames = [heart_grid(c) for c in colors]
            frames += ["✦ I", "✦ I love"]
            final_frame = f"✦ I love {name}" if name else "✦ I love you"

            # In-place edit (NO delete)
            msg = event.message
            await msg.edit(frames[0], link_preview=False)
            for f in frames[1:]:
                await asyncio.sleep(0.35)
                try:
                    await msg.edit(f, link_preview=False)
                except Exception:
                    pass

            await asyncio.sleep(0.35)
            final_entity = MessageEntityBlockquote(offset=0, length=utf16_len(final_frame), collapsed=False)
            try:
                await msg.edit(final_frame, formatting_entities=[final_entity], link_preview=False)
            except Exception:
                pass
        except Exception as e:
            await send_error_log(e, context="Userbot .love")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.glitch(?: (.+))?"))
    async def glitch_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            text = event.pattern_match.group(1)

            if not text:
                if reply and (reply.text or reply.message):
                    text = reply.text or reply.message
                else:
                    await reply_card(uclient, event, "◈ Usage: `.glitch text` ya kisi msg pe reply karo.", collapsed=False)
                    return

            glitched = make_glitch_text(text)
            await event.message.edit(glitched, link_preview=False)
        except Exception as e:
            await send_error_log(e, context="Userbot .glitch")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.flip(?: (.+))?"))
    async def flip_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            text = event.pattern_match.group(1)

            if not text:
                if reply and (reply.text or reply.message):
                    text = reply.text or reply.message
                else:
                    await reply_card(uclient, event, "◈ Usage: `.flip your text` ya msg pe reply karo.", collapsed=False)
                    return

            flipped = make_flipped_text(text)
            await event.message.edit(flipped, link_preview=False)
        except Exception as e:
            await send_error_log(e, context="Userbot .flip")

    # ========== LIVE TYPING & ASCII TEXT ANIMATIONS (ALL IN-PLACE EDIT) ==========
    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.(?:type|typ)(?: (.+))?"))
    async def type_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            text = event.pattern_match.group(1)

            if not text:
                if reply and (reply.text or reply.message):
                    text = reply.text or reply.message
                else:
                    await reply_card(uclient, event, "◈ Usage: `.type Aapka Text Yahan`", collapsed=False)
                    return

            styled_text = fontify(text)
            typing_symbol = "▒"
            accumulated = ""

            # In-place edit (NO delete)
            msg = event.message
            await msg.edit(typing_symbol, link_preview=False)
            for char in styled_text:
                accumulated += char
                try:
                    await msg.edit(f"{accumulated}{typing_symbol}", link_preview=False)
                    await asyncio.sleep(0.20)
                except FloodWaitError as e:
                    await asyncio.sleep(e.seconds + 1)
                except Exception:
                    pass

            try:
                await msg.edit(accumulated, link_preview=False)
            except Exception:
                pass
        except Exception as e:
            await send_error_log(e, context="Userbot .type")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.fuck$"))
    async def fuck_anim_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            reply_to_id = reply.id if reply else None

            fuck_lines = [
                ".                     /¯ )",
                "                     /¯  /",
                "                   /    /",
                "             /´¯/'   '/´¯¯•¸",
                "         /'/   /    /       /¨¯\\",
                "       ('(   (   (   (  ¯~/'  ')",
                "        \\                        /",
                "         \\                _.•´",
                "           \\              (",
                "             \\",
            ]
            # In-place edit (NO delete)
            await send_progressive_art(uclient, event.chat_id, fuck_lines, reply_to=reply_to_id, cmd=event.message, delay=0.35)
        except Exception as e:
            await send_error_log(e, context="Userbot .fuck")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.duck(?:[ \t]+(.+))?$"))
    async def duck_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            if reply:
                await reply.get_sender()
            name = await get_target_name(event, reply, event.pattern_match.group(1), default=None)
            reply_to_id = reply.id if reply else None
            duck_lines = ["__", "  ( o>", "  ///\\", "  \\V_/_"]
            if name:
                duck_lines.append(name)
            await send_progressive_art(uclient, event.chat_id, duck_lines, reply_to=reply_to_id, cmd=event.message, delay=0.35)
        except Exception as e:
            await send_error_log(e, context="Userbot .duck")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.kitty(?:[ \t]+(.+))?$"))
    async def kitty_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            if reply:
                await reply.get_sender()
            name = await get_target_name(event, reply, event.pattern_match.group(1), default=None)
            reply_to_id = reply.id if reply else None
            kitty_lines = ["/\\_/\\", "( ^.^ )", " > ♥ <"]
            if name:
                kitty_lines.append(name)
            await send_progressive_art(uclient, event.chat_id, kitty_lines, reply_to=reply_to_id, cmd=event.message, delay=0.35)
        except Exception as e:
            await send_error_log(e, context="Userbot .kitty")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.catnap(?:[ \t]+(.+))?$"))
    async def catnap_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            if reply:
                await reply.get_sender()
            name = await get_target_name(event, reply, event.pattern_match.group(1), default=None)
            reply_to_id = reply.id if reply else None
            catnap_lines = ["/\\_/\\", "( -.- ) z", " > ~ <  Z"]
            if name:
                catnap_lines.append(name)
            await send_progressive_art(uclient, event.chat_id, catnap_lines, reply_to=reply_to_id, cmd=event.message, delay=0.35)
        except Exception as e:
            await send_error_log(e, context="Userbot .catnap")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.bunny(?:[ \t]+(.+))?$"))
    async def bunny_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            if reply:
                await reply.get_sender()
            name = await get_target_name(event, reply, event.pattern_match.group(1), default=None)
            reply_to_id = reply.id if reply else None
            bunny_lines = ["(\\_/)", "(o.o)", "(\")_(\")"]
            if name:
                bunny_lines.append(name)
            await send_progressive_art(uclient, event.chat_id, bunny_lines, reply_to=reply_to_id, cmd=event.message, delay=0.35)
        except Exception as e:
            await send_error_log(e, context="Userbot .bunny")

    async def get_tagged_name(event):
        """Command me tag kiye gaye user ka naam (@username ya naam wala tag)."""
        for ent, txt in event.message.get_entities_text():
            try:
                if isinstance(ent, MessageEntityMentionName):
                    user = await uclient.get_entity(ent.user_id)
                elif isinstance(ent, MessageEntityMention):
                    user = await uclient.get_entity(txt)
                else:
                    continue
                return getattr(user, "first_name", None) or getattr(user, "title", None) or txt
            except Exception:
                return txt
        return None

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.spank(?:[ \t]+(.+))?$"))
    async def spank_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            if reply:
                await reply.get_sender()

            me_user = await uclient.get_me()
            my_name = (me_user.first_name if me_user else None) or "Me"

            name = await get_tagged_name(event)
            if not name:
                name = await get_target_name(event, reply, event.pattern_match.group(1), default="You")

            reply_to_id = reply.id if reply else None
            spank_lines = [
                f"{my_name}",
                f"\\O/       {name}",
                f"   |  👋💥 (‿∣‿)",
                f"  / \\      /   \\",
            ]
            await send_progressive_art(uclient, event.chat_id, spank_lines, reply_to=reply_to_id, cmd=event.message, delay=0.35)
        except Exception as e:
            await send_error_log(e, context="Userbot .spank")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.sex(?:[ \t]+(.+))?$"))
    async def sex_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            if reply:
                await reply.get_sender()

            # Command use karne wale ka apna naam
            me_user = await uclient.get_me()
            my_name = (me_user.first_name if me_user else None) or "Me"

            # Target: pehle tag, phir reply, phir likha hua naam
            name = await get_tagged_name(event)
            if not name:
                name = await get_target_name(event, reply, event.pattern_match.group(1), default="")

            reply_to_id = reply.id if reply else None
            if name:
                sex_lines = [
                    f"{name}",
                    f"⚫█▀█▄▄𓂸 {my_name}",
                ]
            else:
                sex_lines = [
                    f"⚫█▀█▄▄𓂸 {my_name}",
                ]
            await send_progressive_art(uclient, event.chat_id, sex_lines, reply_to=reply_to_id, cmd=event.message, delay=0.35)
        except Exception as e:
            await send_error_log(e, context="Userbot .sex")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.shh(?:[ \t]+(.+))?$"))
    async def shh_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            if reply:
                await reply.get_sender()

            # "Me" ki jagah command dalne wale ka naam
            me_user = await uclient.get_me()
            my_name = (me_user.first_name if me_user else None) or "Me"

            # "You" ki jagah tagged / replied / typed user ka naam
            you_name = await get_tagged_name(event)
            if not you_name:
                you_name = await get_target_name(event, reply, event.pattern_match.group(1), default="You")

            shh_lines = [
                f"⠀.     {my_name}⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀",
                "⠀⠀⢸⣿⣿⣿⣿⣿⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀",
                "⠀⠀⠈⢿⣿⣿⣿⣿⠏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀",
                "⠀⠀⠀⠀⠈⣉⣩⣀⡀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀",
                "⠀⠀⠀⠀⣼⣿⣿⣿⣷⡀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀",
                "⠀⠀⢀⣼⣿⣿⣿⣿⣿⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀",
                f"⠀⢀⣾⣿⣿⣿⣿⣿⣿⣷⠀⠀⠀{you_name}",
                "⢠⣾⣿⣿⠉⣿⣿⣿⣿⣿⡄⠀⢀⣠⣤⣤⣀⠀⠀⠀⠀⠀⠀⠀⠀",
                "⠀⠙⣿⣿⣧⣿⣿⣿⣿⣿⡇⢠⣿⣿⣿⣿⣿⣧⠀⠀⠀⠀⠀⠀⠀",
                "⠀⠀⠈⠻⣿⣿⣿⣿⣿⣿⣷⠸⣿⣿⣿⣿⣿⡿⠀⠀⠀⠀⠀⠀⠀",
                "⠀⠀⠀⠀⠘⠿⢿⣿⣿⣿⣿⡄⠙⠻⠿⠿⠛⠁⠀⠀⠀⠀⠀⠀⠀",
                "⠀⠀⠀⠀⠀⠀⠀⡟⣩⣝⢿⠀⠀⣠⣶⣶⣦⡀⠀⠀⠀⠀⠀⠀⠀",
                "⠀⠀⠀⠀⠀⠀⠀⣷⡝⣿⣦⣠⣾⣿⣿⣿⣿⣷⡀⠀⠀⠀⠀⠀⠀",
                "⠀⠀⠀⠀⠀⠀⠀⣿⣿⣮⢻⣿⠟⣿⣿⣿⣿⣿⣷⡀⠀⠀⠀⠀⠀",
                "⠀⠀⠀⠀⠀⠀⠀⣿⣿⣿⡇⠀⠀⠻⠿⠻⣿⣿⣿⣿⣦⡀⠀⠀⠀",
                "⠀⠀⠀⠀⠀⠀⢰⣿⣿⣿⠇⠀⠀⠀⠀⠀⠘⣿⣿⣿⣿⣿⡆⠀⠀",
                "⠀⠀⠀⠀⠀⠀⢸⣿⣿⣿⠀⠀⠀⠀⠀⠀⣠⣾⣿⣿⣿⣿⠇⠀⠀",
                "⠀⠀⠀⠀⠀⠀⢸⣿⣿⡿⠀⠀⠀⢀⣴⣿⣿⣿⣿⣟⣋⣁⣀⣀⠀",
                "⠀⠀⠀⠀⠀⠀⠹⣿⣿⠇⠀⠀⠀⠸⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⠇",
            ]

            # Smooth progressive code-block reveal (in-place edit, NO delete — matches screenshot)
            msg = event.message
            checkpoints = [5, 10, 15, len(shh_lines)]
            for idx, cut in enumerate(checkpoints):
                frame = "\n".join(shh_lines[:cut])
                pre_entity = MessageEntityPre(offset=0, length=utf16_len(frame), language="")
                try:
                    await msg.edit(
                        frame,
                        parse_mode=None,
                        formatting_entities=[pre_entity],
                        link_preview=False,
                    )
                except Exception:
                    pass
                if idx < len(checkpoints) - 1:
                    await asyncio.sleep(0.25)
        except Exception as e:
            await send_error_log(e, context="Userbot .shh")

    # ========== AUTO REACT (.react) ==========
    async def get_react_setting():
        if owner_uid not in react_settings:
            doc = await settings_col.find_one({"key": f"react_{owner_uid}"})
            react_settings[owner_uid] = (doc or {}).get("value") or {}
        return react_settings[owner_uid]

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.react(?:\s+(.+))?$"))
    async def react_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            arg = (event.pattern_match.group(1) or "").strip()
            custom = next((e for e in (event.message.entities or []) if isinstance(e, MessageEntityCustomEmoji)), None)
            clean = arg.replace("\ufe0f", "")

            if clean.lower() == "off":
                value, msg = {}, "◈ Auto React OFF"
            elif custom:
                value, msg = {"custom_id": custom.document_id}, f"✦ Auto React ON: {arg}"
            elif clean in ALLOWED_REACTIONS:
                value, msg = {"emoji": clean}, f"✦ Auto React ON: {clean}"
            else:
                await reply_card(uclient, event, "◈ Use: .react [emoji] ya .react off\n\nAllowed emojis:\n" + " ".join(ALLOWED_REACTIONS), collapsed=False)
                return

            react_settings[owner_uid] = value
            await settings_col.update_one({"key": f"react_{owner_uid}"}, {"$set": {"value": value}}, upsert=True)
            await reply_card(uclient, event, msg, collapsed=False)
        except Exception as e:
            await send_error_log(e, context="Userbot .react")

    @uclient.on(events.NewMessage(incoming=True))
    async def auto_react(event):
        try:
            if event.sender_id == owner_uid:
                return
            setting = await get_react_setting()
            if not setting:
                return

            tagged = event.mentioned
            if not tagged and event.is_reply:
                replied = await event.get_reply_message()
                tagged = bool(replied and replied.sender_id == owner_uid)
            if not tagged:
                return

            if "custom_id" in setting:
                reaction = ReactionCustomEmoji(document_id=setting["custom_id"])
            else:
                reaction = ReactionEmoji(emoticon=setting["emoji"])
            await uclient(SendReactionRequest(
                peer=await event.get_input_chat(),
                msg_id=event.id,
                reaction=[reaction],
            ))
        except (FloodWaitError, RPCError):
            pass
        except Exception as e:
            await send_error_log(e, context="Userbot auto_react")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.clone$"))
    async def clone_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            reply = await event.get_reply_message()
            if not reply or not reply.sender_id:
                await reply_card(uclient, event, "⚠️ ᴋɪꜱɪ ᴜꜱᴇʀ ᴋᴇ ᴍᴇꜱꜱᴀɢᴇ ᴋᴏ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `.clone` ʀᴜɴ ᴋᴀʀᴏ.", collapsed=False)
                return

            try:
                await event.delete()
            except Exception:
                pass

            if await is_protected_user(reply.sender_id):
                await event.respond(PROTECTION_WARNING)
                return

            msg = await send_card(uclient, event.chat_id, "🔄 ᴄʟᴏɴɪɴɢ ᴛᴀʀɢᴇᴛ ᴩʀᴏꜰɪʟᴇ ɪᴅᴇɴᴛɪᴛʏ...", collapsed=False)
            try:
                target_user = await uclient.get_entity(reply.sender_id)
            except Exception as e:
                await edit_card(msg, f"❌ Failed to fetch user: `{e}`", collapsed=False)
                return

            try:
                me = await uclient.get_me()
                full_me = await uclient(GetFullUserRequest(me.id))
                
                if owner_uid not in backup_profiles:
                    backup_profiles[owner_uid] = {
                        "first_name": me.first_name or "",
                        "last_name": me.last_name or "",
                        "about": full_me.full_user.about or "",
                    }

                full_target = await uclient(GetFullUserRequest(target_user.id))
                target_first = target_user.first_name or "Clone"
                target_last = target_user.last_name or ""
                target_bio = full_target.full_user.about or ""

                if len(target_bio) > 70:
                    target_bio = target_bio[:67] + "..."

                await uclient(UpdateProfileRequest(
                    first_name=target_first,
                    last_name=target_last,
                    about=target_bio
                ))

                if target_user.photo:
                    photo_file = f"clone_{owner_uid}.jpg"
                    downloaded = await uclient.download_profile_photo(target_user, file=photo_file)
                    if downloaded:
                        uploaded = await uclient.upload_file(photo_file)
                        await uclient(UploadProfilePhotoRequest(file=uploaded))
                        if os.path.exists(photo_file):
                            os.remove(photo_file)

                await edit_card(msg, f"✅ ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟʟʏ ᴄʟᴏɴᴇᴅ {target_first}!\n\nType `.back` to restore original profile.", collapsed=False)
            except AboutTooLongError:
                await edit_card(msg, "⚠️ ᴛᴀʀɢᴇᴛ ʙɪᴏ ɪꜱ ᴛᴏᴏ ʟᴏɴɢ, ᴄʟᴏɴᴇᴅ ɴᴀᴍᴇ ᴏɴʟʏ.", collapsed=False)
            except Exception as e:
                await edit_card(msg, f"❌ Clone Error: `{e}`", collapsed=False)
                await send_error_log(e, context="Userbot .clone (execution)")
        except Exception as e:
            await send_error_log(e, context="Userbot .clone")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.back$"))
    async def back_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            try:
                await event.delete()
            except Exception:
                pass

            if owner_uid not in backup_profiles:
                await send_card(uclient, event.chat_id, "⚠️ ᴋᴏɪ ᴩʀᴏꜰɪʟᴇ ʙᴀᴄᴋᴜᴩ ɴᴀʜɪ ᴍɪʟᴀ ʏᴀ ᴀᴀᴩ ᴩᴇʜʟᴇ ꜱᴇ ᴏʀɪɢɪɴᴀʟ ꜱᴛᴀᴛᴇ ᴍᴇ ʜᴀɪɴ.", collapsed=False)
                return

            msg = await send_card(uclient, event.chat_id, "🔄 ʀᴇꜱᴛᴏʀɪɴɢ ᴏʀɪɢɪɴᴀʟ ᴩʀᴏꜰɪʟᴇ...", collapsed=False)
            data = backup_profiles[owner_uid]

            try:
                await uclient(UpdateProfileRequest(
                    first_name=data["first_name"],
                    last_name=data["last_name"],
                    about=data["about"]
                ))

                photos = await uclient.get_profile_photos("me")
                if photos:
                    await uclient(DeletePhotosRequest([photos[0]]))

                del backup_profiles[owner_uid]
                await edit_card(msg, "✅ ᴩʀᴏꜰɪʟᴇ ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟʟʏ ʀᴇꜱᴛᴏʀᴇᴅ ᴛᴏ ᴏʀɪɢɪɴᴀʟ ɪᴅᴇɴᴛɪᴛʏ!", collapsed=False)
            except Exception as e:
                await edit_card(msg, f"❌ Restore Error: `{e}`", collapsed=False)
                await send_error_log(e, context="Userbot .back (execution)")
        except Exception as e:
            await send_error_log(e, context="Userbot .back")

    # ========== CHUP & BOL SILENT SUITE ==========
    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.chup(?:\s+(all))?$"))
    async def chup_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            arg = event.pattern_match.group(1)
            chat_id = event.chat_id

            if arg and arg.lower() == "all":
                try:
                    await event.delete()
                except Exception:
                    pass
                u_chup_all[owner_uid].add(chat_id)
                try:
                    await send_card(uclient, owner_uid, f"🔇 ꜱɪʟᴇɴᴛ ᴍᴜᴛᴇ ᴀᴄᴛɪᴠᴀᴛᴇᴅ!\nChat ID: `{chat_id}`\nMode: ALL incoming messages auto-delete.", collapsed=False)
                except Exception:
                    pass
                return

            reply = await event.get_reply_message()
            if not reply or not reply.sender_id:
                try:
                    await event.delete()
                except Exception:
                    pass
                try:
                    await send_card(uclient, owner_uid, "⚠️ ᴄʜᴜᴩ ᴄᴏᴍᴍᴀɴᴅ ꜰᴀɪʟᴇᴅ: ᴋɪꜱɪ ᴜꜱᴇʀ ᴋᴇ ᴍᴇꜱꜱᴀɢᴇ ᴩᴀʀ ʀᴇᴩʟʏ ᴋᴀʀᴋᴇ `.chup` ʟᴀɢᴀᴏ ʏᴀ `.chup all` ᴜꜱᴇ ᴋᴀʀᴏ.", collapsed=False)
                except Exception:
                    pass
                return

            target_id = reply.sender_id
            if await is_protected_user(target_id):
                try:
                    await event.delete()
                except Exception:
                    pass
                await event.respond(PROTECTION_WARNING)
                return

            try:
                await event.delete()
            except Exception:
                pass

            if chat_id not in u_chup_targets[owner_uid]:
                u_chup_targets[owner_uid][chat_id] = set()
            u_chup_targets[owner_uid][chat_id].add(target_id)

            try:
                await send_card(uclient, owner_uid, f"🤐 ᴛᴀʀɢᴇᴛ ꜱɪʟᴇɴᴄᴇᴅ ꜱɪʟᴇɴᴛʟʏ!\nTarget ID: `{target_id}`\nChat ID: `{chat_id}`", collapsed=False)
            except Exception:
                pass
        except Exception as e:
            await send_error_log(e, context="Userbot .chup")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.bol(?:\s+(all))?$"))
    async def bol_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            try:
                await event.delete()
            except Exception:
                pass

            arg = event.pattern_match.group(1)
            chat_id = event.chat_id
            is_master = (owner_uid == OWNER_ID)

            if arg and arg.lower() == "all":
                if is_master:
                    for uid in u_chup_all:
                        u_chup_all[uid].discard(chat_id)
                else:
                    u_chup_all[owner_uid].discard(chat_id)

                try:
                    await send_card(uclient, owner_uid, f"🔊 ɢʀᴏᴜᴩ ᴜɴᴍᴜᴛᴇᴅ!\nChat ID: `{chat_id}`\nMode: Sabhi normal baat kar sakte hain.", collapsed=False)
                except Exception:
                    pass
                return

            reply = await event.get_reply_message()
            if reply and reply.sender_id:
                target_id = reply.sender_id
                if is_master:
                    for uid in u_chup_targets:
                        if chat_id in u_chup_targets[uid]:
                            u_chup_targets[uid][chat_id].discard(target_id)
                else:
                    if chat_id in u_chup_targets[owner_uid]:
                        u_chup_targets[owner_uid][chat_id].discard(target_id)

                try:
                    await send_card(uclient, owner_uid, f"🗣️ ᴛᴀʀɢᴇᴛ ᴜɴ-ꜱɪʟᴇɴᴄᴇᴅ!\nTarget ID: `{target_id}`\nChat ID: `{chat_id}`", collapsed=False)
                except Exception:
                    pass
            else:
                if is_master:
                    for uid in u_chup_targets:
                        if chat_id in u_chup_targets[uid]:
                            u_chup_targets[uid][chat_id].clear()
                    for uid in u_chup_all:
                        u_chup_all[uid].discard(chat_id)
                else:
                    if chat_id in u_chup_targets[owner_uid]:
                        u_chup_targets[owner_uid][chat_id].clear()
                    u_chup_all[owner_uid].discard(chat_id)

                try:
                    await send_card(uclient, owner_uid, f"🔊 ᴄʜᴀᴛ ʀᴇꜱᴛʀɪᴄᴛɪᴏɴꜱ ᴄʟᴇᴀʀᴇᴅ!\nChat ID: `{chat_id}`", collapsed=False)
                except Exception:
                    pass
        except Exception as e:
            await send_error_log(e, context="Userbot .bol")

    @uclient.on(events.NewMessage(incoming=True))
    async def incoming_cleaner_and_silencer(event):
        try:
            chat_id = event.chat_id

            if chat_id in u_cleaning_chats.get(owner_uid, set()):
                try:
                    await event.delete()
                except Exception:
                    pass
                return

            if chat_id in u_chup_all.get(owner_uid, set()):
                if not await is_protected_user(event.sender_id) and event.sender_id != owner_uid:
                    try:
                        await event.delete()
                    except Exception:
                        pass
                return

            targets = u_chup_targets.get(owner_uid, {}).get(chat_id, set())
            if event.sender_id in targets:
                if not await is_protected_user(event.sender_id):
                    try:
                        await event.delete()
                    except Exception:
                        pass
        except Exception:
            pass

    async def run_cleaner_task(chat_id: int):
        try:
            async for msg in uclient.iter_messages(chat_id, limit=500):
                if chat_id not in u_cleaning_chats.get(owner_uid, set()):
                    break
                try:
                    await msg.delete()
                    await asyncio.sleep(0.08)
                except Exception:
                    continue
        except Exception as e:
            await send_error_log(e, context="run_cleaner_task")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.cleaning\s+(on|off)$"))
    async def cleaning_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            try:
                await event.delete()
            except Exception:
                pass

            mode = event.pattern_match.group(1).lower()
            chat_id = event.chat_id

            if mode == "on":
                u_cleaning_chats[owner_uid].add(chat_id)
                asyncio.create_task(run_cleaner_task(chat_id))
                try:
                    await send_card(uclient, owner_uid, f"🧹 ᴄʟᴇᴀɴɪɴɢ ꜱᴛᴀʀᴛᴇᴅ ꜱɪʟᴇɴᴛʟʏ!\nChat ID: `{chat_id}`\nMode: Deleting all chat messages.", collapsed=False)
                except Exception:
                    pass
            else:
                u_cleaning_chats[owner_uid].discard(chat_id)
                try:
                    await send_card(uclient, owner_uid, f"🛑 ᴄʟᴇᴀɴɪɴɢ ꜱᴛᴏᴩᴩᴇᴅ!\nChat ID: `{chat_id}`", collapsed=False)
                except Exception:
                    pass
        except Exception as e:
            await send_error_log(e, context="Userbot .cleaning")

    # ============================================================
    #     CUSTOM DYNAMIC COMMANDS (.addcmd [OWNER ONLY] / .delcmd / .listcmd)
    # ============================================================

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.addcmd\s+([A-Za-z0-9_]+)$"))
    async def add_custom_cmd(event):
        if event.sender_id != owner_uid:
            return
        if int(event.sender_id) != int(OWNER_ID):
            await reply_card(uclient, event, "✘ ʏᴇ ᴄᴏᴍᴍᴀɴᴅ ꜱɪʀꜰ ᴏᴡɴᴇʀ ᴋᴇ ʟɪʏᴇ ʜᴀɪ!", collapsed=False)
            return
        try:
            reply = await event.get_reply_message()
            if not reply or not (reply.message or reply.raw_text):
                await reply_card(uclient, event, "◈ Kisi text / code / blockquote message pe reply karke `.addcmd naam` likho.", collapsed=False)
                return

            cmd_name = event.pattern_match.group(1).lower()
            raw_text = reply.message or reply.raw_text
            encoded_ents = encode_entities(reply.entities)

            await custom_cmds_col.update_one(
                {"cmd": cmd_name},
                {"$set": {
                    "owner_uid": int(OWNER_ID),
                    "cmd": cmd_name,
                    "text": raw_text,
                    "entities": encoded_ents,
                    "added_at": datetime.now()
                }},
                upsert=True
            )
            await reply_card(uclient, event, f"✦ Command `.{cmd_name}` save ho gayi! Same-to-same formatting ke sath.", collapsed=False)
        except Exception as e:
            await send_error_log(e, context="Userbot .addcmd")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.delcmd\s+([A-Za-z0-9_]+)$"))
    async def del_custom_cmd(event):
        if event.sender_id != owner_uid:
            return
        if int(event.sender_id) != int(OWNER_ID):
            await reply_card(uclient, event, "✘ ʏᴇ ᴄᴏᴍᴍᴀɴᴅ ꜱɪʀꜰ ᴏᴡɴᴇʀ ᴋᴇ ʟɪʏᴇ ʜᴀɪ!", collapsed=False)
            return
        try:
            cmd_name = event.pattern_match.group(1).lower()
            await custom_cmds_col.delete_one({"cmd": cmd_name})
            await reply_card(uclient, event, f"◈ Command `.{cmd_name}` delete kar di gayi.", collapsed=False)
        except Exception as e:
            await send_error_log(e, context="Userbot .delcmd")

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.listcmd$"))
    async def list_custom_cmds(event):
        if event.sender_id != owner_uid:
            return
        try:
            cursor = custom_cmds_col.find({})
            cmds = [f"▸ `.{doc['cmd']}`" async for doc in cursor if "cmd" in doc]
            if not cmds:
                await reply_card(uclient, event, "◈ Abhi koi custom command save nahi hai.", collapsed=False)
                return
            await reply_card(uclient, event, "❖ Saved Custom Commands:\n\n" + "\n".join(cmds), collapsed=False)
        except Exception as e:
            await send_error_log(e, context="Userbot .listcmd")

    def replace_placeholders_with_entities(text: str, entities, replacements: dict):
        if not text:
            return text, entities
        pattern = re.compile(r"\b(me|you)\b", re.IGNORECASE)
        matches = list(pattern.finditer(text))
        if not matches:
            return text, entities

        ents_list = list(entities) if entities else []
        new_text = text
        for m in reversed(matches):
            key = m.group(1).lower()
            rep = replacements.get(key)
            if rep is None:
                continue
            start_char, end_char = m.start(), m.end()
            start_u16 = utf16_len(new_text[:start_char])
            old_u16 = utf16_len(new_text[start_char:end_char])
            new_u16 = utf16_len(rep)
            delta = new_u16 - old_u16

            new_text = new_text[:start_char] + rep + new_text[end_char:]

            for ent in ents_list:
                ent_start = ent.offset
                ent_end = ent.offset + ent.length
                if ent_start >= start_u16 + old_u16:
                    ent.offset += delta
                elif ent_end > start_u16:
                    ent.length = max(0, ent.length + delta)

        return new_text, (ents_list if ents_list else None)

    @uclient.on(events.NewMessage(outgoing=True, pattern=r"^\.([A-Za-z0-9_]+)$"))
    async def run_custom_cmd(event):
        if event.sender_id != owner_uid:
            return
        try:
            cmd_name = event.pattern_match.group(1).lower()
            doc = await custom_cmds_col.find_one({"cmd": cmd_name})
            if not doc:
                return

            reply = await event.get_reply_message()

            try:
                me_user = await uclient.get_me()
                my_name = (me_user.first_name or "Me") if me_user else "Me"
            except Exception:
                my_name = "Me"

            if reply:
                try:
                    target_sender = await reply.get_sender()
                    you_name = (target_sender.first_name or "You") if target_sender else "You"
                except Exception:
                    you_name = "You"
            else:
                you_name = "You"

            ents = decode_entities(doc.get("entities"))
            final_text, final_ents = replace_placeholders_with_entities(
                doc["text"],
                ents,
                {"me": my_name, "you": you_name}
            )
            # In-place edit (NO delete)
            await event.message.edit(
                final_text,
                parse_mode=None,
                formatting_entities=final_ents,
                link_preview=False
            )
        except Exception as e:
            await send_error_log(e, context="Userbot run_custom_cmd")

# ============================================================
#         RENDER / RAILWAY HTTP WEB SERVER
# ============================================================

async def handle_ping(request):
    return web.Response(text="ASHISH X HOSTER • ONLINE", status=200)

async def start_web_server():
    try:
        app = web.Application()
        app.router.add_get("/", handle_ping)
        app.router.add_get("/health", handle_ping)
        runner = web.AppRunner(app)
        await runner.setup()
        port = int(os.environ.get("PORT", 8080))
        site = web.TCPSite(runner, "0.0.0.0", port)
        await site.start()
        print(f"Web server bound to port {port} for Cloud Hosting.")
    except OSError:
        print("Port already in use, skipping port bind.")
    except Exception as e:
        print(f"Web server initialization failed: {e}")

# ---- Self-ping (keeps Render's free-tier instance from going to sleep) ----
SELF_PING_URL = (
    os.environ.get("RENDER_EXTERNAL_URL")
    or (f"https://{os.environ.get('RENDER_EXTERNAL_HOSTNAME')}" if os.environ.get("RENDER_EXTERNAL_HOSTNAME") else None)
    or os.environ.get("SELF_URL")
)
SELF_PING_INTERVAL = int(os.environ.get("SELF_PING_INTERVAL", 600))  # seconds, default 10 min

async def self_ping_loop():
    if not SELF_PING_URL:
        print("[Self-Ping] Skipped: no RENDER_EXTERNAL_URL / SELF_URL found in env.")
        return
    await asyncio.sleep(30)
    while True:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(SELF_PING_URL, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    print(f"[Self-Ping] {resp.status} -> {SELF_PING_URL}")
        except Exception as e:
            print(f"[Self-Ping Error]: {e}")
        await asyncio.sleep(SELF_PING_INTERVAL)

# ============================================================
#               SYSTEM STARTUP & AUTO-RELOAD
# ============================================================

async def restore_media_from_db():
    try:
        doc = await settings_col.find_one({"key": "welcome_media_data"})
        if doc and "data" in doc:
            m_type = doc.get("type", "photo")
            file_path = PHOTO_CACHE_PATH if m_type == "photo" else VIDEO_CACHE_PATH
            with open(file_path, "wb") as f:
                f.write(doc["data"])
            CACHED_MEDIA["type"] = m_type
            CACHED_MEDIA["path"] = file_path
            print(f"Restored welcome {m_type} from MongoDB backup.")
    except Exception as e:
        print(f"[Media Restore Error]: {e}")
        await send_error_log(e, context="restore_media_from_db")

async def keep_client_alive(cl: TelegramClient, uid: int):
    while True:
        try:
            if not cl.is_connected():
                await cl.connect()
            if not await cl.is_user_authorized():
                # Session revoked (e.g. user removed it from Telegram's own
                # "Active Sessions" on their device) without an Auth*Error on connect.
                raise AuthKeyInvalidError()
            await cl.run_until_disconnected()
        except asyncio.CancelledError:
            break
        except (AuthKeyDuplicatedError, AuthKeyInvalidError, UserDeactivatedBanError):
            row = await sessions_col.find_one({"user_id": uid}) or {}
            u_name = row.get("name", "Unknown")
            u_handle = f"@{row['username']}" if row.get("username") else "None"
            active_clients.pop(uid, None)
            await sessions_col.delete_one({"user_id": uid})
            try:
                if cl.is_connected():
                    await cl.disconnect()
            except Exception:
                pass
            revoke_card = (
                "🔌 ╭──「 𝐔ꜱᴇʀʙᴏᴛ 𝐒ᴇꜱꜱɪᴏɴ 𝐑ᴇᴠᴏᴋᴇᴅ 」──╮\n"
                "│\n"
                f"├── 👤 ⇒ 𝐍ᴀᴍᴇ: {u_name}\n"
                f"├── 🏷 ⇒ 𝐔ꜱᴇʀɴᴀᴍᴇ: {u_handle}\n"
                f"├── 🆔 ⇒ 𝐔ꜱᴇʀ ɪ𝐃: `{uid}`\n"
                "├── ⚠ ⇒ 𝐑ᴇᴀꜱᴏɴ: 𝐒ᴇssɪᴏɴ ᴇɴᴅᴇᴅ ꜰʀᴏᴍ 𝐓ᴇʟᴇɢʀᴀᴍ (ᴅᴇᴠɪᴄᴇ/ᴀᴄᴛɪᴠᴇ ꜱᴇssɪᴏɴꜱ ʟᴏɢᴏᴜᴛ ᴏʀ ʀᴇᴠᴏᴋᴇ)\n"
                f"├── ⏱ ⇒ 𝐓ɪᴍᴇ: {datetime.now().strftime('%d-%m-%Y %H:%M:%S')}\n"
                "│\n"
                "╰────────────────────────────╯"
            )
            await log_to_channel(revoke_card)
            break
        except Exception as e:
            print(f"[Userbot {uid} Reconnecting...]: {e}")
            await send_error_log(e, context=f"keep_client_alive (User {uid})")
            await asyncio.sleep(5)

async def load_saved_sessions():
    count = 0
    restored_names = []
    revoked = []
    failed = 0
    try:
        cursor = sessions_col.find({})
        async for row in cursor:
            uid = row["user_id"]
            s_str = row["session"]
            u_name = row.get("name", "Unknown")
            u_handle = f"@{row['username']}" if row.get("username") else "None"
            cl = None
            try:
                cl = TelegramClient(StringSession(s_str), API_ID, API_HASH)
                await cl.connect()
                if await cl.is_user_authorized():
                    register_userbot_handlers(cl, uid)
                    active_clients[uid] = cl
                    asyncio.create_task(keep_client_alive(cl, uid))
                    count += 1
                    restored_names.append(f"{u_name} (`{uid}`)")
                else:
                    await sessions_col.delete_one({"user_id": uid})
                    revoked.append(f"{u_name} (`{uid}`)")
                    if cl.is_connected():
                        await cl.disconnect()
            except (AuthKeyDuplicatedError, AuthKeyInvalidError):
                await sessions_col.delete_one({"user_id": uid})
                revoked.append(f"{u_name} (`{uid}`)")
                if cl and cl.is_connected():
                    await cl.disconnect()
            except Exception as e:
                failed += 1
                if cl and cl.is_connected():
                    await cl.disconnect()
                print(f"[Error loading user {uid}]: {e}")

        print(f"Loaded {count} active userbot clients from MongoDB.")

        summary_lines = [
            "♻️ ╭──「 𝐁ᴏᴛ 𝐑ᴇsᴛᴀʀᴛᴇᴅ — 𝐔ꜱᴇʀʙᴏᴛꜱ 𝐑ᴇꜱᴛᴏʀᴇᴅ 」──╮",
            "│",
            f"├── ✅ ⇒ 𝐀ᴄᴛɪᴠᴇ: `{count}`" + ("\n│   " + "\n│   ".join(restored_names) if restored_names else ""),
        ]
        if revoked:
            summary_lines.append(f"├── 🔌 ⇒ 𝐑ᴇᴠᴏᴋᴇᴅ (ʀᴇᴍᴏᴠᴇᴅ): `{len(revoked)}`\n│   " + "\n│   ".join(revoked))
        if failed:
            summary_lines.append(f"├── ❌ ⇒ 𝐋ᴏᴀᴅ 𝐅ᴀɪʟᴇᴅ: `{failed}`")
        summary_lines.append("╰────────────────────────────╯")
        await log_to_channel("\n".join(summary_lines))
    except Exception as e:
        print(f"[Critical MongoDB Session Load Error]: {e}")
        await send_error_log(e, context="load_saved_sessions (Database Query)", force=True)

async def main():
    loop = asyncio.get_running_loop()
    loop.set_exception_handler(global_exception_handler)

    print("=" * 50)
    print("      ASHISH X HOSTER MULTI-USERBOT V5")
    print("=" * 50)

    await start_web_server()
    asyncio.create_task(self_ping_loop())

    try:
        await bot.start(bot_token=BOT_TOKEN)
        print("Main Telegram Bot is ONLINE.")
    except Exception as e:
        print(f"[Bot Start Fatal Error]: {e}")
        sys.exit(1)

    try:
        me = await bot.get_me()
        CACHED_BOT_INFO["username"] = me.username or "Ashishxophsjs_bot"
        CACHED_BOT_INFO["display_name"] = me.first_name or "ASHISH BOT"
    except Exception as e:
        await send_error_log(e, context="Get Bot Profile")

    await restore_media_from_db()
    await download_welcome_video()
    await download_force_join_photo()
    await prepare_rich_video_ref()
    await load_saved_sessions()
    print("All subsystems running perfectly.")

    asyncio.create_task(log_to_channel(f"⚡ **{BRAND} Server Re-deployed & Online!**"))
    await bot.run_until_disconnected()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
    except Exception as e:
        print(f"[Fatal Launch Error]: {e}")
