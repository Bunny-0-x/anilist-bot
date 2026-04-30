import asyncio
import os
import sys
import signal
import logging
from pipeline.job_queue import get_redis

log = logging.getLogger("Supervisor")
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s - %(message)s", datefmt="%H:%M:%S")

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
WORKER_SCRIPT = os.path.join(PROJECT_ROOT, "pipeline", "worker.py")
VENV_PYTHON = sys.executable

class Supervisor:
    def __init__(self, worker_count: int):
        self.worker_count = worker_count
        self.workers = {}
        self.shutdown_event = asyncio.Event()

    async def spawn_worker(self, wid: str):
        env = os.environ.copy()
        env["WORKER_ID"] = wid
        env["PYTHONPATH"] = PROJECT_ROOT
        
        proc = await asyncio.create_subprocess_exec(
            VENV_PYTHON, WORKER_SCRIPT,
            env=env,
            cwd=PROJECT_ROOT
        )
        self.workers[wid] = proc
        log.info(f"[Supervisor] Worker {wid} spawned (PID {proc.pid})")

    async def monitor_workers(self):
        """Watches for dead workers and resurrects them."""
        while not self.shutdown_event.is_set():
            for wid, proc in list(self.workers.items()):
                if proc.returncode is not None:
                    log.warning(f"⚠️ [Supervisor] Worker {wid} crashed (Exit code {proc.returncode}). Restarting...")
                    await self.spawn_worker(wid)
            await asyncio.sleep(5)

    async def report_metrics(self):
        """Live telemetry for your queues."""
        r = get_redis()
        while not self.shutdown_event.is_set():
            try:
                pending = await r.llen("anilist:jobs:pending")
                failed = await r.llen("anilist:jobs:failed")
                uploads = await r.llen("anilist:uploads:pending")
                
                if pending > 0 or failed > 0 or uploads > 0:
                    log.info(f"📊 [Queue Health] DLs Pending: {pending} | Uploads: {uploads} | Dead-Letter (Failed): {failed}")
            except Exception as e:
                log.error(f"[Metrics] Failed to fetch queue stats: {e}")
            
            await asyncio.sleep(60)

    async def start(self):
        self.sweep_ghost_files()

        for i in range(self.worker_count):
            await self.spawn_worker(f"w{i+1}")

        asyncio.create_task(self.monitor_workers())
        asyncio.create_task(self.report_metrics())

        await self.shutdown_event.wait()
        
        log.info("🛑 [Supervisor] Shutting down workers gracefully...")
        for wid, proc in self.workers.items():
            if proc.returncode is None:
                proc.terminate()
        
        for proc in self.workers.values():
            if proc.returncode is None:
                await proc.wait()
        log.info("✅ [Supervisor] All workers stopped. Exiting cleanly.")

    def sweep_ghost_files(self):
        log.info("🧹 [Supervisor] Sweeping Ghost Files...")
        import glob
        try:
            for ext in ["*.mkv", "*.ts", "*.mp4"]:
                for f in glob.glob(os.path.join(PROJECT_ROOT, "downloads", ext)):
                    os.remove(f)
                for f in glob.glob(os.path.join(PROJECT_ROOT, "downloads", "temp_ts", ext)):
                    os.remove(f)
        except Exception as e:
            log.warning(f"[Supervisor] Sweep failed: {e}")

def main():
    worker_count = int(os.environ.get("TG_BOT_WORKERS", 2))
    supervisor = Supervisor(worker_count)
    
    loop = asyncio.get_event_loop()
    
    def signal_handler():
        supervisor.shutdown_event.set()

    # Trap termination signals so workers don't get zombified
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, signal_handler)
        
    try:
        loop.run_until_complete(supervisor.start())
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
