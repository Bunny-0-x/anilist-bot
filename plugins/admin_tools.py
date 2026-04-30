from pyrogram import Client, filters
from pyrogram.types import Message
from config import ADMINS
from database.database import anime_channels_col, synced_episodes_col
from pipeline.job_queue import get_redis

@Client.on_message(filters.command("reset") & filters.user(ADMINS))
async def reset_anime_cmd(client, message: Message):
    try:
        anilist_id = int(message.command[1])
    except (IndexError, ValueError):
        return await message.reply("⚠️ **Usage:** `/reset [AniList ID]`\nExample: `/reset 12345`")

    msg = await message.reply("🧹 Wiping legacy data...")

    # 1. Erase the split channel and episode history from Mongo Ledger
    anime_channels_col.delete_one({"anilist_id": anilist_id})
    synced_episodes_col.delete_many({"anilist_id": anilist_id})

    # 2. Shove it back into the Phantom Foreman's queue (Async)
    r = get_redis()
    await r.lpush("anilist:autosync:pending", str(anilist_id))

    await msg.edit(
        f"✅ **AniList ID {anilist_id} successfully wiped and re-queued!**\n\n"
        f"The Swarm is now rebuilding it and will properly merge it into the Root Season's channel.\n"
        f"🗑️ *You can now safely open your Telegram app and manually delete the old, separated channel.*"
    )
