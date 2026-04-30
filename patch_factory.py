import re

with open('userbot/factory.py', 'r') as f:
    code = f.read()

# Fix Redis lrange and lpush
code = code.replace(
    'pending = [v.decode() if isinstance(v, bytes) else str(v) for v in r.lrange("anilist:autosync:pending", 0, -1)]',
    'pending_raw = await r.lrange("anilist:autosync:pending", 0, -1)\n                    pending = [v.decode() if isinstance(v, bytes) else str(v) for v in pending_raw]'
)
code = code.replace('r.lpush("anilist:autosync:pending"', 'await r.lpush("anilist:autosync:pending"')
code = code.replace('push_job(anime_title=title', 'await push_job(anime_title=title')

with open('userbot/factory.py', 'w') as f:
    f.write(code)

print("✅ Userbot factory patched for Async Redis!")
