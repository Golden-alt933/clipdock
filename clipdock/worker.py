"""One isolated yt-dlp operation. JSON on stdin; JSON events on stdout."""
import json
import os
import re
import shutil
import socket
import statistics
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from urllib.parse import urlsplit

import yt_dlp


def emit(event, **values):
    print(json.dumps({"event": event, **values}, ensure_ascii=True), flush=True)


class Logger:
    def debug(self, message):
        pass

    def warning(self, message):
        pass

    def error(self, message):
        pass


def first_video(info):
    if info and info.get("_type") in ("playlist", "multi_video"):
        info = next((x for x in info.get("entries", []) if x), None)
    if not info or not info.get("formats"):
        raise ValueError("No downloadable video found. Paste a single video, Reel, or video Pin.")
    if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming"):
        raise ValueError("This is a live or upcoming stream. Try again after it has finished.")
    return info


def summary(info):
    heights = sorted({int(f["height"]) for f in info.get("formats", []) if f.get("height")})
    return {"title": info.get("title") or "Untitled video", "creator": info.get("uploader") or info.get("channel") or "",
            "duration": info.get("duration"), "thumbnail": info.get("thumbnail"), "heights": heights,
            "id": info.get("id"), "source": info.get("extractor_key", "")}


def youtube_proxy(url):
    """Route only YouTube through CLIPDOCK_YOUTUBE_PROXY (for example a local WARP SOCKS proxy)."""
    proxy = os.environ.get("CLIPDOCK_YOUTUBE_PROXY", "").strip()
    if not proxy or not url.startswith("https://www.youtube.com/"):
        return None
    parts = urlsplit(proxy)
    if parts.hostname in ("127.0.0.1", "localhost") and parts.port:
        # A local proxy that is still starting (or crashed) would fail every request; go direct instead.
        try:
            socket.create_connection((parts.hostname, parts.port), timeout=1).close()
        except OSError:
            return None
    return proxy


COOKIES_DEFAULT = "/etc/secrets/youtube-cookies.txt"


def youtube_cookies(url):
    """Writable copy of the owner's YouTube cookies file, if one is configured; else None.

    yt-dlp rewrites its cookie file on exit, and secret mounts are read-only, so use a temp copy.
    """
    source = Path(os.environ.get("CLIPDOCK_YOUTUBE_COOKIES", COOKIES_DEFAULT))
    if not url.startswith("https://www.youtube.com/") or not source.is_file():
        return None
    import atexit
    import tempfile
    handle, copy = tempfile.mkstemp(prefix="clipdock-yt-", suffix=".txt")
    os.close(handle)
    shutil.copyfile(source, copy)
    os.chmod(copy, 0o600)
    atexit.register(lambda: os.path.exists(copy) and os.remove(copy))
    return copy


def youtube_options(url):
    """Network options for YouTube: signed-in cookies if configured, otherwise the WARP proxy."""
    cookies = youtube_cookies(url)
    if cookies:
        # Keep a signed-in session on one stable address; switching networks looks more suspicious.
        options = {"cookiefile": cookies}
        if os.environ.get("CLIPDOCK_COOKIES_VIA_PROXY") == "1" and youtube_proxy(url):
            options["proxy"] = youtube_proxy(url)
        return options
    proxy = youtube_proxy(url)
    return {"proxy": proxy} if proxy else {}


# Codecs that After Effects, Premiere Pro, DaVinci Resolve and Final Cut import without plugins.
# YouTube and Instagram often serve VP9/AV1 video (sometimes inside .mp4) and Opus audio, which
# those editors either reject or open as audio only.
EDITABLE_VIDEO = {"h264"}
EDITABLE_PIXEL_FORMATS = {"yuv420p", "yuvj420p"}
EDITABLE_AUDIO = {"aac", "mp3"}
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def probe_media(path):
    """Codecs and frame rates of the first video and audio streams, or None if FFprobe cannot read the file."""
    result = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                             "stream=codec_type,codec_name,pix_fmt,avg_frame_rate,r_frame_rate",
                             "-of", "json", str(path)], capture_output=True, text=True, creationflags=NO_WINDOW)
    if result.returncode != 0:
        return None
    try:
        streams = json.loads(result.stdout or "{}").get("streams", [])
    except ValueError:
        return None
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    if not video and not audio:
        return None
    return {"vcodec": video.get("codec_name"), "pix_fmt": video.get("pix_fmt"), "acodec": audio.get("codec_name"),
            "avg_frame_rate": video.get("avg_frame_rate"), "r_frame_rate": video.get("r_frame_rate")}


