#(©)Zyric Network

import asyncio
from config import BOT_TOKENS, DB_CHANNELS, OWNER_ID, LOGGER
from bot import Bot

log = LOGGER(__name__)
running_bots: dict[str, Bot] = {}

async def launch_bot(token: str, dump_channel: int, owner_id: int) -> Bot | None:
    try:
        b = Bot(token=token, db_channel_id=dump_channel, owner_id=owner_id)
        await b.start()
        running_bots[token] = b
        log.info(f"✅ Bot @{b.username} launched.")
        return b
    except Exception as e:
        log.warning(f"❌ Bot launch failed: {e}")
        return None

async def main():
    print("""
███████╗██╗   ██╗██████╗ ██╗ ██████╗
╚══███╔╝╚██╗ ██╔╝██╔══██╗██║██╔════╝
  ███╔╝  ╚████╔╝ ██████╔╝██║██║
 ███╔╝    ╚██╔╝  ██╔══██╗██║██║
███████╗   ██║   ██║  ██║██║╚██████╗
╚══════╝   ╚═╝   ╚═╝  ╚═╝╚═╝ ╚═════╝
    Zyric Network — Multi-Bot Swarm
""")
    
    # Give all bots a default fallback DB, but they will fetch from all DBs using Swarm Math
    primary_db = DB_CHANNELS[0] if DB_CHANNELS else 0
    
    log.info(f"Igniting {len(BOT_TOKENS)} bot(s) into the Swarm...")
    results = await asyncio.gather(*[
        launch_bot(token, primary_db, OWNER_ID)
        for token in BOT_TOKENS
    ], return_exceptions=True)

    alive = [r for r in results if isinstance(r, Bot)]
    log.info(f"🌐 {len(alive)}/{len(BOT_TOKENS)} bot(s) running perfectly.")

    if not alive:
        log.error("No bots launched. Exiting.")
        return

    await asyncio.Event().wait()   # Run forever

if __name__ == "__main__":
    asyncio.run(main())
