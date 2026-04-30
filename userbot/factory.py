import asyncio
import os
import aiohttp
from pyrogram import Client
from pyrogram.raw import functions, types as raw_types
from pyrogram.enums import ParseMode

from config import MAIN_CHANNEL_ID, LOGGER
from userbot.fleet import get_fleet
from anilist import fetch_anime

log = LOGGER(__name__)

# --- THE HIJACK PATCH ---
_original_fetch_anime = fetch_anime
async def fetch_anime_with_retry(anilist_id):
    for attempt in range(1, 6):
        try:
            res = await _original_fetch_anime(anilist_id)
            if res: return res
        except Exception: pass
        
        cooldown = 15 * attempt
        log.warning(f"⚠️ AniList Rate Limit Detected! Cooling down for {cooldown}s... (Attempt {attempt}/5)")
        await asyncio.sleep(cooldown)
    return None

fetch_anime = fetch_anime_with_retry
# ------------------------
from scrapper import AnimePaheScraper
from graphics import generate_thumbnail, fetch_poster_bytes, fetch_anime_by_title, create_thumbnail, download_image
from ui_templates import type_c
from database.database import ledger_get_channel, ledger_set_channel, ledger_mark_synced, ledger_episode_exists
from pipeline.job_queue import push_job, get_redis

async def get_franchise_details(anilist_id: int):
    current_id = anilist_id
    offset = 0
    root_id = current_id
    chain = set()
    query = '''query ($id: Int) { Media(id: $id, type: ANIME) { relations { edges { relationType node { id type format episodes } } } } }'''
    async with aiohttp.ClientSession() as session:
        while True:
            chain.add(current_id)
            try:
                async with session.post('https://graphql.anilist.co', json={'query': query, 'variables': {'id': current_id}}, timeout=10) as resp:
                    data = await resp.json()
                    relations = data.get('data', {}).get('Media', {}).get('relations', {}).get('edges', [])
                prequel_id = None
                prequel_eps = 0
                for edge in relations:
                    if edge['relationType'] in ['PREQUEL', 'PARENT'] and edge['node']['type'] == 'ANIME':
                        prequel_id = edge['node']['id']
                        prequel_eps = edge['node'].get('episodes') or 0
                        break
                if prequel_id and prequel_id not in chain:
                    offset += prequel_eps
                    current_id = prequel_id
                    root_id = prequel_id
                else:
                    break
            except Exception:
                break
    return root_id, offset

async def _build_full_chain(anilist_id: int) -> list[int]:
    chain = [anilist_id]
    current_id = anilist_id
    visited = set()
    query = '''query ($id: Int) { Media(id: $id, type: ANIME) { relations { edges { relationType node { id type format episodes } } } } }'''
    async with aiohttp.ClientSession() as session:
        while True:
            if current_id in visited: break
            visited.add(current_id)
            try:
                async with session.post('https://graphql.anilist.co', json={'query': query, 'variables': {'id': current_id}}, timeout=10) as resp:
                    data = await resp.json()
                    relations = data.get('data', {}).get('Media', {}).get('relations', {}).get('edges', [])
                prequel_id = None
                for edge in relations:
                    node = edge['node']
                    if edge['relationType'] in ['PREQUEL', 'PARENT'] and node['type'] == 'ANIME':
                        prequel_id = node['id']
                        break
                if prequel_id and prequel_id not in visited:
                    chain.insert(0, prequel_id)
                    current_id = prequel_id
                else:
                    break
            except Exception as e:
                log.warning(f"[ChainBuilder] Error at ID {current_id}: {e}")
                break
    return chain

