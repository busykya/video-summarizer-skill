#!/usr/bin/env python3
"""Get any online video's transcript as clean, timestamped text.

YouTube: its own caption tracks (fast, no extra packages). Every other site
(Instagram, X/Twitter, Facebook, Vimeo, LinkedIn, TED, Dailymotion, Reddit,
news sites, direct .mp4 links ... 1,000+ sites): yt-dlp reads the site's
captions; when there are none, it downloads the audio and speech-to-text
(faster-whisper, run locally) writes the transcript. Local video/audio files
work the same way.

  python3 transcript.py "https://www.instagram.com/reel/XXXX/"      # any site (pip install yt-dlp)
  python3 transcript.py "https://vimeo.com/123" --model base        # smaller/faster speech model
  python3 transcript.py --file talk.mp4                             # uploaded video/audio file
  python3 transcript.py URL --asr-to-english                        # Hindi audio -> English text
  python3 transcript.py "https://youtu.be/VIDEO_ID"                 # fetch (needs internet)
  python3 transcript.py URL --lang hi,en                            # preferred languages, in order
  python3 transcript.py URL --translate en                          # YouTube's own auto-translation
  python3 transcript.py --file captions.srt                         # .srt / .vtt / YouTube json3 / timedtext xml
  python3 transcript.py --file pasted.txt                           # plain pasted transcript
  python3 transcript.py URL --list                                  # show available caption tracks
  python3 transcript.py URL --chunk-minutes 10 --json               # chunks for long videos

Fetching tries, in order: the youtube-transcript-api package if installed,
the watch page's caption tracks, then YouTube's player API (Android client).
Standard library only. Output: title, channel, length, language, whether the
captions are auto-generated, and the transcript as "[mm:ss] text" lines
(merged into ~30-second paragraphs).
Exit codes: 0 ok, 2 no captions on the video, 3 network blocked/failed, 4 bad input.
"""
import argparse
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9", "Cookie": "CONSENT=YES+1; SOCS=CAI"}


class NoCaptions(Exception):
    pass


def video_id(s):
    s = s.strip()
    if re.fullmatch(r"[\w-]{11}", s):
        return s
    u = urllib.parse.urlparse(s if "://" in s else "https://" + s)
    host = (u.hostname or "").replace("www.", "").replace("m.", "")
    if host == "youtu.be":
        return u.path.strip("/").split("/")[0][:11]
    if host.endswith("youtube.com") or host.endswith("youtube-nocookie.com"):
        q = urllib.parse.parse_qs(u.query)
        if "v" in q:
            return q["v"][0][:11]
        m = re.match(r"/(shorts|embed|live|v)/([\w-]{11})", u.path)
        if m:
            return m.group(2)
    raise ValueError("not a YouTube link: %s" % s)


def http(url, data=None, headers=None, timeout=20):
    h = dict(HEADERS)
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def ts(sec):
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return "%d:%02d:%02d" % (h, m, s) if h else "%02d:%02d" % (m, s)


def clean(t):
    t = html.unescape(t or "")
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t

# ------------------------------------------------------------- parsers


def parse_json3(doc):
    out = []
    for ev in doc.get("events", []):
        segs = ev.get("segs")
        if not segs:
            continue
        txt = clean("".join(s.get("utf8", "") for s in segs))
        if txt:
            out.append((ev.get("tStartMs", 0) / 1000.0, txt))
    return out


def parse_xml(text):
    root = ET.fromstring(text)
    out = []
    for el in root.iter():
        if el.tag in ("text", "p"):
            start = el.get("start") or (int(el.get("t", 0)) / 1000.0)
            txt = clean("".join(el.itertext()))
            if txt:
                out.append((float(start), txt))
    return out


def _tc(s):
    s = s.strip().replace(",", ".")
    parts = s.split(":")
    parts = [float(p) for p in parts]
    while len(parts) < 3:
        parts.insert(0, 0.0)
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def parse_srt_vtt(text):
    out, last = [], None
    blocks = re.split(r"\n\s*\n", text.replace("\r", ""))
    for b in blocks:
        lines = [l for l in b.split("\n") if l.strip()]
        for i, l in enumerate(lines):
            m = re.match(r"\s*([\d:.,]+)\s*-->\s*([\d:.,]+)", l)
            if m:
                txt = clean(" ".join(lines[i + 1:]))
                if txt and txt != last:       # auto-captions repeat rolling lines
                    out.append((_tc(m.group(1)), txt))
                    last = txt
                break
    return out


