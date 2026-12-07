"""Official embedded players for social video links: viewing only.

An embedded player is a cross-origin frame. This app cannot and does not read its picture,
so nothing shown in it is analysed. Embed addresses are built only from validated IDs.
"""
import json
import re
import urllib.error
import urllib.request
from urllib.parse import parse_qs, quote, urlparse

from modules.signconnect.inputs import identify_platform

OEMBED = {"YouTube": "https://www.youtube.com/oembed?format=json&url=",
          "TikTok": "https://www.tiktok.com/oembed?url="}

ACCESS = {
    "YouTube": "YouTube's player and oEmbed give viewing and credits, not video files; its developer policies restrict downloading.",
    "TikTok": "TikTok's player and oEmbed give viewing and credits. No video file for analysis is offered through them.",
    "Instagram": "Instagram's embed is for display. Account-owner API access would need a login, which this app does not ask for.",
    "Facebook": "Facebook's embed plugin is for display. Owner API access would need a login, which this app does not ask for.",
}


def parse(url):
    """Return {platform, url, embed, height, width} for a supported post link, else None."""
    platform = identify_platform(url)
    url = url.strip()
    p = urlparse(url if "://" in url else "https://" + url)
    if platform not in ACCESS or p.scheme not in ("http", "https") or p.username or p.password:
        return None
    host, path = (p.hostname or "").lower(), p.path
    if platform == "YouTube":
        if host == "youtu.be":
            m = re.fullmatch(r"/([\w-]{11})/?", path, re.A)
        elif path.rstrip("/") == "/watch":
            m = re.fullmatch(r"([\w-]{11})", parse_qs(p.query).get("v", [""])[0], re.A)
        else:
            m = re.fullmatch(r"/(?:shorts|embed|live)/([\w-]{11})/?", path, re.A)
        if m:
            return _info(platform, f"https://www.youtube.com/watch?v={m[1]}",
                         f"https://www.youtube-nocookie.com/embed/{m[1]}", 360, 640)
    elif platform == "TikTok":
        m = re.fullmatch(r"/(@[\w.-]+)/video/(\d{6,25})/?", path, re.A)
        if m:
            return _info(platform, f"https://www.tiktok.com/{m[1]}/video/{m[2]}",
                         f"https://www.tiktok.com/player/v1/{m[2]}?description=1", 620, 345)
    elif platform == "Instagram":
        m = re.fullmatch(r"(?:/[\w.]+)?/(p|reel|tv)/([\w-]{5,40})/?", path, re.A)
        if m:
            post = f"https://www.instagram.com/{m[1]}/{m[2]}/"
            return _info(platform, post, post + "embed/captioned/", 720, 400)
    elif platform == "Facebook":
        video = parse_qs(p.query).get("v", [""])[0]
        m = re.fullmatch(r"/[\w.-]+/videos/(?:[\w.-]+/)?(\d{5,25})/?|/reel/(\d{5,25})/?", path, re.A)
        if m or (path.rstrip("/") == "/watch" and re.fullmatch(r"\d{5,25}", video, re.A)):
            post = f"https://www.facebook.com{path}" + ("" if m else f"?v={video}")
            return _info(platform, post, "https://www.facebook.com/plugins/video.php?show_text=true&width=500&href="
                         + quote(post, safe=""), 520, 500)
    return None


def _info(platform, url, embed, height, width):
    return {"platform": platform, "url": url, "embed": embed, "height": height, "width": width}


def credits(info, open_url=urllib.request.urlopen):
    """Creator and title from the platform's oEmbed, where it needs no key.

    Returns None for platforms without one here (their player shows the creator itself).
    Raises ValueError if the platform does not return details, e.g. a private or removed video.
    """
    base = OEMBED.get(info["platform"])
    if not base:
        return None
    request = urllib.request.Request(base + quote(info["url"], safe=""), headers={"User-Agent": "video-client/1.0"})
    try:
        with open_url(request, timeout=15) as r:
            data = json.loads(r.read(200_000))
        return {"author": str(data["author_name"])[:200], "title": str(data.get("title", ""))[:300]}
    except Exception as e:
        if isinstance(e, TimeoutError) or (isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError)):
            raise ValueError(f"Could not reach {info['platform']} from this computer. The network may be offline "
                             "or may block this site.") from None
        raise ValueError(f"{info['platform']} did not provide details for this video. It may be private, removed, "
                         f"or not open to embedding. ({type(e).__name__})") from None
