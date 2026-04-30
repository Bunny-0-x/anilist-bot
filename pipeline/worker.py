import asyncio
import os
import json
import logging
import signal
# FIX: Added push_job to imports
from pipeline.job_queue import pop_job, complete_job, fail_job, push_job, get_redis

log = logging.getLogger(__name__)
WORKER_ID     = os.environ.get("WORKER_ID", "w1")
SHUTDOWN_FLAG = False
GLOBAL_DL_SEM = asyncio.Semaphore(3)

def _handle_signal(sig, frame):
    global SHUTDOWN_FLAG
    log.info(f"[Worker {WORKER_ID}] Shutdown signal received...")
    SHUTDOWN_FLAG = True

async def run_worker():
    from scrapper import AnimePaheScraper
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT,  _handle_signal)

    log.info(f"[Worker {WORKER_ID}] Starting...")
    scraper = AnimePaheScraper()
    await scraper.start()

    async def safe_download(*args):
        async with GLOBAL_DL_SEM:
            return await scraper.download_stream(*args)

    try:
        while not SHUTDOWN_FLAG:
            # FIX: Awaiting pop_job
            job = await pop_job(timeout=5)
            if not job: continue

            anime, ep_num, url = job["anime"], job["ep_num"], job["url"]
            anilist_id, season = job.get("anilist_id"), job.get("season", 1)
            retry_count = job.get("retry_count", 0)

            if url.startswith("SEARCH:"):
                log.info(f"[Worker {WORKER_ID}] AniList-triggered: searching {anime} EP{ep_num}")
                episodes = await scraper.search_and_get_episodes(anime)
                if not episodes:
                    await fail_job(job, "Search returned no results")
                    continue
                
                ep_data = next((e for e in episodes if int(e["ep_num"]) == ep_num), None)
                if not ep_data:
                    # FIX: Dead-Letter Queue Logic vs Infinite Sleep
                    if retry_count >= 3:
                        await fail_job(job, f"EP{ep_num} not found after 3 retries. Dropping.")
                        continue
                        
                    log.warning(f"[Worker {WORKER_ID}] EP{ep_num} not found. Backing off.")
                    await fail_job(job, f"EP{ep_num} not found yet")
                    # Re-queue with incremented retry count. Let the supervisor handle delays, not the worker.
                    await push_job(anime, ep_num, url, anilist_id, season, retry_count=retry_count + 1)
                    continue
                url = ep_data["url"]
                job["url"] = url 

            log.info(f"[Worker {WORKER_ID}] Intercepting: {anime} EP{ep_num}")
            
            try:
                streams = await scraper.intercept_video_stream(url)
                if not streams:
                    await fail_job(job, "No streams intercepted")
                    continue

                log.info(f"[Worker {WORKER_ID}] Found {len(streams)} qualities.")

                tasks = []
                qualities_ordered = list(streams.keys())
                for q in qualities_ordered:
                    tasks.append(safe_download(streams[q], q, anime, ep_num))

                results = await asyncio.gather(*tasks, return_exceptions=True)

                total_mb = 0
                successful_uploads = 0
                last_successful_file = None

                for q, res in zip(qualities_ordered, results):
                    if isinstance(res, Exception) or not res or not os.path.exists(res):
                        log.error(f"[Worker {WORKER_ID}] Failed to download {q}")
                        continue
                    
                    size_mb = os.path.getsize(res) / 1024 / 1024
                    total_mb += size_mb
                    successful_uploads += 1
                    last_successful_file = res
                    
                    await _notify_bot(job, res, q, len(streams))

                if successful_uploads > 0:
                    await complete_job(job, file_path=last_successful_file, size_mb=total_mb, speed_mbps=0.0)
                else:
                    await fail_job(job, "All resolution downloads failed")

            except Exception as e:
                log.error(f"[Worker {WORKER_ID}] Job error: {e}")
                await fail_job(job, str(e))
    finally:
        await scraper.stop()
        log.info(f"[Worker {WORKER_ID}] Stopped cleanly.")

async def _notify_bot(job: dict, file_path: str, quality: str, total_expected: int):
    r = get_redis()
    payload = {
        **job, 
        "file_path": file_path, 
        "quality": quality, 
        "total_expected": total_expected
    }
    await r.lpush("anilist:uploads:pending", json.dumps(payload))
    log.info(f"[Worker {WORKER_ID}] Upload queued: {job['anime']} EP{job['ep_num']} [{quality}]")

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format=f"[%(asctime)s] [Worker {WORKER_ID}] %(levelname)s — %(message)s", datefmt="%H:%M:%S")
    asyncio.run(run_worker())
