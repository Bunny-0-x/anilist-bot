import asyncio
import aiohttp
import re
import os
import urllib.request
from PIL import Image, ImageDraw, ImageFont, ImageFilter

# ── Dirs & Fonts ──────────────────────────────────────────────────────────────
THUMB_DIR = './downloads/thumbnails'
os.makedirs(THUMB_DIR, exist_ok=True)

FONT_BLACK  = f"{THUMB_DIR}/Montserrat-Black.ttf"
FONT_BOLD   = f"{THUMB_DIR}/Montserrat-Bold.ttf"
FONT_MEDIUM = f"{THUMB_DIR}/Montserrat-Medium.ttf"

for _path, _url in {
    FONT_BLACK:  "https://github.com/JulietaUla/Montserrat/raw/master/fonts/ttf/Montserrat-Black.ttf",
    FONT_BOLD:   "https://github.com/JulietaUla/Montserrat/raw/master/fonts/ttf/Montserrat-Bold.ttf",
    FONT_MEDIUM: "https://github.com/JulietaUla/Montserrat/raw/master/fonts/ttf/Montserrat-Medium.ttf",
}.items():
    if not os.path.exists(_path):
        try: urllib.request.urlretrieve(_url, _path)
        except Exception as e: print(f"⚠️  Font download failed: {e}")

# ── AniList ───────────────────────────────────────────────────────────────────
def _clean_html(raw):
    if not raw: return "No synopsis available."
    return re.sub(re.compile('<.*?>'), '', raw).replace('\n', ' ').strip()

async def fetch_anime_by_title(search_title: str) -> dict | None:
    query = '''
    query ($search: String) {
      Media(search: $search, type: ANIME) {
        title { english romaji }
        description(asHtml: false)
        genres episodes status format averageScore duration
        startDate { year month day }
        endDate   { year month day }
        coverImage { extraLarge large }
        studios(isMain: true) { nodes { name } }
        season seasonYear
      }
    }
    '''
    async with aiohttp.ClientSession() as session:
        try:
            async with session.post('https://graphql.anilist.co', json={'query': query, 'variables': {'search': search_title}}, timeout=10) as resp:
                data = await resp.json()
                media = (data or {}).get('data', {}).get('Media')
                if not media: return None

                def _date(d): return f"{d['year']}-{d.get('month','?')}-{d.get('day','?')}" if d and d.get('year') else "N/A"

                studio_nodes = media.get('studios', {}).get('nodes', [])
                studio = studio_nodes[0]['name'] if studio_nodes else "Unknown"

                season_map = {'WINTER': 'Winter', 'SPRING': 'Spring', 'SUMMER': 'Summer', 'FALL': 'Fall'}
                season_period = season_map.get(media.get('season', ''), 'Unknown')

                return {
                    'title':         media['title'].get('english') or media['title'].get('romaji') or search_title,
                    'poster_url':    media['coverImage'].get('extraLarge') or media['coverImage'].get('large'),
                    'genres':        media.get('genres', []),
                    'synopsis':      _clean_html(media.get('description')),
                    'episodes':      media.get('episodes') or "Ongoing",
                    'status':        media.get('status', 'ONGOING'),
                    'format':        media.get('format', 'TV'),
                    'score':         round(media['averageScore'] / 10, 1) if media.get('averageScore') else 0.0,
                    'rating': f"{media.get('averageScore')}%" if media.get('averageScore') else "N/A",
                    'duration':      media.get('duration', 'N/A'),
                    'start_date':    _date(media.get('startDate')),
                    'end_date':      _date(media.get('endDate')),
                    'studio':        studio,
                    'season_period': season_period,
                    'season_year':   str(media.get('seasonYear') or ''),
                }
        except Exception: pass
    return None

# ── PIL Helpers ───────────────────────────────────────────────────────────────
def _font(path, size):
    try: return ImageFont.truetype(path, size)
    except: return ImageFont.load_default()

def _rrect(draw, xy, radius, fill):
    draw.rounded_rectangle(xy, radius=radius, fill=fill)

def _paste_rounded(canvas, img, pos, radius):
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, *img.size), radius=radius, fill=255)
    canvas.paste(img, pos, mask)

def _wrap(text, font, max_px, draw):
    words = str(text).split()
    lines, line = [], []
    for w in words:
        test = ' '.join(line + [w])
        if draw.textlength(test, font=font) <= max_px: line.append(w)
        else:
            if line: lines.append(' '.join(line))
            line = [w]
    if line: lines.append(' '.join(line))
    return '\n'.join(lines)

