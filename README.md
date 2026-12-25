# Video Summarizer: Claude Skill for YouTube, Instagram, X and 1,000+ Sites

**[Website](https://busykya.github.io/video-summarizer-skill/)** · [Install](#install) · [FAQ](#faq)


Give Claude a link to **any online video** and get a summary you can check: a
TL;DR, timestamped key points, sections, numbers and claims, and action items.

Works with YouTube (incl. Shorts and live), Instagram reels, X/Twitter,
Facebook, Vimeo, LinkedIn, TED, Reddit, Dailymotion, news sites, direct .mp4
links and 1,000+ other sites, or an uploaded video/audio file. Any language,
including Hindi and Hinglish.

By **Prabhat Kumar Malviya** ([@busykya](https://github.com/busykya)). MIT.

## How it gets the words

1. **YouTube**: the video's own caption tracks (no extra packages).
2. **Other sites**: the site's captions via [yt-dlp](https://github.com/yt-dlp/yt-dlp).
3. **No captions**: downloads only the audio and transcribes it locally with
   [faster-whisper](https://github.com/SYSTRAN/faster-whisper).
4. **Uploaded file**: .mp4, .mov, .mkv, .webm, .mp3, .m4a, .wav and more, transcribed directly.
5. **Blocked network**: paste the transcript or attach a .srt/.vtt file.

## Install

**Claude Code, as a plugin:**

```text
/plugin marketplace add busykya/video-summarizer-skill
/plugin install video-summarizer@busykya-video
```

Paste into Claude:

```
https://github.com/busykya/video-summarizer-skill

install skill
```

Or copy the folder for Claude Code: `cp -r video-summarizer ~/.claude/skills/`

One-time setup for sites other than YouTube and for speech-to-text:

```bash
pip install yt-dlp faster-whisper
# and ffmpeg: brew install ffmpeg | winget install ffmpeg | apt install ffmpeg
```

The speech model downloads once on first use (`small` ~470 MB by default;
`--model base` ~140 MB, `--model tiny` ~75 MB) and is cached.

## Use

Just paste a link: "summarize this", "key points", "notes", "is this worth
watching?". Lengths: **quick**, **standard** (default), **detailed / notes**.

The script on its own:

```bash
python3 video-summarizer/transcript.py "https://www.instagram.com/reel/XXXX/"
python3 video-summarizer/transcript.py "https://youtu.be/VIDEO_ID" --lang hi,en
python3 video-summarizer/transcript.py --file talk.mp4 --asr-to-english
python3 video-summarizer/transcript.py "<URL>" --chunk-minutes 10 --json
```

## Fine print

- Summaries are written in Claude's own words with a few short quotes at most;
  the skill does not republish creators' transcripts.
- Auto-captions and speech-to-text can mishear names and numbers; the summary flags doubtful ones.
- Login-only videos use your browser's existing sign-in on your own computer
  (`--cookies-from-browser chrome`). The skill never asks for passwords.
- Downloaded audio is only for transcription and stays in a temp folder.

## FAQ

**Can Claude summarize a YouTube video from its link?**
Yes, with this skill. It reads the video's captions, or transcribes the audio when there are none.

**Does it work with Instagram reels and X videos?**
Yes, after a one-time install of yt-dlp, faster-whisper and ffmpeg.

**Does it work in Hindi?**
Yes. It handles Hindi and Hinglish, and can transcribe straight to English.

**Is my audio uploaded for transcription?**
No. Speech-to-text runs on your own computer. Claude then reads the transcript to write the summary.

## Related projects

- [Ads Audit Optimizer: Google Ads and Meta Ads audit skills](https://github.com/busykya/ads-audit-optimizer)
- [Lead Generation Audit skill for Meta and Google Ads](https://github.com/busykya/lead-gen-research-audit-skill)

## More free tools

Need help writing the prompt? Try the free [AI prompt generator](https://www.brandmanthan.com/ai-prompt-generator/) from [BrandManthan](https://www.brandmanthan.com/), a digital marketing consultancy in Mumbai.
