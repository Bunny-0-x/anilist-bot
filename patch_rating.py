with open("/root/anilist_bot/graphics.py", "r") as f:
    text = f.read()

target = "'score':         round(media['averageScore'] / 10, 1) if media.get('averageScore') else 0.0,"
replacement = target + "\n                    'rating': f\"{media.get('averageScore')}%\" if media.get('averageScore') else \"N/A\","

if target in text and "'rating':" not in text:
    with open("/root/anilist_bot/graphics.py", "w") as f:
        f.write(text.replace(target, replacement))
    print("✅ Successfully patched graphics.py!")
else:
    print("⚠️ Patch not needed or target not found.")