def probe_streams(path):
    """Return (video codec, pixel format, audio codec) of the first streams; None where absent."""
    media = probe_media(path)
    if media is None:
        raise ValueError("FFprobe could not read the downloaded file.")
    return media["vcodec"], media["pix_fmt"], media["acodec"]


def frame_timing(path):
    """Return (gaps, uneven, frames, rate) for the first video stream's frame timestamps.

    A gap is an interval at least 1.5x the usual frame duration: frames that were dropped or never
    downloaded. Uneven counts intervals more than 5% away from the usual duration, plus repeated
    timestamps (variable frame rate). DaVinci Resolve, Premiere and After Effects show both as black,
    frozen or "media offline" frames. Rate is 1 / the usual frame duration: the real frame rate even
    when frames are missing (the container's average rate is then too low).
    """
    result = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time",
                             "-of", "csv=p=0", str(path)], capture_output=True, text=True, creationflags=NO_WINDOW)
    times = []
    for value in result.stdout.split():
        try:
            times.append(float(value.strip(",")))
        except ValueError:
            continue
    times.sort()
    steps = [b - a for a, b in zip(times, times[1:]) if b > a]
    repeated = max(0, len(times) - 1 - len(steps))
    if len(steps) < 2:
        return 0, repeated, len(times), None
    usual = statistics.median(steps)
    gaps = sum(1 for step in steps if step >= usual * 1.5)
    uneven = sum(1 for step in steps if abs(step - usual) > usual * 0.05) + repeated
    return gaps, uneven, len(times), str(Fraction(1 / usual).limit_denominator(1001))


def decode_errors(path):
    """Decode every video and audio frame; return FFmpeg's error text, or '' when the file is clean."""
    result = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-map", "0:v:0?", "-map", "0:a:0?",
                             "-f", "null", "-"], capture_output=True, text=True, creationflags=NO_WINDOW)
    errors = result.stderr.strip()
    if result.returncode != 0 and not errors:
        errors = "FFmpeg could not decode the file."
    return errors


def check_media(path):
    """Inspect a finished MP4: codecs, frame rate, missing or uneven frames, and decode errors.

    "damaged" means data is missing or corrupt (worth downloading again); "uneven" alone is how the
    source was recorded (variable frame rate) and is fixed by converting to a constant frame rate.
    """
    media = probe_media(path)
    if media is None:
        return {"readable": False, "damaged": True, "errors": "FFprobe could not read the downloaded file."}
    gaps = uneven = frames = 0
    usual_rate = None
    if media["vcodec"]:
        gaps, uneven, frames, usual_rate = frame_timing(path)
    errors = decode_errors(path)
    return {**media, "readable": True, "gaps": gaps, "uneven": uneven, "frames": frames, "usual_rate": usual_rate,
            "errors": errors,
            "damaged": bool(errors or gaps)}


STANDARD_RATES = [Fraction(24000, 1001), Fraction(24), Fraction(25), Fraction(30000, 1001), Fraction(30),
                  Fraction(48), Fraction(50), Fraction(60000, 1001), Fraction(60), Fraction(120)]


def parse_rate(text):
    try:
        rate = Fraction(text or "")
    except (ValueError, ZeroDivisionError):
        return None
    return rate if 1 <= rate <= 240 else None


def editing_rate(media):
    """Constant frame rate for the converted file: the nearest standard rate, else the measured one.

    Prefer the usual spacing between frames; the average rate undercounts when frames are missing.
    """
    rate = (parse_rate(media.get("usual_rate")) or parse_rate(media.get("avg_frame_rate")) or
            parse_rate(media.get("r_frame_rate")) or Fraction(30))
    nearest = min(STANDARD_RATES, key=lambda standard: abs(standard - rate))
    return nearest if abs(nearest - rate) / rate < 0.02 else rate.limit_denominator(1001)