def parse_plain(text):
    """Pasted transcript, with or without timestamps like 0:12 or [01:02:03]."""
    out = []
    pending = None
    for line in text.replace("\r", "").split("\n"):
        line = line.strip()
        if not line:
            continue
        m = re.match(r"^\[?(\d{1,2}(?::\d{2}){1,2})\]?\s*(.*)$", line)
        if m:
            pending = _tc(m.group(1))
            if m.group(2):
                out.append((pending, clean(m.group(2))))
                pending = None
            continue
        out.append((pending if pending is not None else (out[-1][0] if out else 0.0), clean(line)))
        pending = None
    return out


def parse_any(text):
    s = text.lstrip()
    if s.startswith("{"):
        return parse_json3(json.loads(s))
    if s.startswith("<"):
        return parse_xml(s)
    if "-->" in s:
        return parse_srt_vtt(s)
    return parse_plain(text)

# ------------------------------------------------------------- fetching


def pick_track(tracks, langs):
    def code(t):
        return (t.get("languageCode") or "").lower()
    for want in langs:
        for manual_first in (True, False):
            for t in tracks:
                is_auto = t.get("kind") == "asr"
                if code(t).split("-")[0] == want.lower() and is_auto != manual_first:
                    return t
    manual = [t for t in tracks if t.get("kind") != "asr"]
    return (manual or tracks)[0]


def tracks_from_player(pr):
    caps = (pr.get("captions") or {}).get("playerCaptionsTracklistRenderer") or {}
    return caps.get("captionTracks") or []


def meta_from_player(pr, vid):
    vd = pr.get("videoDetails") or {}
    return {"id": vid, "title": vd.get("title"), "channel": vd.get("author"),
            "seconds": int(vd.get("lengthSeconds") or 0) or None, "url": "https://www.youtube.com/watch?v=" + vid}


def player_from_watch(vid):
    page = http("https://www.youtube.com/watch?v=%s&hl=en" % vid)
    m = re.search(r"ytInitialPlayerResponse\s*=\s*(\{.+?\})\s*;\s*(?:var\s|</script>)", page, re.S)
    if not m:
        raise RuntimeError("no player data on the watch page (consent wall or bot check)")
    return json.loads(m.group(1))


def player_from_api(vid):
    body = json.dumps({"videoId": vid, "context": {"client": {"clientName": "ANDROID", "clientVersion": "19.09.37",
                                                               "androidSdkVersion": 30, "hl": "en"}}}).encode()
    txt = http("https://www.youtube.com/youtubei/v1/player?prettyPrint=false", data=body,
               headers={"Content-Type": "application/json",
                        "User-Agent": "com.google.android.youtube/19.09.37 (Linux; U; Android 11) gzip"})
    return json.loads(txt)


def via_library(vid, langs, translate):
    from youtube_transcript_api import YouTubeTranscriptApi  # optional dependency
    api = YouTubeTranscriptApi()
    tl = api.list(vid)
    try:
        t = tl.find_manually_created_transcript(langs)
    except Exception:
        t = tl.find_transcript(langs) if langs else next(iter(tl))
    if translate:
        t = t.translate(translate)
    data = t.fetch()
    rows = [(getattr(x, "start", None) if not isinstance(x, dict) else x["start"],
             clean(getattr(x, "text", None) if not isinstance(x, dict) else x["text"])) for x in data]
    meta = {"id": vid, "title": None, "channel": None, "seconds": None,
            "url": "https://www.youtube.com/watch?v=" + vid, "language": t.language_code,
            "auto_generated": t.is_generated, "translated_to": translate, "source": "youtube-transcript-api"}
    return meta, [r for r in rows if r[1]]


