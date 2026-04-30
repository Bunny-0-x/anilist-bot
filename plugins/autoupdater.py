import asyncio
import logging
from database.database import ledger_episode_exists, anime_channels_col
from pipeline.job_queue import push_job
from scrapper import AnimePaheScraper

log = logging.getLogger("Autoupdater")

def get_tracked_anime():
    return list(anime_channels_col.find({}, {"anilist_id": 1, "title": 1, "_id": 0}))

async def check_for_new_episodes():
    tracked = get_tracked_anime()
    if not tracked: return

    log.info(f"🔄 [Updater] Checking {len(tracked)} anime for new episodes...")
    scraper = AnimePaheScraper()
    await scraper.start()

    for anime in tracked:
        anilist_id, title = anime.get('anilist_id'), anime.get('title')
        if not anilist_id or not title: continue
        
        try:
            episodes = await scraper.search_and_get_episodes(title)
            if not episodes: continue

            new_count = 0
            for ep_data in episodes:
                ep_num = int(ep_data["ep_num"])
                if not ledger_episode_exists(anilist_id, 1, ep_num):
                    log.info(f"🚨 [Updater] NEW EPISODE: {title} EP{ep_num}")
                    await push_job(anime_title=title, ep_num=ep_num, m3u8_url=ep_data["url"], anilist_id=anilist_id, season=1)
                    new_count += 1
            if new_count > 0:
                log.info(f"✅ [Updater] Queued {new_count} new episodes for {title}.")
        except Exception as e:
            log.error(f"[Updater] Error checking {title}: {e}")
        await asyncio.sleep(4) 

    await scraper.stop()
    log.info("🏁 [Updater] Sweep complete.")

async def autoupdater_loop():
    log.info("🔄 Autoupdater Engine Online (Runs every 12 hours).")
    await asyncio.sleep(120) # Brief delay on startup so it doesn't slam the network immediately
    while True:
        try:
            await check_for_new_episodes()
        except Exception as e:
            log.error(f"[Updater] Loop crashed: {e}")
        await asyncio.sleep(43200) # 12 hours
