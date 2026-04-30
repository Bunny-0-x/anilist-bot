import re

# Patch anilist_scheduler.py
with open('plugins/anilist_scheduler.py', 'r') as f:
    code = f.read()

code = code.replace(
    'pending = [v.decode() if isinstance(v, bytes) else str(v) for v in r.lrange("anilist:autosync:pending", 0, -1)]',
    'pending_raw = await r.lrange("anilist:autosync:pending", 0, -1)\n            pending = [v.decode() if isinstance(v, bytes) else str(v) for v in pending_raw]'
)
code = code.replace('r.lpush("anilist:autosync:pending", str(anilist_id))', 'await r.lpush("anilist:autosync:pending", str(anilist_id))')
code = code.replace('if r.exists(job_key): continue', 'if await r.exists(job_key): continue')
code = code.replace('push_job(anime_title=title', 'await push_job(anime_title=title')
code = code.replace('r.setex(job_key, 86400, "1")', 'await r.setex(job_key, 86400, "1")')

# Also fix the sqlite3 direct import in _fetch_next_episodes_for_tracked
# We map it to Mongo now.
mongo_fetch = """async def _fetch_next_episodes_for_tracked():
    from database.database import anime_channels_col
    tracked = list(anime_channels_col.find({}, {"anilist_id": 1, "title": 1, "_id": 0}))
    if not tracked: return []
    ids = [t["anilist_id"] for t in tracked]"""
code = re.sub(r'async def _fetch_next_episodes_for_tracked\(\):.*?ids = \[t\["anilist_id"\] for t in tracked\]', mongo_fetch, code, flags=re.DOTALL)

with open('plugins/anilist_scheduler.py', 'w') as f:
    f.write(code)


# Patch autoupdater.py
with open('plugins/autoupdater.py', 'r') as f:
    code_up = f.read()

code_up = code_up.replace('push_job(anime_title=title', 'await push_job(anime_title=title')
mongo_fetch_up = """def get_tracked_anime():
    from database.database import anime_channels_col
    return list(anime_channels_col.find({}, {"anilist_id": 1, "title": 1, "_id": 0}))"""
code_up = re.sub(r'def get_tracked_anime\(\):.*?return tracked', mongo_fetch_up, code_up, flags=re.DOTALL)

with open('plugins/autoupdater.py', 'w') as f:
    f.write(code_up)

print("✅ Schedulers patched for Async Redis & Mongo Migration!")
