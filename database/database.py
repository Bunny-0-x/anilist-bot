import pymongo
from config import DB_URI, DB_NAME

dbclient  = pymongo.MongoClient(DB_URI)
_db       = dbclient[DB_NAME]
user_data = _db["users"]
fsub_data = _db["fsub_channels"]

# NEW: MongoDB Collections for Anime Data
anime_channels_col = _db["anime_channels"]
synced_episodes_col = _db["synced_episodes"]

# NEW: Enforce Indexing and Uniqueness
synced_episodes_col.create_index(
    [("anilist_id", pymongo.ASCENDING), ("season", pymongo.ASCENDING), ("episode", pymongo.ASCENDING)],
    unique=True
)
anime_channels_col.create_index([("anilist_id", pymongo.ASCENDING)], unique=True)

def ledger_set_channel(anilist_id: int, title: str, channel_id: int, invite_link: str, bot_id: str = ""):
    anime_channels_col.update_one(
        {"anilist_id": anilist_id},
        {"$set": {
            "title": title, 
            "channel_id": channel_id, 
            "invite_link": invite_link, 
            "bot_id": bot_id, 
            "synced": 0
        }},
        upsert=True
    )

def ledger_get_channel(anilist_id: int):
    return anime_channels_col.find_one({"anilist_id": anilist_id})

def ledger_mark_synced(anilist_id: int, status: int = 1):
    anime_channels_col.update_one({"anilist_id": anilist_id}, {"$set": {"synced": status}})

def ledger_episode_exists(anilist_id: int, season: int, episode: int) -> bool:
    return synced_episodes_col.find_one({"anilist_id": anilist_id, "season": season, "episode": episode}) is not None

def ledger_add_episode(anilist_id: int, season: int, episode: int, dump_msg_id: int, sub_msg_id: int):
    try:
        synced_episodes_col.insert_one({
            "anilist_id": anilist_id,
            "season": season,
            "episode": episode,
            "dump_msg_id": dump_msg_id,
            "sub_msg_id": sub_msg_id
        })
    except pymongo.errors.DuplicateKeyError:
        pass # Gracefully handle race conditions

async def present_user(user_id: int) -> bool: return bool(user_data.find_one({"_id": user_id}))
async def add_user(user_id: int):
    if not await present_user(user_id): user_data.insert_one({"_id": user_id})

async def full_userbase() -> list[int]:
    return [d["_id"] for d in user_data.find()]

async def del_user(user_id: int):
    user_data.delete_one({"_id": user_id})

async def get_fsub_channels() -> list[dict]:
    return list(fsub_data.find({}))

async def add_fsub_channel(channel_id: int, invite_link: str = None, title: str = None):
    if not fsub_data.find_one({"_id": channel_id}):
        fsub_data.insert_one({"_id": channel_id, "invite_link": invite_link, "title": title})

async def update_fsub_link(channel_id: int, invite_link: str):
    fsub_data.update_one({"_id": channel_id}, {"$set": {"invite_link": invite_link}})

async def remove_fsub_channel(channel_id: int):
    fsub_data.delete_one({"_id": channel_id})