class AutoFactory:
    def __init__(self, bot_client: Client):
        self.bot = bot_client
        self._fleet = None

    async def start_userbot(self):
        self._fleet = await get_fleet()
        log.info("[Factory] Fleet online.")

    async def stop_userbot(self):
        if self._fleet: await self._fleet.stop()

    async def _get_userbot(self) -> Client:
        return await self._fleet.next()

    async def _create_sub_channel(self, title: str, user: Client) -> tuple[int, str]:
        channel_title = f"{title} | Episodes"
        result = await user.invoke(functions.channels.CreateChannel(title=channel_title, about=f"Episode archive for {title} — Powered by Zyric Network", broadcast=True, megagroup=False))
        channel = result.chats[0]
        return int(f"-100{channel.id}"), channel_title

    async def _promote_bot_to_admin(self, channel_id: int, user: Client):
        bot_me = await self.bot.get_me()
        peer_ch = await user.resolve_peer(channel_id)
        peer_bot = await user.resolve_peer(bot_me.username)
        await user.invoke(functions.channels.EditAdmin(
            channel=peer_ch, user_id=peer_bot,
            admin_rights=raw_types.ChatAdminRights(change_info=True, post_messages=True, edit_messages=True, delete_messages=True, ban_users=False, invite_users=True, pin_messages=True, add_admins=False, anonymous=False, manage_call=False, other=True), rank="Zyric Bot"
        ))

    async def _get_or_create_channel(self, anilist_id: int, root_id: int, title: str, poster_url: str) -> dict:
        existing = ledger_get_channel(anilist_id)
        if existing: return existing

        user = await self._get_userbot()
        userbot_name = user.name

        root_ch = ledger_get_channel(root_id) if root_id != anilist_id else None

        if root_ch:
            channel_id = root_ch["channel_id"]
            invite_link = root_ch["invite_link"]
            userbot_name = root_ch.get("bot_id", userbot_name)
            log.info(f"[Factory] 🔗 Franchise Merge: Routing S2+ into existing Root Channel {channel_id}")
        else:
            channel_id, ch_title = await self._create_sub_channel(title, user)
            await self._promote_bot_to_admin(channel_id, user)

            poster_dir = './downloads/anilist_posters'
            os.makedirs(poster_dir, exist_ok=True)
            poster_path = f"{poster_dir}/{anilist_id}.jpg"
            try:
                downloaded = await download_image(poster_url, poster_path)
                if downloaded and os.path.exists(downloaded):
                    await user.set_chat_photo(chat_id=channel_id, photo=downloaded)
            except Exception: pass
            try: invite_link = await user.export_chat_invite_link(channel_id)
            except: invite_link = f"https://t.me/c/{str(channel_id).replace('-100', '')}/1"

        await asyncio.sleep(2)
        try:
            if hasattr(self.bot, 'seed_peer'): await self.bot.seed_peer(channel_id)
            else: await self.bot.get_chat(channel_id)
        except: pass

        poster_dir = './downloads/anilist_posters'
        poster_path = f"{poster_dir}/{anilist_id}.jpg"
        try:
            full_info = await fetch_anime_by_title(title)
            if full_info:
                safe_synopsis = full_info['synopsis'][:400] + "..."
                intro_text = f"<b>{full_info['title']}</b>\n\n▶️ <b>Genres:</b> {', '.join(full_info['genres'])}\n▶️ <b>Status:</b> {full_info['status']}\n▶️ <b>Episodes:</b> {full_info['episodes']}\n\n▶️ <b>Synopsis:</b> <i>{safe_synopsis}</i>"
                intro_thumb = await create_thumbnail(full_info['poster_url'], full_info['title'], full_info['genres'], full_info['synopsis'], full_info['episodes'])
                
                await self.bot.send_photo(chat_id=channel_id, photo=intro_thumb if intro_thumb and os.path.exists(intro_thumb) else poster_path, caption=intro_text)
                if intro_thumb and os.path.exists(intro_thumb): 
                    try: os.remove(intro_thumb)
                    except: pass
        except Exception as e: log.error(f"Intro Card failed: {e}")

        ledger_set_channel(anilist_id, title, channel_id, invite_link, bot_id=userbot_name)
        return {"anilist_id": anilist_id, "title": title, "channel_id": channel_id, "invite_link": invite_link, "synced": 0}

    async def _post_type_c_to_main(self, anime: dict, invite_link: str):
        from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton
        caption = type_c(title_en=anime["title_en"], title_ro=anime["title_ro"], genres=anime["genres"], fmt=anime["format"], rating=anime["rating"], status=anime["status"], start_date=anime["start_date"], end_date=anime["end_date"], duration=anime["duration"], episodes=anime["episodes"], synopsis=anime["synopsis"])
        buttons = InlineKeyboardMarkup([[InlineKeyboardButton("Download Episodes ↗️", url=invite_link)]])
        poster_bytes = await fetch_poster_bytes(anime["banner_url"] or anime["poster_url"])
        if poster_bytes: thumb = generate_thumbnail(poster_bytes=poster_bytes, title=anime["title_en"], genres=anime["genres"][:3], synopsis=anime["synopsis"], episode_num=anime["episodes"] or "?", output_filename=f"main_{anime['id']}.jpg")
        else: thumb = anime["poster_url"]
        try:
            if int(MAIN_CHANNEL_ID) == 0:
                log.warning("⚠️ [Factory] MAIN_CHANNEL_ID is 0! Skipping Main Channel post.")
            else:
                await self.bot.send_photo(chat_id=int(MAIN_CHANNEL_ID), photo=thumb, caption=caption, reply_markup=buttons, parse_mode=ParseMode.HTML)
                log.info(f"✅ [Factory] Successfully posted to Main Channel!")
        except Exception as e:
            log.error(f"❌ [Factory] Failed to post to Main Channel: {e}")
        finally:
            if isinstance(thumb, str) and os.path.exists(thumb): 
                try: os.remove(thumb)
                except: pass

    async def sync_anime(self, anilist_id: int, season: int = 1, audio: str = "Japanese [Eng-Sub]", status_callback=None):
        async def log_status(text: str):
            log.info(text)
            if status_callback: await status_callback(text)

        await log_status(f"[Factory] Starting sync for AniList ID {anilist_id}...")

        root_id, offset = await get_franchise_details(anilist_id)

        if root_id != anilist_id:
            full_chain = await _build_full_chain(anilist_id)
            await log_status(f"🔗 [Enforcer] Full franchise chain: {full_chain}")
            r = get_redis()
            missing = []

            for fid in full_chain:
                if fid == anilist_id: break 
                if not ledger_get_channel(fid): missing.append(fid)

            if missing:
                await log_status(f"⚠️ [Enforcer] Missing seasons detected: {missing}")
                await r.lpush("anilist:autosync:pending", str(anilist_id))
                for fid in reversed(missing):
                    pending_raw = await r.lrange("anilist:autosync:pending", 0, -1)
                    pending = [v.decode() if isinstance(v, bytes) else str(v) for v in pending_raw]
                    if str(fid) not in pending:
                        await r.lpush("anilist:autosync:pending", str(fid))
                await log_status(f"✅ [Enforcer] Re-queued in order: {missing + [anilist_id]}")
                return

        anime = await fetch_anime(anilist_id)
        if not anime: return await log_status("❌ AniList fetch failed.")

        title = anime["title_en"]
        await log_status(f"📋 Anime: {title} (Episode offset: {offset})")

        ch = await self._get_or_create_channel(anilist_id, root_id, title, anime["poster_url"])
        invite_link = ch["invite_link"]

        await log_status("🔍 Fetching AnimePahe episode list...")
        scraper = AnimePaheScraper()
        await scraper.start()
        try: episodes = await scraper.search_and_get_episodes(title)
        finally: await scraper.stop()

        if not episodes: return await log_status("❌ No episodes found on AnimePahe.")
        if len(episodes) > 200: return await log_status(f"⚠️ Skipping: {len(episodes)} episodes exceeds 200 hard limit.")

        queued_count = 0
        for ep_data in episodes:
            ep_num = int(ep_data["ep_num"])
            if ep_num <= offset: continue
            if ledger_episode_exists(anilist_id, season, ep_num): continue
            
            await push_job(anime_title=title, ep_num=ep_num, m3u8_url=ep_data["url"], anilist_id=anilist_id, season=season, offset=offset)
            queued_count += 1

        if queued_count > 0: await log_status(f"✅ Queued {queued_count} episodes! Workers downloading now.")
        else: await log_status("✅ All available episodes already synced.")

        ledger_mark_synced(anilist_id)
        await self._post_type_c_to_main(anime, invite_link)
