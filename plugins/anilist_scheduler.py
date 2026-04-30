import asyncio
import logging
import time
import aiohttp
from database.database import ledger_episode_exists, ledger_get_channel, anime_channels_col
from pipeline.job_queue import push_job, get_redis

log = logging.getLogger("AiringWatcher")
ANILIST_URL = "https://graphql.anilist.co"

SCHEDULE_QUERY = """query ($page: Int, $from: Int, $to: Int) { Page(page: $page, perPage: 50) { pageInfo { hasNextPage } airingSchedules(airingAt_greater: $from, airingAt_lesser: $to, sort: TIME) { airingAt episode media { id title { english romaji } status episodes } } } }"""
TRACKED_AIRING_QUERY = """query ($ids: [Int]) { Page(page: 1, perPage: 50) { media(id_in: $ids, status: RELEASING, type: ANIME) { id title { english romaji } nextAiringEpisode { airingAt episode } } } }"""

async def _fetch_schedule(window_hours=48):
    now = int(time.time())
    future = now + (window_hours * 3600)
    results = []
    page = 1
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                async with session.post(ANILIST_URL, json={"query": SCHEDULE_QUERY, "variables": {"page": page, "from": now, "to": future}}, timeout=15) as resp:
                    if resp.status != 200: break
                    data = await resp.json()
                page_data = data.get("data", {}).get("Page", {})
                schedules = page_data.get("airingSchedules", [])
                for s in schedules:
                    media = s.get("media", {})
                    if not media: continue
                    results.append({"anilist_id": media["id"], "title": media["title"].get("english") or media["title"].get("romaji"), "episode": s["episode"], "airing_at": s["airingAt"], "status": media.get("status")})
                if not page_data.get("pageInfo", {}).get("hasNextPage"): break
                page += 1
                await asyncio.sleep(0.5)
            except Exception:
                break
    return results

async def _fetch_next_episodes_for_tracked():
    tracked = list(anime_channels_col.find({}, {"anilist_id": 1, "title": 1, "_id": 0}))
    if not tracked: return []
    ids = [t["anilist_id"] for t in tracked]
    results = []
    async with aiohttp.ClientSession() as session:
        for i in range(0, len(ids), 50):
            batch = ids[i:i+50]
            try:
                async with session.post(ANILIST_URL, json={"query": TRACKED_AIRING_QUERY, "variables": {"ids": batch}}, timeout=15) as resp:
                    if resp.status != 200: continue
                    data = await resp.json()
                medias = data.get("data", {}).get("Page", {}).get("media", [])
                for m in medias:
                    nae = m.get("nextAiringEpisode")
                    if not nae: continue
                    if nae["airingAt"] <= int(time.time()):
                        results.append({"anilist_id": m["id"], "title": m["title"].get("english") or m["title"].get("romaji"), "episode": nae["episode"], "airing_at": nae["airingAt"]})
            except Exception: pass
            await asyncio.sleep(0.5)
    return results

async def process_aired_episodes(r):
    upcoming = await _fetch_schedule(window_hours=2)
    tracked_new = await _fetch_next_episodes_for_tracked()
    all_candidates = upcoming + tracked_new
    now = int(time.time())
    queued = 0

    for item in all_candidates:
        anilist_id, title, episode, airing_at = item["anilist_id"], item["title"], item["episode"], item["airing_at"]
        if airing_at > now or ledger_episode_exists(anilist_id, 1, episode): continue
      
        ledger = ledger_get_channel(anilist_id)
        if not ledger:
            pending_raw = await r.lrange("anilist:autosync:pending", 0, -1)
            pending = [v.decode() if isinstance(v, bytes) else str(v) for v in pending_raw]
            if str(anilist_id) not in pending:
                await r.lpush("anilist:autosync:pending", str(anilist_id))
                log.info(f"[AiringWatcher] New anime queued for channel creation: {title}")
            continue

        job_key = f"anilist:airing:queued:{anilist_id}:{episode}"
        if await r.exists(job_key): continue
        
        await push_job(anime_title=title, ep_num=episode, m3u8_url=f"SEARCH:{title}", anilist_id=anilist_id, season=1)
        await r.setex(job_key, 86400, "1")
        log.info(f"🆕 [AiringWatcher] Queued new episode: {title} EP{episode}")
        queued += 1

    if queued: log.info(f"✅ [AiringWatcher] {queued} new episode(s) queued.")

async def airing_watcher_loop():
    log.info("📡 [AiringWatcher] AniList Episode Radar Online (checks every 15 min)")
    r = get_redis()
    while True:
        try: await process_aired_episodes(r)
        except Exception as e: log.error(f"[AiringWatcher] Loop error: {e}")
        await asyncio.sleep(900)
