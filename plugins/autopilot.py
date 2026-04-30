import asyncio
import logging
import aiohttp
from database.database import ledger_get_channel
from pipeline.job_queue import get_redis

log = logging.getLogger("Autopilot")

# THE ABSOLUTE BANLIST (One Piece, Detective Conan, Crayon Shin-chan)
BANNED_FRANCHISES = [21, 235, 966]

async def get_franchise_chain(session, anilist_id: int) -> list[int]:
    chain = [anilist_id]
    current_id = anilist_id
    query = '''
    query ($id: Int) {
      Media(id: $id, type: ANIME) {
        relations {
          edges { relationType node { id type format } }
        }
      }
    }
    '''
    while True:
        try:
            async with session.post('https://graphql.anilist.co', json={'query': query, 'variables': {'id': current_id}}, timeout=10) as resp:
                data = await resp.json()
                relations = data.get('data', {}).get('Media', {}).get('relations', {}).get('edges', [])
            prequel_id = None
            for edge in relations:
                if edge['relationType'] in ['PREQUEL', 'PARENT'] and edge['node']['type'] == 'ANIME':
                    prequel_id = edge['node']['id']
                    break
            if prequel_id and prequel_id not in chain:
                chain.insert(0, prequel_id)
                current_id = prequel_id
            else:
                break
        except Exception:
            break
    return chain

async def check_trending_airing():
    log.info("📡 [Radar] Pinging AniList for Top Trending & Airing Anime...")
    query = '''
    query {
      Page(page: 1, perPage: 20) {
        media(status: RELEASING, type: ANIME, sort: [TRENDING_DESC, POPULARITY_DESC]) {
          id title { english romaji } episodes
        }
      }
    }
    '''
    async with aiohttp.ClientSession() as session:
        try:
            async with session.post('https://graphql.anilist.co', json={'query': query}, timeout=15) as resp:
                data = await resp.json()
        except Exception as e:
            log.error(f"❌ [Radar] AniList API timeout: {e}")
            return

    if not data or 'data' not in data: return
    trending_anime = data['data']['Page']['media']
    r = get_redis()
    targets_queued = 0

    for anime in trending_anime:
        anilist_id = anime['id']
        title = anime['title']['english'] or anime['title']['romaji']
        episodes = anime.get('episodes') or 0

        if episodes > 200 or anilist_id in BANNED_FRANCHISES:
            log.warning(f"⚠️ [Radar] Skipping '{title}': Exceeds the 200-episode hard limit.")
            continue

        if ledger_get_channel(anilist_id): continue

        pending_raw = await r.lrange("anilist:autosync:pending", 0, -1)
        pending_list = [v.decode('utf-8') if isinstance(v, bytes) else str(v) for v in pending_raw]
        
        if str(anilist_id) in pending_list: continue

        log.info(f"🚨 [Radar] Target Acquired: {title}. Tracing franchise lineage...")
        franchise_chain = await get_franchise_chain(session, anilist_id)

        if len(franchise_chain) > 1:
            log.info(f"🔗 [Radar] Franchise detected! Order of operations: {franchise_chain}")

        for f_id in franchise_chain:
            # 🛡️ THE BACKDOOR PLUG 🛡️
            if f_id in BANNED_FRANCHISES:
                log.warning(f"🚫 [Radar] Blocked banned root franchise ID: {f_id} from entering queue.")
                continue

            if not ledger_get_channel(f_id) and str(f_id) not in pending_list:
                await r.lpush("anilist:autosync:pending", str(f_id))
                pending_list.append(str(f_id))
                targets_queued += 1

    log.info(f"🏁 [Radar] Scan complete. Sent {targets_queued} anime to Phantom Foreman in chronological order.")

async def radar_loop():
    log.info("🚀 Proactive AniList Engine (Franchise-Aware) Online.")
    while True:
        await check_trending_airing()
        log.info("💤 [Radar] Going dark for 60 minutes...")
        await asyncio.sleep(3600)
