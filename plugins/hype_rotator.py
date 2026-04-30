import asyncio
import logging
import re
import aiohttp
from pyrogram.raw import functions
from pyrogram.errors import FloodWait, UsernameInvalid, UsernameOccupied
from userbot.fleet import get_fleet
from database.database import anime_channels_col

log = logging.getLogger("HypeRotator")
ANILIST_URL = "https://graphql.anilist.co"

def generate_username(title: str, anilist_id: int) -> str:
    safe_title = re.sub(r'[^a-zA-Z0-9]', '', title.lower())[:15]
    return f"{safe_title}_{anilist_id}_zyric"

async def get_trending_and_releasing() -> list[int]:
    query = '''query { Page(page: 1, perPage: 50) { media(status: RELEASING, type: ANIME, sort: [TRENDING_DESC, POPULARITY_DESC]) { id } } }'''
    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(ANILIST_URL, json={"query": query}, timeout=15) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()
                if not data: return []
                return [m['id'] for m in data.get('data', {}).get('Page', {}).get('media', [])]
        except Exception as e:
            log.error(f"[Rotator] AniList fetch failed: {e}")
            return []

async def rotate_channels():
    log.info("🌪️ [Rotator] Evaluating channel hype and adjusting public usernames...")
    hot_anime_ids = await get_trending_and_releasing()
    fleet = await get_fleet()
    
    # 1. Fetch cleanly from Mongo
    all_channels = list(anime_channels_col.find({"bot_id": {"$ne": ""}}))

    bot_groups = {}
    for ch in all_channels:
        bot_groups.setdefault(ch["bot_id"], []).append(dict(ch))

    for bot_name, channels in bot_groups.items():
        userbot = next((c for c in fleet.clients if c.name == bot_name), None)
        if not userbot: continue

        for ch in channels:
            ch["rank"] = 0 if ch["anilist_id"] in hot_anime_ids else 1
        
        channels.sort(key=lambda x: x["rank"])
        top_10 = channels[:10]
        downgraded = channels[10:]

        for ch in downgraded:
            try:
                peer = await userbot.resolve_peer(ch["channel_id"])
                await userbot.invoke(functions.channels.UpdateUsername(channel=peer, username=""))
                log.info(f"🔻 [Rotator] Downgraded to Private: {ch['title']}")
                await asyncio.sleep(2)
            except Exception: pass

        for ch in top_10:
            if ch["rank"] != 0: continue
            target_username = generate_username(ch["title"], ch["anilist_id"])
            try:
                peer = await userbot.resolve_peer(ch["channel_id"])
                await userbot.invoke(functions.channels.UpdateUsername(channel=peer, username=target_username))
                log.info(f"🌟 [Rotator] Upgraded to Public: @{target_username}")
                await asyncio.sleep(5)
            except FloodWait as e:
                log.warning(f"⏳ [Rotator] FloodWait: {e.value}s. Skipping further changes for {bot_name}.")
                break
            except Exception: pass 

async def hype_rotator_loop():
    log.info("🌪️ Hype Rotator Engine Online (Runs every 6 hours).")
    await asyncio.sleep(60)
    while True:
        try: await rotate_channels()
        except Exception as e: log.error(f"[Rotator] Loop crashed: {e}")
        await asyncio.sleep(21600) 
