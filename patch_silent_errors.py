with open('/root/anilist_bot/userbot/factory.py', 'r') as f:
    code = f.read()

old_post = """        try: await self.bot.send_photo(chat_id=int(MAIN_CHANNEL_ID), photo=thumb, caption=caption, reply_markup=buttons, parse_mode=ParseMode.HTML)
        except Exception: pass
        finally:
            if isinstance(thumb, str) and os.path.exists(thumb): os.remove(thumb)"""

new_post = """        try:
            if int(MAIN_CHANNEL_ID) == 0:
                log.warning("⚠️ [Factory] MAIN_CHANNEL_ID is 0! Skipping Main Channel post.")
            else:
                await self.bot.send_photo(chat_id=int(MAIN_CHANNEL_ID), photo=thumb, caption=caption, reply_markup=buttons, parse_mode=ParseMode.HTML)
                log.info(f"✅ [Factory] Successfully posted to Main Channel!")
        except Exception as e:
            log.error(f"❌ [Factory] Failed to post to Main Channel: {e}")
        finally:
            if isinstance(thumb, str) and os.path.exists(thumb): os.remove(thumb)"""

code = code.replace(old_post, new_post)

with open('/root/anilist_bot/userbot/factory.py', 'w') as f:
    f.write(code)

print("✅ Factory patched! Silent errors have been exposed.")
