"""Caption extraction. No billing imports — billing.py must stay separable."""
import re
import time
import threading

import httpx
import yt_dlp


class BadInput(Exception):
    pass


class VideoUnavailable(Exception):
    pass


class NoCaptions(Exception):
    pass


_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_URL_RE = re.compile(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})")


def parse_video_id(video: str) -> str:
    video = video.strip()
    if _ID_RE.match(video):
        return video
    m = _URL_RE.search(video)
    if m:
        return m.group(1)
    raise BadInput(f"not a YouTube URL or 11-char video id: {video!r}")


# ponytail: in-proc TTL cache, move to sqlite if fleet buyers hammer duplicates
_CACHE: dict[str, tuple[float, dict]] = {}
_CACHE_LOCK = threading.Lock()
_TTL = 24 * 3600
_MAX = 2048


def _cache_get(key):
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit and time.monotonic() - hit[0] < _TTL:
            return hit[1]
        _CACHE.pop(key, None)
    return None


def _cache_put(key, val):
    with _CACHE_LOCK:
        if len(_CACHE) >= _MAX:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = (time.monotonic(), val)


def _extract_info(video_id: str, proxy: str | None) -> dict:
    cached = _cache_get(video_id)
    if cached:
        return cached
    opts = {"skip_download": True, "quiet": True, "no_warnings": True}
    if proxy:
        opts["proxy"] = proxy
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(
                f"https://www.youtube.com/watch?v={video_id}", download=False
            )
    except yt_dlp.utils.DownloadError as e:
        raise VideoUnavailable(str(e).split("ERROR: ")[-1][:300]) from e
    _cache_put(video_id, info)
    return info


def _pick_track(info: dict, lang: str) -> tuple[dict, str]:
    """Return (format dict with json3 url, source). manual > auto for requested lang."""
    for pool, source in ((info.get("subtitles") or {}, "manual"),
                         (info.get("automatic_captions") or {}, "auto")):
        # exact match, then prefix match (en matches en-US / en-orig)
        keys = [k for k in pool if k == lang] or [
            k for k in pool if k.split("-")[0] == lang
        ]
        for k in keys:
            for fmt in pool[k]:
                if fmt.get("ext") == "json3":
                    return fmt, source
    raise NoCaptions(f"no {lang!r} captions (manual or auto) for this video")


def _fetch_segments(url: str, proxy: str | None) -> list[dict]:
    # timedtext intermittently 429s burst traffic — retry is the product here
    for attempt in range(4):
        r = httpx.get(url, timeout=30, proxy=proxy,
                      headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code not in (429, 500, 502, 503):
            break
        time.sleep(1.5 * 2 ** attempt)
    r.raise_for_status()
    segments = []
    for ev in r.json().get("events", []):
        if "segs" not in ev or ev.get("aAppend"):
            continue
        text = "".join(s.get("utf8", "") for s in ev["segs"]).strip()
        if not text or text == "\n":
            continue
        segments.append({
            "start": round(ev.get("tStartMs", 0) / 1000, 3),
            "dur": round(ev.get("dDurationMs", 0) / 1000, 3),
            "text": text.replace("\n", " "),
        })
    if not segments:
        raise NoCaptions("caption track exists but contains no text")
    return segments


def get_transcript(video: str, lang: str = "en", proxy: str | None = None) -> dict:
    vid = parse_video_id(video)
    info = _extract_info(vid, proxy)
    fmt, source = _pick_track(info, lang)
    return {
        "video_id": vid,
        "language": lang,
        "source": source,
        "segments": _fetch_segments(fmt["url"], proxy),
    }


def get_metadata(video: str, proxy: str | None = None) -> dict:
    vid = parse_video_id(video)
    info = _extract_info(vid, proxy)
    return {
        "video_id": vid,
        "title": info.get("title"),
        "channel": info.get("channel"),
        "duration_s": info.get("duration"),
        "upload_date": info.get("upload_date"),
        "manual_caption_langs": sorted(info.get("subtitles") or {}),
        "auto_caption_langs": sorted(
            k for k in (info.get("automatic_captions") or {}) if "-" not in k
        ),
    }


def to_text(segments: list[dict]) -> str:
    return " ".join(s["text"] for s in segments)


def to_srt(segments: list[dict]) -> str:
    def ts(sec: float) -> str:
        ms = int(round(sec * 1000))
        h, rem = divmod(ms, 3600_000)
        m, rem = divmod(rem, 60_000)
        s, ms = divmod(rem, 1000)
        return f"{h:02}:{m:02}:{s:02},{ms:03}"

    lines = []
    for i, seg in enumerate(segments, 1):
        lines.append(f"{i}\n{ts(seg['start'])} --> {ts(seg['start'] + seg['dur'])}\n{seg['text']}\n")
    return "\n".join(lines)
