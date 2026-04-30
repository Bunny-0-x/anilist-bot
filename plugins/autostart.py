import asyncio
import logging
from pyrogram import Client, filters

from pipeline.uploader import upload_loop
from plugins.autosync import autosync_loop
from plugins.autopilot import radar_loop
from plugins.anilist_scheduler import airing_watcher_loop
from plugins.hype_rotator import hype_rotator_loop

_loops_started = False
log = logging.getLogger(__name__)

@Client.on_message(filters.all, group=-999)
async def auto_start_loops(client, message):
    global _loops_started
    if not _loops_started:
        _loops_started = True
        log.info("🚀 Igniting the Zyric Network Swarm...")

        asyncio.create_task(upload_loop(client))
        asyncio.create_task(autosync_loop(client))
        asyncio.create_task(radar_loop())
        asyncio.create_task(airing_watcher_loop())
        asyncio.create_task(hype_rotator_loop())
