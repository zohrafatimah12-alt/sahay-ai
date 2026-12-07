import functools
import io
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

from modules.signconnect.inputs import (InputError, check_url, fetch_video, identify_platform, read_photo,
                                        read_video, retrieve_link)

PUBLIC = lambda *a: [(0, 0, 0, "", ("93.184.216.34", 443))]
PRIVATE = lambda *a: [(0, 0, 0, "", ("192.168.1.5", 443))]


def make_video(path, codec, frames=12):
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*codec), 25, (160, 90))
    for i in range(frames):
        out.write(np.full((90, 160, 3), i * 10, np.uint8))
    out.release()
    return path.read_bytes()


@pytest.mark.parametrize("suffix,codec", [(".mp4", "mp4v"), (".mov", "mp4v"), (".webm", "VP80")])
def test_video_formats_are_read(tmp_path, suffix, codec):
    assert len(read_video(make_video(tmp_path / ("v" + suffix), codec), suffix)) == 12


def test_bad_videos_are_rejected():
    for data, suffix in ((b"not a video", ".mp4"), (b"", ".mp4"), (b"x", ".avi")):
        with pytest.raises(InputError):
            read_video(data, suffix)


@pytest.mark.parametrize("url", ["ftp://a.org/v.mp4", "file:///etc/passwd", "https://www.youtube.com/watch?v=x",
                                 "https://youtu.be/x", "https://a.org/page.html", "https://u:p@a.org/v.mp4", "hello"])
def test_unsupported_links(url):
    with pytest.raises(InputError):
        check_url(url, PUBLIC)


def test_private_addresses_blocked_and_public_accepted():
    with pytest.raises(InputError):
        check_url("https://intranet.example/v.mp4", PRIVATE)
    with pytest.raises(InputError):
        check_url("http://127.0.0.1/v.mp4")
    assert check_url("https://example.org/a/v.MP4", PUBLIC)[1] == ".mp4"


def test_link_download_over_local_http(tmp_path):
    """Real HTTP transfer from a local server. The address rule is bypassed only here."""
    data = make_video(tmp_path / "v.mp4", "mp4v")
    (tmp_path / "page.mp4.html").write_text("<p>page</p>")
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(tmp_path))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}/"
    allow = lambda url: (url, Path(url).suffix)
    try:
        got, suffix = fetch_video(base + "v.mp4", check=allow)
        assert got == data and len(read_video(got, suffix)) == 12
        for url, limit in ((base + "missing.mp4", 10**8), (base + "page.mp4.html", 10**8), (base + "v.mp4", 10)):
            with pytest.raises(InputError):
                fetch_video(url, check=allow, limit=limit)
    finally:
        server.shutdown()


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_photo_formats(fmt):
    buf = io.BytesIO()
    Image.new("RGB", (40, 30)).save(buf, fmt)
    buf.seek(0)
    assert read_photo(buf).size == (40, 30)


def test_bad_photo():
    with pytest.raises(InputError):
        read_photo(io.BytesIO(b"nope"))
    gif = io.BytesIO()
    Image.new("RGB", (4, 4)).save(gif, "GIF")
    gif.seek(0)
    with pytest.raises(InputError):
        read_photo(gif)


@pytest.mark.parametrize("url,name", [
    ("https://www.youtube.com/watch?v=x", "YouTube"), ("youtu.be/x", "YouTube"),
    ("https://m.youtube.com/shorts/x", "YouTube"), ("https://www.instagram.com/reel/x/", "Instagram"),
    ("https://vm.tiktok.com/x/", "TikTok"), ("https://fb.watch/x/", "Facebook"),
    ("https://www.facebook.com/watch?v=1", "Facebook"), ("https://notyoutube.com/v.mp4", None),
    ("https://youtube.com.evil.example/v.mp4", None), ("http://[bad", None)])
def test_platform_identification(url, name):
    assert identify_platform(url) == name


def test_platform_links_never_reach_the_network():
    def resolve(*a):
        raise AssertionError("platform link was looked up")

    for url in ("https://youtu.be/x", "https://www.instagram.com/reel/x/v.mp4", "https://www.tiktok.com/@a/video/1"):
        with pytest.raises(InputError, match="cannot be processed"):
            fetch_video(url, check=lambda u: check_url(u, resolve))


def submit(url):
    """Paste a link into the real page and press the button."""
    from streamlit.testing.v1 import AppTest
    root = Path(__file__).resolve().parent.parent
    at = AppTest.from_file(str(root / "app.py"), default_timeout=120).run()
    at.switch_page("views/signconnect.py").run()
    at.radio(key="mode_use").set_value("Video link").run()
    at.text_input(key="url_use").set_value(url)
    next(b for b in at.button if b.label == "Analyse video").click()
    return at.run()


def not_analysed(at):
    assert not at.exception
    assert not any("Status: Analysed" in c.value for c in at.caption)
    assert not any("Recognised" in s.value for s in at.success)
    assert any("Status: Not analysed" in e.value for e in at.error)


@pytest.mark.parametrize("url", ["https://youtu.be/x", "https://www.instagram.com/reel/x/",
                                 "https://www.tiktok.com/@a/video/1", "https://www.facebook.com/watch?v=1",
                                 "https://vimeo.com/1", "ftp://a.org/v.mp4", "https://a.org/page.html"])
