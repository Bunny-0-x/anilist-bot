import re

with open('scrapper.py', 'r') as f:
    code = f.read()

new_cleanup = """def _check_and_clean_disk():
    \"\"\"Auto-delete oldest downloads if disk exceeds MAX_DISK_GB, protecting active files.\"\"\"
    import time
    try:
        files = []
        for dp, _, fnames in os.walk(DOWNLOAD_DIR):
            for fn in fnames:
                fp = os.path.join(dp, fn)
                files.append((os.path.getmtime(fp), fp, os.path.getsize(fp)))
        total_gb = sum(f[2] for f in files) / 1024 ** 3
        now = time.time()
        
        if total_gb > MAX_DISK_GB:
            log.warning(f"[Disk] {total_gb:.1f}GB used — auto-cleaning old files...")
            files.sort()  # oldest first
            for mtime, fp, size in files:
                if total_gb <= MAX_DISK_GB * 0.8:
                    break
                # FIX: Never delete files younger than 2 hours to protect active downloads!
                if now - mtime > 7200: 
                    try:
                        os.remove(fp)
                        total_gb -= size / 1024 ** 3
                        log.info(f"[Disk] Deleted {fp}")
                    except Exception:
                        pass
    except Exception as e:
        log.warning(f"[Disk] Cleanup error: {e}")"""

pattern = re.compile(r'def _check_and_clean_disk\(\):.*?log\.warning\(f"\[Disk\] Cleanup error: \{e\}"\)', re.DOTALL)
new_code = re.sub(pattern, lambda _: new_cleanup, code)

with open('scrapper.py', 'w') as f:
    f.write(new_code)
print("✅ scrapper.py successfully patched with Disk Protection!")
