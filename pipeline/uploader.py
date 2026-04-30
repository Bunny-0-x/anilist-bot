import asyncio
import os
import json
import logging
from PIL import Image
from pyrogram.enums import ParseMode
from pyrogram.errors import FloodWait
from helper_func import encode
from ui_templates import type_a
from database.database import ledger_episode_exists, ledger_get_channel, ledger_add_episode
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from pipeline.job_queue import get_redis
from config import DB_CHANNELS, PUBLIC_BOT_USERNAME
import random
try:
    from graphics import fetch_anime_by_title, create_thumbnail, download_image
except ImportError:
    from image import fetch_anime_by_title, create_thumbnail

log = logging.getLogger("Uploader")

async def upload_loop(bot):
    log.info("☁️ [Uploader] Strict Sequential Engine Online (X-Ray Active)...")
    r = get_redis()
    while True:
        try:
            # FIX: Await the async redis pop
            raw = await r.rpop("anilist:uploads:pending")
            if not raw:
                await asyncio.sleep(2)
                continue
    
            job = json.loads(raw)
            await _process_upload(bot, job, r)
        except Exception as e:
            log.error(f"[Uploader] Critical Loop Error: {e}")
            await asyncio.sleep(5)

async def _process_upload(bot, job: dict, r):
    anime, ep_num, quality = job["anime"], job["ep_num"], job["quality"]
    file_path, total_expected = job["file_path"], job["total_expected"]
    anilist_id, season = job.get("anilist_id", 0), job.get("season", 1)

    if ledger_episode_exists(anilist_id, season, ep_num):
        if os.path.exists(file_path): 
            try: os.remove(file_path)
            except: pass
        return

    if not os.path.exists(file_path):
        log.warning(f"[Uploader] File missing, dropping ghost job: {file_path}")
        return

    log.info(f"[Uploader] ☁️ Uploading: {anime} EP{ep_num} [{quality}]")
    
    thumb_path = None
    mkv_thumb_path = None
    
    try:
        cache_key = f"anilist:cache:anilist:{anilist_id}"
        # FIX: Await redis calls
        cached_info = await r.get(cache_key)
        anime_info = json.loads(cached_info) if cached_info else await fetch_anime_by_title(anime)
        if anime_info and not cached_info:
            await r.set(cache_key, json.dumps(anime_info), ex=86400)
            
        if anime_info:
            base_thumb = await create_thumbnail(anime_info['poster_url'], anime_info['title'], anime_info['genres'], anime_info['synopsis'], anime_info['episodes'], season=season)
            if base_thumb and os.path.exists(base_thumb):
                os.makedirs("./downloads/thumbnails", exist_ok=True)
                unique_thumb = f"./downloads/thumbnails/thumb_{anilist_id}_s{season}_e{ep_num}.jpg"
                os.rename(base_thumb, unique_thumb)
                thumb_path = unique_thumb

        raw_poster_path = f"./downloads/anilist_posters/{anilist_id}.jpg"
        
        if not os.path.exists(raw_poster_path) and anime_info and anime_info.get('poster_url'):
            os.makedirs("./downloads/anilist_posters", exist_ok=True)
            await download_image(anime_info['poster_url'], raw_poster_path)

        if os.path.exists(raw_poster_path):
            try:
                mkv_thumb_path = f"./downloads/anilist_posters/thumb_{anilist_id}.jpg"
                with Image.open(raw_poster_path) as img:
                    img = img.convert("RGB")
                    img.thumbnail((320, 320))
                    img.save(mkv_thumb_path, "JPEG", quality=85)
            except Exception as e:
                log.warning(f"[Uploader] MKV Thumb generation failed: {e}")
                mkv_thumb_path = None

        safe = anime.replace(":", "").replace("/", "")
        filename = f"{safe} S{season:02d} - {ep_num:02d} [{quality}] [Sub].mkv"
        size_mb = os.path.getsize(file_path) / 1024 / 1024

        chosen_db_vault = random.choice(DB_CHANNELS) if DB_CHANNELS else bot.db_channel.id

        retry_count = 0
        post = None
        while retry_count < 3:
            try:
                post = await bot.send_document(
                    chat_id=chosen_db_vault, document=file_path, file_name=filename,
                    caption=filename, thumb=mkv_thumb_path, disable_notification=True, parse_mode=ParseMode.HTML,
                )
                break
            except FloodWait as e:
                log.warning(f"⏳ [Uploader] Telegram FloodWait: Sleeping for {e.value}s")
                await asyncio.sleep(e.value + 2)
                retry_count += 1
        
        if not post:
            raise Exception("Max FloodWait retries exceeded or upload failed silently.")

        converted_id = post.id * abs(chosen_db_vault)
        link = f"https://t.me/{PUBLIC_BOT_USERNAME}?start={await encode(f'get-{converted_id}')}"
        
        agg_key = f"anilist:agg:{anilist_id}:{season}:{ep_num}"
        upload_data = {"quality": quality, "link": link, "size_mb": round(size_mb, 2)}
        
        # FIX: Await redis hash operations
        await r.hset(agg_key, quality, json.dumps(upload_data))
        await r.expire(agg_key, 7200)

        await _check_and_post(bot, job, agg_key, anilist_id, season, ep_num, total_expected, thumb_path, r)

        if os.path.exists(file_path): 
            try: os.remove(file_path)
            except: pass
      
    except Exception as e:
        log.error(f"[Uploader] ❌ Upload failed for {filename}: {e}")
        await r.lpush("anilist:uploads:pending", json.dumps(job))
    finally:
        if mkv_thumb_path and os.path.exists(mkv_thumb_path): 
            try: os.remove(mkv_thumb_path)
            except: pass

