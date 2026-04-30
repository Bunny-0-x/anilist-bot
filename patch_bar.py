import re

with open('/root/anilist_bot/scrapper.py', 'r') as f:
    code = f.read()

new_func = """    def _yt_dlp_download(self, url: str, out_path: str, use_aria2: bool) -> bool:
        import yt_dlp
        import time
        import re
        
        last_log_time = [0]
        
        def progress_hook(d):
            if d['status'] == 'downloading':
                now = time.time()
                if now - last_log_time[0] > 4.0:
                    downloaded = d.get('downloaded_bytes', 0)
                    total = d.get('total_bytes') or d.get('total_bytes_estimate', 0)
                    speed_str = d.get('_speed_str', '~').strip()
                    # Strip ANSI color codes from yt-dlp output
                    speed_str = re.sub(r'\\x1b\\[[0-9;]*m', '', speed_str)
                    
                    p = (downloaded / total * 100) if total > 0 else 0
                    percent_str = f"{p:.1f}%"
                    
                    filled = int(20 * (p / 100))
                    bar = '█' * filled + '░' * (20 - filled)
                    log.info(f"[Download] [{bar}] {percent_str} | Speed: {speed_str}")
                    last_log_time[0] = now

        ydl_opts = {
            "format":       "bestvideo+bestaudio/best",
            "outtmpl":      out_path,
            "concurrent_fragment_downloads": 25,
            "retries":      5,
            "quiet":        True,
            "noprogress":   True,
            "no_warnings":  True,
            "progress_hooks": [progress_hook],
            "cookiefile":   COOKIE_FILE if os.path.exists(COOKIE_FILE) else None,
            "http_headers": {
                "Referer":    "https://kwik.cx/",
                "Origin":     "https://kwik.cx",
                "User-Agent": self._ua,
            }
        }
        
        log.info("[yt-dlp] Native Multiplexing Engine Online")

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
            ok = os.path.exists(out_path) and os.path.getsize(out_path) > 10_000
            if ok:
                log.info(f"[yt-dlp] OK — {os.path.getsize(out_path)//1024//1024}MB")
            return ok
        except Exception as e:
            log.warning(f"[yt-dlp] Error: {e}")
            return False"""

pattern = re.compile(r'    def _yt_dlp_download\(self, url: str, out_path: str, use_aria2: bool\) -> bool:.*?            return False', re.DOTALL)

# The fix: lambda completely bypasses regex replacement parsing!
new_code = re.sub(pattern, lambda _: new_func, code)

with open('/root/anilist_bot/scrapper.py', 'w') as f:
    f.write(new_code)
print("✅ scrapper.py successfully patched with custom progress bar!")
