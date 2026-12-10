---
name: video-summarizer
description: >-
  Summarize any online video from its link: YouTube (incl. Shorts and live),
  Instagram reels, X/Twitter, Facebook, Vimeo, LinkedIn, TED, Reddit,
  Dailymotion, news sites, direct .mp4 links and 1,000+ other sites, or an
  uploaded video/audio file. Uses the video's own captions when it has them,
  otherwise transcribes the audio with speech-to-text (Whisper, run locally),
  in any language including Hindi/Hinglish. Writes a TL;DR, timestamped key
  points, sections, numbers and claims, and action items. Use when the user
  shares a video link or file and says "summarize", "what is this video
  about", "key points", "notes", "TL;DR", "transcript", "is this worth
  watching", or just pastes a video link.
argument-hint: "[video URL or file] [quick|detailed|notes]"
---

# video-summarizer

Turns a video link into a summary the user can trust: every point comes from the
video's own words, with a timestamp to check it.

`${CLAUDE_SKILL_DIR}` is this skill's folder.

```bash
python3 "${CLAUDE_SKILL_DIR}/transcript.py" "<URL>" --out transcript.txt      # any site
python3 "${CLAUDE_SKILL_DIR}/transcript.py" "<URL>" --lang hi,en             # preferred caption/audio language
python3 "${CLAUDE_SKILL_DIR}/transcript.py" "<URL>" --translate en           # YouTube's caption translation
python3 "${CLAUDE_SKILL_DIR}/transcript.py" "<URL>" --asr-to-english         # speech-to-text straight to English
python3 "${CLAUDE_SKILL_DIR}/transcript.py" "<URL>" --model base             # faster, less accurate speech model
python3 "${CLAUDE_SKILL_DIR}/transcript.py" "<URL>" --chunk-minutes 10       # long videos, in chunks
python3 "${CLAUDE_SKILL_DIR}/transcript.py" --file video.mp4                 # uploaded video or audio
python3 "${CLAUDE_SKILL_DIR}/transcript.py" --file pasted.txt "<URL>"        # pasted text / .srt / .vtt
```

## How it gets the words

1. **YouTube**: its own caption tracks (fast; needs nothing installed).
2. **Any other site, or YouTube without captions**: `yt-dlp` reads the site's captions.
3. **No captions anywhere**: `yt-dlp` downloads only the audio and **faster-whisper**
   transcribes it on this machine. The speech model downloads once on first use
   (`small` ~470 MB, default; `base` ~140 MB; `tiny` ~75 MB) and is cached.
4. **Uploaded file** (.mp4, .mov, .mkv, .webm, .mp3, .m4a, .wav ...): transcribed directly.

Setup, once: `pip install yt-dlp faster-whisper` and ffmpeg (`brew install ffmpeg`,
`winget install ffmpeg`, or `apt install ffmpeg`). If a package is missing, install it with
the user's go-ahead and say so. Speech-to-text takes roughly 1-3 minutes per 10 minutes of
audio on a laptop with `small`; offer `--model base` for long videos or slow machines.

Exit codes: 0 ok, 2 no captions and speech-to-text off/too long, 3 site/model unreachable,
4 bad input.

## Steps

1. **Get the transcript.** Run the script. Read the header: title, channel/uploader,
   length, language, and SOURCE (site captions, auto-captions, or speech-to-text).
   - Non-English and the user writes in English: summarize in the user's language anyway
     (read Hindi/Hinglish directly), or use `--asr-to-english` / `--translate en`.
   - Login-only videos (private Instagram/Facebook): on the user's own computer the script
     can use their browser's existing sign-in: `--cookies-from-browser chrome`. Never ask for
     a password, and never use it for videos the user isn't allowed to view.
   - Exit 3 (site, or the speech model's download, is blocked here): try a web fetch of the
     link for the title and description only. Then ask for one of: the transcript pasted in
     (YouTube: description > Show transcript), a .srt/.vtt file, or the video/audio file
     itself uploaded here. Run `--file` on whatever they give.
   - Never summarize from the title or description as if it were the video. If that is all
     there is, say so and label it.
2. **Long videos** (over ~30 minutes or ~6,000 words): use `--chunk-minutes 10`, note each
   chunk's points with timestamps, then write the summary from the notes. Read all of it.
3. **Write the summary** below, at the length asked for (default standard). Link timestamps
   where the site supports it (YouTube `&t=SECONDSs`, Vimeo `#t=SECONDSs`); elsewhere give
   plain [mm:ss].
4. **Check it.** Every claim, number and name must appear in the transcript. Auto-captions
   and speech-to-text mishear names, tickers and numbers: flag doubtful ones as
   "(transcript says X; may be misheard)". Never fill gaps from general knowledge as if the
   speaker said it.
5. **Clean up**: the downloaded audio sits in a temp folder; it is only for transcription.
   Don't keep or share the media.

## The summary

**Title** (channel/uploader, site, length, transcript source)

**TL;DR**: 2-3 sentences: what the video is, its main conclusion.

**Key points**: 5-8 bullets, each one idea in your own words, each with its timestamp.

**Sections** (standard and detailed): the video's parts in order, one line each, with start times.

**Numbers and claims**: figures, prices, dates, predictions, promised results, with timestamps.
For finance, trading, health or legal videos, mark claims the video gives no evidence for, and
note any sponsorship, paid course, referral code or affiliate link the speaker mentions.

**Action items / how-to steps** if the video teaches something.

**Worth watching?** One line: who it's for, and which part to jump to.

Lengths: **quick** = TL;DR + 5 bullets (reels and shorts: TL;DR + 3 bullets).
**standard** = everything above, about one screen. **detailed** / **notes** = section-by-section
notes with sub-points. Offer a follow-up: questions about the video, a quiz, or comparing videos.

## Rules

- Summarize in your own words. Quote the speaker only when the exact wording matters, briefly
  (under 15 words), a couple of times at most. The transcript is the creator's work: don't
  paste it back in full. If the user wants the full text of their own video, hand them the
  saved file; for others' videos point them to the platform's own transcript feature.
- Say what the video says, not whether it's true, unless asked to evaluate; then keep the
  evaluation separate from the summary.
- Answer in the user's language (Hindi, Hinglish or English as they write).
- Never invent a timestamp. If the transcript has none (plain paste), leave times out.
