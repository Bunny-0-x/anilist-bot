#(©)Zyric Network

import asyncio
from pyrogram import Client, filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
from pyrogram.errors import FloodWait

from bot import Bot
from config import ADMINS, START_MSG, START_PIC, FORCE_MSG, PROTECT_CONTENT, JOIN_REQUEST_ENABLE, DB_CHANNELS
from helper_func import subscribed, decode, get_messages
from database.database import add_user, present_user
from ui_templates import type_b_warning, type_b_deleted
from config import AUTO_DELETE_SECONDS

@Bot.on_message(filters.command("start") & filters.private & subscribed)
async def start_command(client: Bot, message: Message):
    uid = message.from_user.id
    if not await present_user(uid):
        await add_user(uid)

    text = message.text
    if len(text) > 7:
        try:
            base64_string = text.split(" ", 1)[1]
        except IndexError:
            return

        string   = await decode(base64_string)
        argument = string.split("-")

        # FIX: Swarm Math reverse-calculation. Find which vault cleanly divides the encoded ID.
        if len(argument) == 2:
            try:
                encoded_id = int(argument[1])
                target_vault = None
                msg_id = None
                
                # Deduce the vault!
                for vault_id in DB_CHANNELS:
                    if encoded_id % abs(vault_id) == 0:
                        msg_id = encoded_id // abs(vault_id)
                        target_vault = vault_id
                        break
                
                # Fallback if DB_CHANNELS misconfigured
                if not target_vault:
                    target_vault = client.db_channel.id
                    msg_id = encoded_id // abs(target_vault)
                    
                ids = [msg_id]
            except Exception:
                return
        else:
            return

        wait_msg = await message.reply("Wait A Sec..")
        try:
            # We temporarily swap the bot's target db_channel ID for the fetch to work
            original_db = client.db_channel.id
            client.db_channel.id = target_vault
            messages = await get_messages(client, list(ids))
            client.db_channel.id = original_db # Restore it immediately
        except Exception:
            await message.reply("Something went wrong..!")
            return
        await wait_msg.delete()

        file_warning_pairs = []   

        for msg in messages:
            caption = msg.caption.html if msg.caption else ""

            try:
                file_msg = await msg.copy(
                    chat_id=uid,
                    caption=caption,
                    parse_mode=ParseMode.HTML,
                    reply_markup=None,
                    protect_content=PROTECT_CONTENT
                )
            except FloodWait as e:
                await asyncio.sleep(e.value)
                file_msg = await msg.copy(
                    chat_id=uid,
                    caption=caption,
                    parse_mode=ParseMode.HTML,
                    reply_markup=None,
                    protect_content=PROTECT_CONTENT
                )
            except Exception:
                continue

            warn_msg = await client.send_message(
                chat_id=uid,
                text=type_b_warning(),
                parse_mode=ParseMode.MARKDOWN
            )
            file_warning_pairs.append((file_msg, warn_msg))
            await asyncio.sleep(0.5)

        if file_warning_pairs:
            asyncio.create_task(
                _auto_delete(client, uid, file_warning_pairs)
            )
        return

    reply_markup = InlineKeyboardMarkup([[
        InlineKeyboardButton("😊 About Me", callback_data="about"),
        InlineKeyboardButton("🔒 Close",    callback_data="close")
    ]])
    fmt = dict(
        first    = message.from_user.first_name,
        last     = message.from_user.last_name,
        username = None if not message.from_user.username else "@" + message.from_user.username,
        mention  = message.from_user.mention,
        id       = message.from_user.id,
    )
    if START_PIC:
        await message.reply_photo(
            photo=START_PIC, caption=START_MSG.format(**fmt),
            reply_markup=reply_markup, quote=True
        )
    else:
        await message.reply_text(
            text=START_MSG.format(**fmt), reply_markup=reply_markup,
            disable_web_page_preview=True, quote=True
        )

async def _auto_delete(client: Bot, chat_id: int, pairs: list):
    await asyncio.sleep(AUTO_DELETE_SECONDS)
    for file_msg, warn_msg in pairs:
        try:
            await client.delete_messages(chat_id=chat_id, message_ids=[file_msg.id, warn_msg.id])
        except Exception:
            pass
        try:
            await client.send_message(chat_id=chat_id, text=type_b_deleted())
        except Exception:
            pass
        await asyncio.sleep(0.3)

@Bot.on_message(filters.command("start") & filters.private)
async def not_joined(client: Bot, message: Message):
    if not client.fsub_channels:
        return await message.reply("No force-sub channels configured.")
        
    fsub_id = client.fsub_channels[0]["id"]
    
    if JOIN_REQUEST_ENABLE:
        invite = await client.create_chat_invite_link(chat_id=fsub_id, creates_join_request=True)
        btn_url = invite.invite_link
    else:
        btn_url = client.invitelink if hasattr(client, "invitelink") else "#"

    buttons = []
    for ch in client.fsub_channels:
        buttons.append([InlineKeyboardButton(f"Join {ch['title']} 📢", url=ch["invite_link"])])

    try:
        buttons.append([InlineKeyboardButton("Try Again 🔄", url=f"https://t.me/{client.username}?start={message.command[1]}")])
    except IndexError:
        pass

    fmt = dict(
        first=message.from_user.first_name, last=message.from_user.last_name,
        username=None if not message.from_user.username else "@" + message.from_user.username,
        mention=message.from_user.mention, id=message.from_user.id,
    )

    if START_PIC:
        await message.reply_photo(
            photo=START_PIC, caption=FORCE_MSG.format(**fmt),
            reply_markup=InlineKeyboardMarkup(buttons), quote=True
        )
    else:
        await message.reply(
            text=FORCE_MSG.format(**fmt), reply_markup=InlineKeyboardMarkup(buttons),
            quote=True, disable_web_page_preview=True
        )
