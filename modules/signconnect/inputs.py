"""Validation and reading for uploaded videos, direct video links and photos."""
import ipaddress
import socket
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image, ImageOps

from modules.signconnect.camera import video_frames
from modules.signconnect.dataset import MIN_HAND_FRAMES

VIDEO_TYPES = ("mp4", "mov", "webm")
PHOTO_TYPES = ("jpg", "jpeg", "png", "webp")
MAX_BYTES = 100 * 1024 * 1024
# page links on these services are never fetched: their pages are not video files, and pulling the
# video out would mean scraping or working around the service's download controls
PLATFORMS = {"YouTube": ("youtube.com", "youtu.be", "youtube-nocookie.com"), "Instagram": ("instagram.com",),
             "TikTok": ("tiktok.com",), "Facebook": ("facebook.com", "fb.watch", "fb.com"),
             "X (Twitter)": ("x.com", "twitter.com"), "Vimeo": ("vimeo.com",),
             "Google Drive": ("drive.google.com",), "Dropbox": ("dropbox.com",)}


class InputError(ValueError):
    """A problem to show to the user as it is."""


def identify_platform(url):
    """Name of the platform a link belongs to, or None. Looks only at the host name."""
    url = url.strip()
    try:
        host = (urlparse(url if "://" in url else "https://" + url).hostname or "").lower().rstrip(".")
    except ValueError:
        return None
    return next((name for name, sites in PLATFORMS.items()
                 if any(host == s or host.endswith("." + s) for s in sites)), None)


def platform_message(name):
    return (f"This {name} link cannot be processed: SAHAY AI has no permitted way to get the video file from {name} "
            "without scraping or an account login. Nothing was downloaded or analysed.")


def check_url(url, resolve=socket.getaddrinfo):
    """Accept only direct http(s) video files on public addresses."""
    platform = identify_platform(url)
    if platform:
        raise InputError(platform_message(platform))
    try:
        p = urlparse(url.strip())
        p.port
    except ValueError:
        raise InputError("That is not a valid web address.") from None
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
        raise InputError("Enter a full link starting with https://, without a user name or password.")
    host = p.hostname.lower()
    if Path(p.path).suffix.lower().lstrip(".") not in VIDEO_TYPES:
        raise InputError("The link must point directly to a video file ending in .mp4, .mov or .webm.")
    try:
        addresses = {info[4][0] for info in resolve(host, p.port or 443)}
    except OSError:
        raise InputError("That web address could not be found.") from None
    if not addresses or not all(ipaddress.ip_address(a).is_global for a in addresses):
        raise InputError("Links to this computer or a private network are not allowed.")
    return url.strip(), Path(p.path).suffix.lower()


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, check):
        self.check = check

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.check(newurl)  # a redirect must pass the same rules
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_video(url, check=check_url, limit=MAX_BYTES):
    """Download a direct video link into memory. Returns (bytes, suffix)."""
    url, suffix = check(url)
    opener = urllib.request.build_opener(_CheckedRedirect(check))
    try:
        with opener.open(urllib.request.Request(url, headers={"User-Agent": "video-client/1.0"}), timeout=20) as r:
            if r.headers.get_content_type().startswith("text/"):
                raise InputError("That link opens a web page, not a video file.")
            data = r.read(limit + 1)
    except InputError:
        raise
    except Exception as e:
        raise InputError(f"The video could not be downloaded: {e}") from None
    if len(data) > limit:
        raise InputError("The video is larger than 100 MB.")
    return data, suffix


def read_video(data, suffix):
    """32 evenly spaced frames, the same sampling used in training. The temporary file is deleted."""
    if suffix.lower().lstrip(".") not in VIDEO_TYPES:
        raise InputError("Use an MP4, MOV or WebM video.")
    if not data or len(data) > MAX_BYTES:
        raise InputError("The video is empty or larger than 100 MB.")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / ("clip" + suffix.lower())
        path.write_bytes(data)
        frames = video_frames(path)
    if len(frames) < MIN_HAND_FRAMES:
        raise InputError("This file could not be read as a video, or it is too short.")
    return frames


def retrieve_link(url, progress=lambda message: None, fetch=fetch_video):
    """The whole link step: identify, retrieve, read frames. Returns (frames, bytes) or raises InputError."""
    url = url.strip()
    progress("Identifying the link…")
    platform = identify_platform(url)
    if platform:
        raise InputError(platform_message(platform))
    if url and "://" not in url:
        url = "https://" + url
    progress("Retrieving the video…")
    data, suffix = fetch(url)
    progress("Reading video frames…")
    return read_video(data, suffix), len(data)


def read_photo(file):
    try:
        img = Image.open(file)
        if (img.format or "").lower() not in ("jpeg", "png", "webp", "mpo"):
            raise InputError("Use a JPG, PNG or WEBP image.")
        img = ImageOps.exif_transpose(img).convert("RGB")
    except InputError:
        raise
    except Exception:
        raise InputError("This file could not be read as an image.") from None
    img.thumbnail((1280, 1280))
    return img
