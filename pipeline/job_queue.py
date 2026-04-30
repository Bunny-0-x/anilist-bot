import json
import hashlib
import redis.asyncio as redis

_redis_client = None

def get_redis():
    global _redis_client
    if _redis_client is None:
        # NEW: Using redis.asyncio to prevent blocking the event loop
        _redis_client = redis.Redis(host="localhost", port=6379, db=0, decode_responses=True)
    return _redis_client

def _generate_job_id(anilist_id: int, season: int, ep_num: int) -> str:
    return hashlib.md5(f"{anilist_id}:{season}:{ep_num}".encode()).hexdigest()

async def push_job(anime_title: str, ep_num: int, m3u8_url: str, anilist_id: int, season: int = 1, offset: int = 0, retry_count: int = 0):
    job_id = _generate_job_id(anilist_id, season, ep_num)
    r = get_redis()
    
    # NEW: Idempotency Lock. Prevents queuing duplicates.
    if not await r.setnx(f"lock:job:{job_id}", "1"):
        return False 
    
    await r.expire(f"lock:job:{job_id}", 86400) # 24h fallback expiry

    job = {
        "job_id": job_id, "anime": anime_title, "ep_num": ep_num, "url": m3u8_url,
        "anilist_id": anilist_id, "season": season, "offset": offset, "status": "pending",
        "retry_count": retry_count
    }
    await r.lpush("anilist:jobs:pending", json.dumps(job))
    return True

async def pop_job(timeout: int = 5) -> dict:
    # NEW: Awaiting the blocking pop so it yields to the async loop
    raw = await get_redis().brpop("anilist:jobs:pending", timeout=timeout)
    return json.loads(raw[1]) if raw else None

async def complete_job(job: dict, file_path: str, size_mb: float, speed_mbps: float):
    job.update({"status": "completed", "file_path": file_path, "size_mb": size_mb})
    r = get_redis()
    await r.lpush("anilist:jobs:completed", json.dumps(job))
    await r.delete(f"lock:job:{job.get('job_id')}") # Free the lock

async def fail_job(job: dict, reason: str):
    job.update({"status": "failed", "error": reason})
    r = get_redis()
    await r.lpush("anilist:jobs:failed", json.dumps(job))
    await r.delete(f"lock:job:{job.get('job_id')}") # Free the lock so it can be re-queued later