async def _check_and_post(bot, job: dict, agg_key: str, anilist_id: int, season: int, ep_num, total_expected: int, thumb_path: str, r):
    uploaded_raw = await r.hgetall(agg_key)
    current_count = len(uploaded_raw)
    
    log.info(f"📊 [Aggregator] {job['anime']} EP{ep_num} -> {current_count}/{total_expected} parts uploaded.")
    
    if current_count < total_expected: return
        
    ledger = ledger_get_channel(anilist_id)
    if not ledger: return
    channel_id = ledger["channel_id"]
    await bot.seed_peer(channel_id)

    log.info(f"🚪 [Waiting Room] {job['anime']} EP{ep_num} is fully assembled! Entering the queue...")

    uploaded = {q if isinstance(q, str) else q.decode('utf-8'): json.loads(v) for q, v in uploaded_raw.items()}
    sorted_quals = sorted(uploaded.keys(), key=lambda x: int(x.replace('p', '')), reverse=True)
    
    caption = type_a(title=job["anime"], status="RELEASING", season=season, episode=ep_num, audio="Japanese [Eng-Sub]", qualities=sorted_quals)
    raw_buttons = [{"text": f"{q} ↗️", "url": uploaded[q]["link"]} for q in sorted_quals]
    
    room_key = f"anilist:waiting_room:{anilist_id}:{season}"
    aesthetic_data = {"caption": caption, "buttons": raw_buttons, "thumb_path": thumb_path}
    
    await r.hset(room_key, str(ep_num), json.dumps(aesthetic_data))
    await r.delete(agg_key)
    
    next_ep_key = f"anilist:next_ep:{anilist_id}:{season}"
    if not await r.exists(next_ep_key):
        start_ep = job.get('offset', 0) + 1
        while ledger_episode_exists(anilist_id, season, start_ep):
            start_ep += 1
        await r.set(next_ep_key, start_ep)

    last_posted_ep = None

    while True:
        expected_ep_raw = await r.get(next_ep_key)
        if not expected_ep_raw: break
        expected_ep = int(expected_ep_raw)
        
        if await r.hexists(room_key, str(expected_ep)):
            log.info(f"🚀 [Telegram] Attempting to post S{season} EP{expected_ep}...")
            ep_raw = await r.hget(room_key, str(expected_ep))
            data = json.loads(ep_raw)
            markup_post = InlineKeyboardMarkup([[InlineKeyboardButton(b["text"], url=b["url"]) for b in data["buttons"]]])
            thumb_post = data.get("thumb_path")
            
            try:
                if thumb_post and os.path.exists(thumb_post):
                    await bot.send_photo(chat_id=channel_id, photo=thumb_post, caption=data["caption"], reply_markup=markup_post, parse_mode=ParseMode.HTML)
                else:
                    await bot.send_message(chat_id=channel_id, text=data["caption"], reply_markup=markup_post, parse_mode=ParseMode.HTML)
                
                ledger_add_episode(anilist_id, season, expected_ep, 0, 0)
                await r.hdel(room_key, str(expected_ep))
                if thumb_post and os.path.exists(thumb_post): 
                    try: os.remove(thumb_post)
                    except: pass
                
                last_posted_ep = expected_ep 
                await r.incr(next_ep_key)
                
                log.info(f"✅ [Uploader] Successfully posted S{season} EP{expected_ep}!")
                await asyncio.sleep(2) 
            except FloodWait as e:
                log.warning(f"⏳ [Uploader] FloodWait during channel post. Sleeping for {e.value}s")
                await asyncio.sleep(e.value + 2)
            except Exception as e:
                log.error(f"[Uploader] Post failed for EP{expected_ep}: {e}")
                await r.hdel(room_key, str(expected_ep))
                await r.incr(next_ep_key)
        else:
            log.info(f"🛑 [Waiting Room] Sequence paused. Waiting for EP{expected_ep} to finish downloading/uploading.")
            break

    if last_posted_ep is not None:
        try:
            new_title = f"{job['anime']} | Season {season} | Episode {last_posted_ep}"
            await bot.set_chat_title(chat_id=channel_id, title=new_title[:128])
            log.info(f"🏷️ [Uploader] Channel title updated to Episode {last_posted_ep}")
        except Exception as e:
            pass
