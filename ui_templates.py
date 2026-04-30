SEPARATOR = "➖➖➖➖➖➖➖➖➖➖➖➖"

def type_a(title: str, status: str, season: int, episode: int, audio: str, qualities: list, powered_by: str = "AniList Bot") -> str:
    q_str = " | ".join(qualities)
    return (
        f"✦ <b>{title}</b>\n\n✦ <b>Status :</b> {status}\n✦ <b>Season :</b> {int(season):02d}\n"
        f"✦ <b>Episode :</b> {int(episode):02d}\n✦ <b>Audio :</b> {audio}\n✦ <b>Quality :</b> {q_str}\n"
        f"- - - - - - - - - - - - - - -\n✨ <b>Powered By :</b> {powered_by}"
    )

def type_b_warning(delete_minutes: int = 10) -> str:
    return f"> ⚠️ **This file will be automatically deleted in {delete_minutes} minutes.**\n> Forward it to your **Saved Messages** to keep it permanently!"

def type_b_deleted() -> str:
    return "🗑️ <b>File Deleted</b>\n\nThis file has been automatically removed.\nRequest it again using the original link."

def type_c(title_en: str, title_ro: str, genres: list, fmt: str, rating, status: str, start_date: str, end_date: str, duration, episodes, synopsis: str, powered_by: str = "AniList Bot") -> str:
    genre_str = ", ".join(genres) if isinstance(genres, list) else str(genres)
    header = f"{title_en} | {title_ro}" if title_ro and title_ro != "None" else f"{title_en}"
    return (
        f"<blockquote><b>{header}</b></blockquote>\n\n▶️ <b>Genres :</b> {genre_str}\n▶️ <b>Type :</b> {fmt}\n"
        f"▶️ <b>Average Rating :</b> {rating if rating else 'N/A'}\n▶️ <b>Status :</b> {status}\n▶️ <b>First aired :</b> {start_date}\n"
        f"▶️ <b>Last aired :</b> {end_date if end_date else 'N/A'}\n▶️ <b>Runtime :</b> {duration if duration else 'N/A'} min\n"
        f"▶️ <b>Episodes :</b> {episodes if episodes else 'N/A'}\n\n<blockquote>▶️ <b>Synopsis :</b> <i>{str(synopsis)[:700]}{'...' if len(str(synopsis)) > 700 else ''}</i></blockquote>\n"
        f"✨ <b>Powered By :</b> {powered_by}"
    )

def type_b(*args, **kwargs): return "✦ <b>Action processing...</b>"
def type_d(*args, **kwargs): return "✦ <b>Information processing...</b>"
