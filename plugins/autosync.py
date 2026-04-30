import asyncio
import logging
from pipeline.job_queue import get_redis
from userbot.factory import AutoFactory

log = logging.getLogger("Foreman")

async def dummy_status(text: str):
    pass

async def autosync_loop(bot):
    log.info("[AutoSync] Phantom Foreman listening for autopilot targets...")
    r = get_redis()
    
    factory = AutoFactory(bot)
    await factory.start_userbot()
    
    while True:
        try:
            # FIX: Await Redis commands
            pending_jobs = await r.llen("anilist:jobs:pending")
            pending_uploads = await r.llen("anilist:uploads:pending")
            
            if pending_jobs > 0 or pending_uploads > 0:
                await asyncio.sleep(10)
                continue

            # FIX: Await pop
            raw_target = await r.rpop("anilist:autosync:pending")
            if not raw_target:
                await asyncio.sleep(5)
                continue

            target_id = int(raw_target)
            log.info(f"[AutoSync] 🎯 Target acquired! ID: {target_id}")
            log.info("[AutoSync] 🚧 LOCKING PIPELINE: Processing ONE anime entirely before moving on.")
            
            await factory.sync_anime(target_id, 1, "Japanese [Eng-Sub]", dummy_status)
            
            await asyncio.sleep(10) 

        except Exception as e:
            log.error(f"[AutoSync] Loop Error: {e}")
            await asyncio.sleep(5)
