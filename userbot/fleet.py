import asyncio
from pyrogram import Client
from config import USERBOT_FLEET, LOGGER

log = LOGGER(__name__)

class UserbotFleet:
    def __init__(self):
        self.clients: list[Client] = []
        self._rr_index = 0
        self._lock = asyncio.Lock()

    async def start(self):
        for i, cfg in enumerate(USERBOT_FLEET):
            client = Client(
                name         = f"zyric_userbot_{i}",
                api_id       = cfg["api_id"],
                api_hash     = cfg["api_hash"],
                phone_number = cfg.get("phone"),
                session_string = cfg.get("session_string"),
                in_memory    = False # 🛡️ Required to save your session files!
            )
            try:
                await client.start()
                self.clients.append(client)
                me = await client.get_me()
                log.info(f"[Fleet] Userbot {i} started: @{me.username}")
            except Exception as e:
                log.warning(f"[Fleet] Userbot {i} failed to start: {e}")

        if not self.clients:
            raise RuntimeError("No userbots could be started!")
        log.info(f"[Fleet] {len(self.clients)} userbot(s) online.")

    async def stop(self):
        for client in self.clients:
            try: await client.stop()
            except Exception: pass

    async def next(self) -> Client:
        async with self._lock:
            client = self.clients[self._rr_index % len(self.clients)]
            self._rr_index += 1
            return client

_fleet: UserbotFleet | None = None

async def get_fleet() -> UserbotFleet:
    global _fleet
    if _fleet is None:
        _fleet = UserbotFleet()
        await _fleet.start()
    return _fleet
