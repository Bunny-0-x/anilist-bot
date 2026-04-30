import asyncio
from pyrogram import Client, filters
from pyrogram.types import Message
from pyrogram.errors import ChatAdminRequired
from database.database import add_fsub_channel, remove_fsub_channel, get_fsub_channels
from config import ADMINS
from bot import Bot

@Client.on_message(filters.command("addfsub") & filters.user(ADMINS))
async def add_fsub_cmd(client: Bot, message: Message):
    try:
        channel_id = int(message.command[1])
    except (IndexError, ValueError):
        return await message.reply("⚠️ **Usage:** `/addfsub -100123456789`\nMake sure to include the -100!")

    msg = await message.reply("⏳ Checking channel permissions...")
    try:
        chat = await client.get_chat(channel_id)
        invite_link = chat.invite_link or await client.export_chat_invite_link(channel_id)
        
        await add_fsub_channel(channel_id, invite_link, chat.title)
        await client.load_fsub_channels() # 🔄 Dynamically refreshes the bot's memory instantly!
        
        await msg.edit(f"✅ **Success!**\nUsers must now join **{chat.title}** to use the bot.")
    except ChatAdminRequired:
        await msg.edit("❌ **Failed:** The bot must be promoted to Admin in that channel first to generate an invite link.")
    except Exception as e:
        await msg.edit(f"❌ **Error:** `{e}`")

@Client.on_message(filters.command("delfsub") & filters.user(ADMINS))
async def del_fsub_cmd(client: Bot, message: Message):
    try:
        channel_id = int(message.command[1])
    except (IndexError, ValueError):
        return await message.reply("⚠️ **Usage:** `/delfsub -100123456789`")

    await remove_fsub_channel(channel_id)
    await client.load_fsub_channels() # 🔄 Refresh memory
    await message.reply(f"🗑️ Successfully unlinked `{channel_id}` from the Force Sub requirements.")

@Client.on_message(filters.command("listfsub") & filters.user(ADMINS))
async def list_fsub_cmd(client: Bot, message: Message):
    if not client.fsub_channels:
        return await message.reply("No Force Sub channels are currently active.")
    
    text = "📢 **Active Force Sub Channels:**\n\n"
    for ch in client.fsub_channels:
        text += f"• **{ch['title']}** (`{ch['id']}`)\n"
        
    await message.reply(text)