def fetch(vid, langs, translate=None, list_only=False):
    errors = []
    if not list_only:
        try:
            return via_library(vid, langs, translate)
        except ImportError:
            pass
        except Exception as e:
            errors.append("youtube-transcript-api: %s" % e)
    for name, getter in (("watch page", player_from_watch), ("player API", player_from_api)):
        try:
            pr = getter(vid)
        except (urllib.error.URLError, OSError, ValueError, RuntimeError) as e:
            errors.append("%s: %s" % (name, e))
            continue
        status = (pr.get("playabilityStatus") or {}).get("status")
        tracks = tracks_from_player(pr)
        meta = meta_from_player(pr, vid)
        if list_only:
            return meta, tracks
        if not tracks:
            if status and status != "OK":
                errors.append("%s: video %s (%s)" % (name, status,
                                                       (pr.get("playabilityStatus") or {}).get("reason", "")))
                continue
            raise NoCaptions("this video has no captions (the owner turned them off or none exist)")
        t = pick_track(tracks, langs)
        url = t["baseUrl"]
        if translate and t.get("languageCode", "").split("-")[0] != translate:
            url += "&tlang=" + translate
        try:
            raw = http(url + "&fmt=json3")
            rows = parse_json3(json.loads(raw)) if raw.strip().startswith("{") else []
            if not rows:
                rows = parse_xml(http(url))
        except (urllib.error.URLError, OSError, ValueError, ET.ParseError) as e:
            errors.append("%s captions: %s" % (name, e))
            continue
        if not rows:
            errors.append("%s: empty caption track (YouTube may now require a token for this client)" % name)
            continue
        meta.update(language=t.get("languageCode"), auto_generated=t.get("kind") == "asr",
                    translated_to=translate, source=name,
                    track_name=clean(((t.get("name") or {}).get("simpleText")) or
                                     "".join(r.get("text", "") for r in (t.get("name") or {}).get("runs", []))))
        return meta, rows
    raise ConnectionError("; ".join(errors) or "could not reach YouTube")

# ------------------------------------------------------------- any site (yt-dlp) and speech-to-text

MEDIA_EXT = (".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".mp3", ".m4a", ".wav", ".aac", ".ogg", ".opus",
             ".flac", ".3gp")


def is_youtube(url):
    try:
        video_id(url)
        return True
    except ValueError:
        return False


def _ydl():
    try:
        import yt_dlp
        return yt_dlp
    except ImportError:
        raise ConnectionError("yt-dlp is not installed: pip install yt-dlp (it reads 1,000+ video sites)")


def via_ytdlp(url, langs, workdir, cookies_from_browser=None, want_audio=True, max_minutes=180):
    """Captions from the site if it has any; else the audio file for speech-to-text.
    Returns (meta, rows or None, audio_path or None)."""
    import glob
    import os
    yt_dlp = _ydl()
    base = {"quiet": True, "no_warnings": True, "noplaylist": True, "outtmpl": os.path.join(workdir, "v.%(ext)s")}
    if cookies_from_browser:
        base["cookiesfrombrowser"] = (cookies_from_browser,)
    sub_langs = []
    for l in langs:
        sub_langs += [l, l + ".*", l + "-*"]
    opts = dict(base, skip_download=True, writesubtitles=True, writeautomaticsub=True,
                subtitleslangs=sub_langs or ["en.*"], subtitlesformat="json3/vtt/srt/best")
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info(url, download=True)
    except Exception as e:
        raise ConnectionError("yt-dlp could not open the link: %s" % str(e).replace("\n", " ")[:300])
    if info.get("_type") == "playlist" and info.get("entries"):
        info = info["entries"][0]
    meta = {"id": info.get("id"), "title": info.get("title"), "channel": info.get("uploader") or info.get("channel"),
            "seconds": int(info.get("duration") or 0) or None, "url": info.get("webpage_url") or url,
            "site": info.get("extractor_key"), "description": (info.get("description") or "")[:1500]}
    req = info.get("requested_subtitles") or {}
    for lang, sub in req.items():
        files = glob.glob(os.path.join(workdir, "v.%s.*" % lang))
        if not files:
            continue
        rows = parse_any(open(files[0], encoding="utf-8", errors="replace").read())
        if rows:
            auto = lang not in (info.get("subtitles") or {})
            meta.update(language=lang, auto_generated=auto, source="%s captions (yt-dlp)" % (meta["site"] or "site"))
            return meta, rows, None
    if not want_audio:
        raise NoCaptions("the site has no captions for this video, and speech-to-text is off (--no-asr)")
    if meta["seconds"] and meta["seconds"] > max_minutes * 60:
        raise NoCaptions("no captions, and the video is %d min long (over --max-minutes %d for speech-to-text)"
                         % (meta["seconds"] // 60, max_minutes))
    aopts = dict(base, format="bestaudio/best", postprocessors=[
        {"key": "FFmpegExtractAudio", "preferredcodec": "m4a"}])
    try:
        with yt_dlp.YoutubeDL(aopts) as y:
            y.extract_info(url, download=True)
    except Exception as e:
        raise ConnectionError("audio download failed: %s" % str(e).replace("\n", " ")[:300])
    audio = sorted(glob.glob(os.path.join(workdir, "v.*")), key=os.path.getsize)[-1]
    return meta, None, audio


def transcribe(path, lang=None, model_size="small", translate=False):
    """Speech-to-text with faster-whisper (preferred) or openai-whisper, run locally.
    The model (~75 MB tiny ... ~470 MB small) downloads once on first use."""
    task = "translate" if translate else "transcribe"
    lang = (lang or "").split(",")[0] or None
    try:
        from faster_whisper import WhisperModel
        try:
            model = WhisperModel(model_size, device="auto", compute_type="int8")
        except Exception as e:
            raise ConnectionError("could not load the %s speech model (first use downloads it from Hugging Face): "
                                  "%s" % (model_size, str(e)[:200]))
        segs, info = model.transcribe(path, language=lang, task=task, vad_filter=True)
        rows = [(s.start, clean(s.text)) for s in segs if clean(s.text)]
        return rows, {"language": info.language, "asr": "faster-whisper " + model_size}
    except ImportError:
        pass
    try:
        import whisper
    except ImportError:
        raise ConnectionError("no speech-to-text engine: pip install faster-whisper (needs ffmpeg)")
    try:
        model = whisper.load_model(model_size)
    except Exception as e:
        raise ConnectionError("could not load the whisper %s model: %s" % (model_size, str(e)[:200]))
    res = model.transcribe(path, language=lang, task=task)
    rows = [(s["start"], clean(s["text"])) for s in res.get("segments", []) if clean(s["text"])]
    return rows, {"language": res.get("language"), "asr": "openai-whisper " + model_size}


def media_seconds(path):
    import subprocess
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                              "default=nw=1:nk=1", path], capture_output=True, text=True, timeout=60).stdout
        return int(float(out.strip()))
    except Exception:
        return None

