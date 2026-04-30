import re

with open('plugins/autopilot.py', 'r') as f:
    code = f.read()

# Fix the synchronous Redis calls
code = code.replace(
    'pending_list = [v.decode(\'utf-8\') if isinstance(v, bytes) else str(v) for v in r.lrange("anilist:autosync:pending", 0, -1)]',
    'pending_raw = await r.lrange("anilist:autosync:pending", 0, -1)\n        pending_list = [v.decode(\'utf-8\') if isinstance(v, bytes) else str(v) for v in pending_raw]'
)
code = code.replace(
    'r.lpush("anilist:autosync:pending", str(f_id))',
    'await r.lpush("anilist:autosync:pending", str(f_id))'
)

with open('plugins/autopilot.py', 'w') as f:
    f.write(code)
print("✅ autopilot.py patched for Async Redis!")