# ── Thumbnail Builder ─────────────────────────────────────────────────────────
def build_thumbnail(poster_path, title, genres, synopsis, studio, season, season_type, season_period, season_year, score, handle, output_path):
    W, H = 1280, 720

    if os.path.exists(poster_path):
        bg = Image.open(poster_path).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
        bg = bg.filter(ImageFilter.GaussianBlur(radius=18))
    else:
        bg = Image.new("RGB", (W, H), (30, 35, 45))
    canvas = bg.convert("RGBA")

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _rrect(ImageDraw.Draw(overlay), (45, 40, 1000, 700), radius=22, fill=(20, 25, 30, 195))
    canvas = Image.alpha_composite(canvas, overlay)

    POSTER_X, POSTER_Y, POSTER_W, POSTER_H = 815, 54, 444, 629
    if os.path.exists(poster_path):
        poster = Image.open(poster_path).convert("RGBA")
        poster = poster.resize((POSTER_W, POSTER_H), Image.Resampling.LANCZOS)
        _paste_rounded(canvas, poster, (POSTER_X, POSTER_Y), radius=18)

    draw = ImageDraw.Draw(canvas)

    BX, BY = 88, 82
    draw.text((BX, BY), "OBLIVION WORKS  —  Your Anime, Unlocked", font=_font(FONT_MEDIUM, 17), fill=(220, 220, 220, 230))
    draw.line((BX, BY + 26, 760, BY + 26), fill=(200, 200, 200, 120), width=1)

    TX, TY = 88, 128
    f_title = _font(FONT_BLACK, 60)
    title_text = _wrap(title, f_title, 700, draw)
    draw.text((TX, TY), title_text, font=f_title, fill=(255, 255, 255, 255))
    title_h = (title_text.count('\n') + 1) * 82

    RY = TY + title_h + 10
    f_score = _font(FONT_BLACK, 28)
    f_genre = _font(FONT_BOLD, 17)

    draw.text((TX, RY + 2), "★", font=f_score, fill=(255, 185, 0, 255))
    score_str = str(score)
    draw.text((TX + 34, RY + 2), score_str, font=f_score, fill=(255, 255, 255, 255))
    pill_x = TX + 34 + int(draw.textlength(score_str, font=f_score)) + 22

    for genre in genres:
        gw = int(draw.textlength(genre, font=f_genre))
        pw = gw + 36
        _rrect(draw, (pill_x, RY, pill_x + pw, RY + 34), radius=17, fill=(60, 60, 80, 200))
        draw.text((pill_x + 18, RY + 7), genre, font=f_genre, fill=(255, 255, 255, 255))
        pill_x += pw + 12
        if pill_x > 760: break 

    SY = RY + 34 + 22
    f_syn = _font(FONT_MEDIUM, 19)
    syn_lines = _wrap(synopsis, f_syn, 700, draw).split('\n')[:7]
    draw.text((TX, SY), '\n'.join(syn_lines), font=f_syn, fill=(210, 215, 225, 230), spacing=6)

    ST_Y = SY + len(syn_lines) * 26 + 20
    draw.text((TX, ST_Y), "STUDIO", font=_font(FONT_MEDIUM, 13), fill=(160, 165, 180, 200))
    draw.text((TX, ST_Y + 18), studio, font=_font(FONT_BLACK, 20), fill=(255, 255, 255, 255))

    BOT_Y = 635
    draw.text((TX, BOT_Y + 12), f"{handle}", font=_font(FONT_BOLD, 19), fill=(220, 225, 235, 230))

    f_sl = _font(FONT_BLACK, 22)
    f_ss = _font(FONT_MEDIUM, 17)
    s_label = f"SEASON {season}"
    s_sub   = f"{season_type}  •  {season_period}  •  {season_year}"
    RE = 780
    draw.text((RE - int(draw.textlength(s_label, font=f_sl)), BOT_Y), s_label, font=f_sl, fill=(255, 255, 255, 255))
    draw.text((RE - int(draw.textlength(s_sub, font=f_ss)), BOT_Y + 28), s_sub, font=f_ss, fill=(190, 195, 210, 220))

    canvas.convert("RGB").save(output_path, quality=95)
    return output_path

# ── V5 Bridge Functions ───────────────────────────────────────────────────────
async def download_image(url, path):
    if not url: return None
    async with aiohttp.ClientSession() as s:
        async with s.get(url) as r:
            if r.status == 200:
                with open(path, 'wb') as f: f.write(await r.read())
                return path
    return None

async def create_thumbnail(poster_url, title, genres, synopsis, episodes, **kwargs):
    anime_info = await fetch_anime_by_title(title) or {}
    
    clean_title = re.sub(r'[^a-zA-Z0-9]', '_', title)
    raw_poster = f"{THUMB_DIR}/raw_{clean_title}.jpg"
    final_thumb = f"{THUMB_DIR}/thumb_{clean_title}.jpg"
    
    if not await download_image(poster_url, raw_poster): return None
    
    await asyncio.get_running_loop().run_in_executor(
        None, 
        build_thumbnail, 
        raw_poster, title, genres, synopsis,
        anime_info.get('studio', 'Unknown'),
        kwargs.get('season', 1),
        anime_info.get('format', 'TV'),
        anime_info.get('season_period', 'Unknown'),
        anime_info.get('season_year', ''),
        anime_info.get('score', 0.0),
        "@OblivionWorks",
        final_thumb
    )
    
    if os.path.exists(raw_poster): os.remove(raw_poster)
    return final_thumb

# Legacy Fallbacks
async def fetch_poster_bytes(*args, **kwargs): return None
def generate_thumbnail(*args, **kwargs): return None
