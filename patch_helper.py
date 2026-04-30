import re

with open('/root/anilist_bot/helper_func.py', 'r') as f:
    code = f.read()

new_func = """async def is_subscribed(filter, client, update):
    if not getattr(client, 'fsub_channels', []):
        return True
        
    user_id = update.from_user.id
    if user_id in ADMINS:
        return True
        
    # Loop through all dynamic FSub channels from the database
    for ch in client.fsub_channels:
        try:
            member = await client.get_chat_member(chat_id=ch["id"], user_id=user_id)
            if member.status not in [ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.MEMBER]:
                return False # Found in channel, but they left/were banned
        except Exception:
            # UserNotParticipant or ChatAdminRequired triggers this
            return False 
            
    return True"""

pattern = re.compile(r'async def is_subscribed\(filter, client, update\):.*?return True', re.DOTALL)
new_code = re.sub(pattern, lambda _: new_func, code, count=1)

with open('/root/anilist_bot/helper_func.py', 'w') as f:
    f.write(new_code)

print("✅ Gatekeeper successfully patched for Dynamic FSubs!")