def make_editable(path, report=None):
    """Re-encode only what editing apps cannot use, so the MP4 opens with every frame, picture and sound.

    H.264 video and AAC audio with evenly spaced frames are copied untouched. Other codecs (VP9, AV1,
    HEVC, Opus, 10-bit) become H.264 yuv420p / AAC, and variable frame rate, missing frames or decode
    errors are rebuilt at a constant frame rate so editors show no black or offline frames.
    Returns True when the file was converted.
    """
    report = report or check_media(path)
    if not report.get("readable"):
        raise ValueError("The downloaded file is damaged and could not be read. Try the link again.")
    vcodec, pix_fmt, acodec = report["vcodec"], report["pix_fmt"], report["acodec"]
    errors = bool(report.get("errors"))
    retime = vcodec is not None and (errors or report.get("gaps", 0) > 0 or
                                     report.get("uneven", 0) > max(1, report.get("frames", 0) // 200))
    video_ok = vcodec is None or (vcodec in EDITABLE_VIDEO and pix_fmt in EDITABLE_PIXEL_FORMATS and not retime)
    audio_ok = acodec is None or (acodec in EDITABLE_AUDIO and not errors)
    if video_ok and audio_ok:
        return False
    emit("converting", video_codec=vcodec, audio_codec=acodec, reason="timing" if retime else "codec")
    temporary = path.with_name(path.stem + ".converting" + path.suffix)
    command = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(path), "-map", "0:v:0?", "-map", "0:a:0?"]
    if video_ok:
        command += ["-c:v", "copy"]
    else:
        if retime:
            # Duplicate or drop frames onto an even grid: every frame then has exactly one timestamp.
            rate = editing_rate(report)
            command += ["-vf", f"fps={rate.numerator}/{rate.denominator}", "-r", f"{rate.numerator}/{rate.denominator}"]
        command += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p"]
    if audio_ok:
        command += ["-c:a", "copy"]
    else:
        # Fill any hole in the audio with silence so it stays in sync with the picture.
        command += ["-af", "aresample=async=1:first_pts=0", "-c:a", "aac", "-b:a", "192k"]
    command += ["-movflags", "+faststart", str(temporary)]
    result = subprocess.run(command, capture_output=True, text=True, creationflags=NO_WINDOW)
    if result.returncode != 0 or not temporary.is_file():
        if temporary.exists():
            temporary.unlink()
        raise ValueError("Could not convert the video to H.264 for editing apps. " + result.stderr.strip()[-400:])
    os.replace(temporary, path)
    return True


def backoff(attempt):
    return min(1.5 ** attempt, 15)


DOWNLOAD_RELIABILITY = {
    # yt-dlp skips a DASH/HLS fragment that still fails after its retries and joins the rest, which
    # leaves an MP4 with frames missing (black or "media offline" in editors). Fail loudly instead,
    # and retry patiently with backoff so a flaky connection does not lose a fragment.
    "skip_unavailable_fragments": False,
    "retries": 10,
    "fragment_retries": 10,
    "retry_sleep_functions": {"http": backoff, "fragment": backoff},
    # Never append to a leftover .part file from an earlier, cancelled attempt; start each file clean.
    "continuedl": False,
}


def finished_file(completed, output_format):
    files = [p for p in completed if p.is_file() and (output_format == "audio" or p.suffix == f".{output_format}")]
    if not files:
        raise ValueError("Download finished without a usable output file. Try another quality.")
    return max(files, key=lambda p: p.stat().st_mtime)


def run(data):
    options = {"quiet": True, "no_warnings": True, "logger": Logger(), "noplaylist": True,
               "playlist_items": "1", "socket_timeout": 25, "windowsfilenames": True, "cachedir": False,
               "js_runtimes": {"node": {}}, **DOWNLOAD_RELIABILITY}
    options.update(youtube_options(data["url"]))
    if data["mode"] == "inspect":
        with yt_dlp.YoutubeDL(options) as downloader:
            info = first_video(downloader.extract_info(data["url"], download=False))
            emit("metadata", **summary(info))
        return
    folder = Path(data["folder"]).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    last_emit = [0.0]
    completed = []
    transferred = {}
    max_bytes = data.get("max_bytes")

    def progress(d):
        import time
        if d["status"] == "downloading":
            if max_bytes:
                transferred[d.get("filename", "media")] = d.get("downloaded_bytes", 0)
                if sum(transferred.values()) > max_bytes:
                    raise ValueError("This video exceeds the hosted site's 100 MB file limit.")
            now = time.monotonic()
            if now - last_emit[0] < 0.3:
                return
            last_emit[0] = now
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            done = d.get("downloaded_bytes", 0)
            emit("progress", downloaded=done, total=total, speed=d.get("speed"), eta=d.get("eta"),
                 percent=round(min(99.0, done / total * 100), 1) if total else None)
        elif d["status"] == "finished":
            emit("processing")

    output_format = data["format"]
    bitrate = str(data.get("audio_bitrate", "320"))
    if output_format not in {"mp4", "mp3", "audio"} or bitrate not in {"128", "192", "256", "320"}:
        raise ValueError("Choose a supported format and MP3 bitrate.")
    suffix = f" [{bitrate}kbps]" if output_format == "mp3" else " [source]" if output_format == "audio" else ""
    options.update({"outtmpl": str(folder / ("%(title).100s [%(id)s]" + suffix + ".%(ext)s")),
                    "progress_hooks": [progress], "overwrites": False,
                    "post_hooks": [lambda filename: completed.append(Path(filename))],
                    "postprocessor_hooks": [lambda d: emit("processing") if d["status"] == "started" else None]})
    if max_bytes:
        options["max_filesize"] = max_bytes
    if not shutil.which("ffmpeg"):
        raise ValueError("FFmpeg is missing. Install FFmpeg, then restart ClipDock.")
    if output_format == "mp3":
        options.update({"format": "bestaudio/best", "postprocessors": [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": bitrate}]})
    elif output_format == "audio":
        options.update({"format": "bestaudio/best", "postprocessors": [
            {"key": "FFmpegExtractAudio", "preferredcodec": "best"}]})
    else:
        quality = data["quality"]
        if quality not in {"best", "360", "720", "1080", "2160"}:
            raise ValueError("Choose a supported video quality.")
        options.update({"format": "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
                        # At equal resolution, prefer H.264 + AAC so most downloads need no conversion.
                        "format_sort": ["res" if quality == "best" else f"res:{quality}", "vcodec:h264", "acodec:aac"],
                        "merge_output_format": "mp4", "postprocessors": [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}]})
    with yt_dlp.YoutubeDL(options) as downloader:
        info = first_video(downloader.extract_info(data["url"], download=False))
        if data.get("max_duration") and (info.get("duration") or 0) > data["max_duration"]:
            raise ValueError("The free hosted site supports videos up to 10 minutes long.")
        emit("metadata", **summary(info))
        downloader.process_ie_result(info, download=True)
        result = finished_file(completed, output_format)
        if output_format == "mp4" and data.get("editable", True):
            if not shutil.which("ffprobe"):
                raise ValueError("FFprobe is missing. Install FFmpeg (it includes FFprobe), then restart ClipDock.")
            emit("verifying")
            report = check_media(result)
            if report["damaged"]:
                # Missing or corrupt frames: download once more from fresh links before repairing.
                emit("retrying", reason=(report.get("errors") or "missing frames")[:300])
                result.unlink()
                completed.clear()
                transferred.clear()
                info = first_video(downloader.extract_info(data["url"], download=False))
                downloader.process_ie_result(info, download=True)
                result = finished_file(completed, output_format)
                emit("verifying")
                report = check_media(result)
            make_editable(result, report)
    emit("complete", filename=result.name, path=str(result.resolve()), size=result.stat().st_size)


def main():
    try:
        run(json.load(sys.stdin))
    except Exception as exc:
        message = re.sub(r"\x1b\[[0-9;]*m", "", str(exc))
        emit("error", message=message[:1400])
        sys.exit(1)


if __name__ == "__main__":
    main()