# ------------------------------------------------------------- output


def paragraphs(rows, seconds=30):
    out, cur, start = [], [], None
    for t, txt in rows:
        if start is None:
            start = t or 0
        gap = (t or 0) - start
        if cur and gap >= seconds and (re.search(r"[.?!।]$", cur[-1]) or gap >= 1.5 * seconds):
            out.append((start, " ".join(cur)))
            cur, start = [], t
        cur.append(txt)
    if cur:
        out.append((start or 0, " ".join(cur)))
    return out


def chunks(paras, minutes):
    out, cur, start = [], [], None
    for t, txt in paras:
        if start is None:
            start = t
        if cur and t - start >= minutes * 60:
            out.append({"from": ts(start), "to": ts(t), "text": "\n".join(cur)})
            cur, start = [], t
        cur.append("[%s] %s" % (ts(t), txt))
    if cur:
        out.append({"from": ts(start), "to": ts(paras[-1][0]), "text": "\n".join(cur)})
    return out


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("url", nargs="?")
    a.add_argument("--file", help="caption/transcript file instead of fetching")
    a.add_argument("--lang", default="en", help="preferred languages, comma list (default en)")
    a.add_argument("--translate", help="ask YouTube to translate the captions to this language code")
    a.add_argument("--list", action="store_true", help="list caption tracks and exit")
    a.add_argument("--para-seconds", type=int, default=30)
    a.add_argument("--chunk-minutes", type=int, default=0)
    a.add_argument("--json", action="store_true")
    a.add_argument("--out", help="also write the transcript text to this file")
    a.add_argument("--model", default="small", help="speech-to-text model: tiny, base, small, medium, large-v3")
    a.add_argument("--no-asr", action="store_true", help="captions only, never transcribe audio")
    a.add_argument("--max-minutes", type=int, default=180, help="longest video to transcribe from audio")
    a.add_argument("--cookies-from-browser", help="chrome/firefox/safari: for login-only videos (user's own machine)")
    a.add_argument("--asr-to-english", action="store_true", help="speech-to-text straight into English")
    args = a.parse_args(argv)
    langs = [x.strip() for x in args.lang.split(",") if x.strip()]
    import os
    import tempfile
    try:
        if args.file and args.file.lower().endswith(MEDIA_EXT):
            rows, info = transcribe(args.file, args.lang if args.lang != "en" else None, args.model,
                                    args.asr_to_english)
            meta = {"id": None, "title": os.path.basename(args.file), "source": info["asr"] + " (speech-to-text)",
                    "auto_generated": True, "language": info["language"], "url": args.url,
                    "seconds": media_seconds(args.file)}
        elif args.file:
            rows = parse_any(open(args.file, encoding="utf-8-sig").read())
            meta = {"id": None, "title": None, "source": "file " + args.file, "auto_generated": None,
                    "language": None, "url": args.url}
            if args.url and is_youtube(args.url):
                meta["id"] = video_id(args.url)
                meta["url"] = "https://www.youtube.com/watch?v=" + meta["id"]
        elif args.url:
            yt = is_youtube(args.url)
            if args.list and yt:
                meta, tracks = fetch(video_id(args.url), langs, list_only=True)
                print("%s - %s" % (meta.get("title"), meta.get("channel")))
                for t in tracks:
                    print("  %-8s %s%s" % (t.get("languageCode"), "auto-generated " if t.get("kind") == "asr" else "",
                                           (t.get("name") or {}).get("simpleText", "")))
                return 0
            meta = rows = None
            first_err = None
            if yt:
                try:
                    meta, rows = fetch(video_id(args.url), langs, args.translate)
                except (NoCaptions, ConnectionError) as e:
                    first_err = e
            if rows is None:
                work = tempfile.mkdtemp(prefix="vid-")
                try:
                    meta, rows, audio = via_ytdlp(args.url, langs, work, args.cookies_from_browser,
                                                  not args.no_asr, args.max_minutes)
                except ConnectionError as e:
                    if first_err:
                        raise ConnectionError("%s | %s" % (first_err, e))
                    raise
                if audio:
                    print("No captions on the site: transcribing the audio with speech-to-text (%s model)..."
                          % args.model, file=sys.stderr)
                    rows, info = transcribe(audio, args.lang if args.lang != "en" else None, args.model,
                                            args.asr_to_english)
                    meta.update(language=info["language"], auto_generated=True,
                                source=info["asr"] + " (speech-to-text)")
        else:
            a.error("give a video URL or --file")
    except ValueError as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 4
    except NoCaptions as e:
        print("NO CAPTIONS: %s" % e, file=sys.stderr)
        return 2
    except ConnectionError as e:
        print("FETCH FAILED: %s\nFallbacks: paste the transcript (YouTube: Show transcript), attach a .srt/.vtt "
              "file, or upload the video/audio file itself; then run with --file." % e, file=sys.stderr)
        return 3
    if not rows:
        print("ERROR: no transcript text found", file=sys.stderr)
        return 4
    paras = paragraphs(rows, args.para_seconds)
    end = rows[-1][0] or 0
    meta.setdefault("seconds", None)
    meta["seconds"] = meta.get("seconds") or int(end)
    words = sum(len(t.split()) for _, t in rows)
    meta["words"] = words
    text = "\n".join("[%s] %s" % (ts(t), p) for t, p in paras)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    if args.json:
        doc = {"meta": meta, "paragraphs": [{"t": ts(t), "s": round(t, 1), "text": p} for t, p in paras]}
        if args.chunk_minutes:
            doc["chunks"] = chunks(paras, args.chunk_minutes)
        print(json.dumps(doc, ensure_ascii=False, indent=1))
        return 0
    print("TITLE: %s" % (meta.get("title") or "?"))
    print("CHANNEL: %s" % (meta.get("channel") or "?"))
    print("URL: %s" % (meta.get("url") or "?"))
    print("LENGTH: %s  WORDS: %d  LANGUAGE: %s%s%s  SOURCE: %s" % (
        ts(meta["seconds"]), words, meta.get("language") or "?",
        " (auto-generated)" if meta.get("auto_generated") else "",
        " -> translated to %s" % meta["translated_to"] if meta.get("translated_to") else "", meta.get("source")))
    print("---")
    if args.chunk_minutes:
        for c in chunks(paras, args.chunk_minutes):
            print("=== CHUNK %s-%s ===" % (c["from"], c["to"]))
            print(c["text"])
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