def test_page_refuses_unsupported_sources(url):
    at = submit(url)
    not_analysed(at)
    next(b for b in at.button if b.label == "Try another link").click().run()
    assert at.text_input(key="url_use").value == "" and not at.error


def test_page_reports_inaccessible_link(monkeypatch):
    from modules.signconnect import inputs

    def gone(url, progress=None):
        raise InputError("The video could not be downloaded: HTTP Error 404")

    monkeypatch.setattr(inputs, "retrieve_link", gone)
    at = submit("https://example.org/missing.mp4")
    not_analysed(at)
    assert any("404" in e.value for e in at.error)


def reference_clip():
    path = Path(__file__).resolve().parent.parent / "assets" / "videos" / "Alright.mov"
    if not path.exists():
        pytest.skip("reference clip not present")
    return path


def test_page_analyses_a_retrieved_video(monkeypatch):
    """The download is replaced by a local training clip; frames, landmarks and model are real."""
    from modules.signconnect import inputs
    from modules.signconnect.camera import video_frames
    clip = reference_clip()
    monkeypatch.setattr(inputs, "retrieve_link",
                        lambda url, progress=None: (video_frames(clip), clip.stat().st_size))
    at = submit("https://example.org/alright.mov")
    assert not at.exception
    assert any("Status: Analysed" in c.value for c in at.caption)
    assert any("result-big ok" in h.value and "Alright" in h.value for h in at.get("html"))  # the result card


def test_page_reports_analysis_errors(monkeypatch):
    from modules.signconnect import gesture_classifier, inputs
    monkeypatch.setattr(inputs, "retrieve_link",
                        lambda url, progress=None: ([np.zeros((90, 160, 3), np.uint8)] * 8, 1000))

    def broken(*a):
        raise RuntimeError("boom")

    monkeypatch.setattr(gesture_classifier, "predict", broken)
    at = submit("https://example.org/v.mp4")
    not_analysed(at)
    assert any("analysis failed" in e.value for e in at.error)


def test_retrieve_link_runs_all_steps(tmp_path):
    data = make_video(tmp_path / "v.mp4", "mp4v")
    steps, asked = [], []
    frames, size = retrieve_link("example.org/v.mp4", steps.append,
                                 fetch=lambda url: (asked.append(url), (data, ".mp4"))[1])
    assert len(frames) == 12 and size == len(data) and asked == ["https://example.org/v.mp4"]
    assert [s.split()[0] for s in steps] == ["Identifying", "Retrieving", "Reading"]


@pytest.mark.parametrize("url,embed", [
    ("https://youtu.be/jNQXAC9IVRw", "https://www.youtube-nocookie.com/embed/jNQXAC9IVRw"),
    ("https://www.youtube.com/shorts/jNQXAC9IVRw", "https://www.youtube-nocookie.com/embed/jNQXAC9IVRw"),
    ("https://www.tiktok.com/@a.b/video/6718335390845095173", "https://www.tiktok.com/player/v1/6718335390845095173?description=1"),
    ("https://www.instagram.com/reel/fA9uwTtkSN/?x=1", "https://www.instagram.com/reel/fA9uwTtkSN/embed/captioned/"),
    ("https://www.facebook.com/facebook/videos/10153231379946729/", "https://www.facebook.com/plugins/video.php?")])
def test_embed_addresses(url, embed):
    from modules.signconnect.social import parse
    assert parse(url)["embed"].startswith(embed)


@pytest.mark.parametrize("url", ["https://www.youtube.com/@channel", "https://youtu.be/short",
                                 "https://vm.tiktok.com/abc/", "https://www.instagram.com/someone/",
                                 "https://www.facebook.com/someone", "https://youtube.com.evil.example/watch?v=jNQXAC9IVRw",
                                 "javascript://youtu.be/jNQXAC9IVRw", "https://vimeo.com/1"])
def test_no_embed_for_other_links(url):
    from modules.signconnect.social import parse
    assert parse(url) is None


def test_credits_come_only_from_the_platform():
    from modules.signconnect.social import credits, parse
    reply = lambda body: lambda req, timeout: io.BytesIO(body)
    yt = parse("https://youtu.be/jNQXAC9IVRw")
    assert credits(yt, reply(b'{"author_name":"A","title":"T"}')) == {"author": "A", "title": "T"}
    with pytest.raises(ValueError):
        credits(yt, reply(b"Not Found"))
    assert credits(parse("https://www.instagram.com/p/fA9uwTtkSN/"), reply(b"")) is None


def test_unreachable_platform_is_not_reported_as_private():
    from modules.signconnect.social import credits, parse

    def offline(request, timeout):
        raise TimeoutError("timed out")

    with pytest.raises(ValueError, match="Could not reach TikTok"):
        credits(parse("https://www.tiktok.com/@a/video/6718335390845095173"), offline)


def test_webcam_capture_matches_training_length():
    html = (Path(__file__).resolve().parent.parent / "components" / "recorder" / "index.html").read_text()
    assert "CAPTURE_MS=3500" in html and "i<32" in html and "wait(94)" not in html
