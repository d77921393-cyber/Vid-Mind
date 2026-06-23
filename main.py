import os
import re
import json
import tempfile
import subprocess
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import yt_dlp
import whisper

app = FastAPI(title="VidMind Backend")

# Allow all origins (your web app can call this)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load Whisper model once at startup (tiny = fast, base = more accurate)
print("Loading Whisper model...")
whisper_model = whisper.load_model("base")
print("Whisper model ready.")


class VideoRequest(BaseModel):
    url: str


def detect_platform(url: str) -> str:
    if "youtube.com" in url or "youtu.be" in url:
        return "youtube"
    if "instagram.com" in url:
        return "instagram"
    return "unknown"


def get_youtube_transcript(url: str) -> dict:
    """Try to get YouTube auto-captions first (faster), fall back to Whisper."""
    ydl_opts_info = {
        "quiet": True,
        "skip_download": True,
        "writeautomaticsub": True,
        "subtitleslangs": ["en"],
    }

    info = {}
    transcript = ""

    with yt_dlp.YoutubeDL(ydl_opts_info) as ydl:
        try:
            meta = ydl.extract_info(url, download=False)
            info["title"] = meta.get("title", "")
            info["author"] = meta.get("uploader", "")
            info["thumbnail"] = meta.get("thumbnail", "")
            info["duration"] = meta.get("duration", 0)
            info["view_count"] = meta.get("view_count", 0)

            # Try getting subtitles
            subs = meta.get("automatic_captions", {}) or meta.get("subtitles", {})
            en_subs = subs.get("en") or subs.get("en-US") or subs.get("en-GB")
            if en_subs:
                # Find json3 format
                for fmt in en_subs:
                    if fmt.get("ext") == "json3":
                        import urllib.request
                        with urllib.request.urlopen(fmt["url"]) as r:
                            cap_data = json.loads(r.read())
                        events = cap_data.get("events", [])
                        transcript = " ".join(
                            "".join(s.get("utf8", "") for s in e.get("segs", []))
                            for e in events if e.get("segs")
                        ).strip()
                        break
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"YouTube error: {str(e)}")

    # If no transcript from captions, use Whisper
    if not transcript:
        transcript = transcribe_audio(url)

    info["transcript"] = transcript[:10000]
    info["platform"] = "youtube"
    return info


def get_instagram_data(url: str) -> dict:
    """Download Instagram reel and transcribe with Whisper."""
    info = {}

    ydl_opts_meta = {
        "quiet": True,
        "skip_download": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts_meta) as ydl:
            meta = ydl.extract_info(url, download=False)
            info["title"] = meta.get("title", "") or meta.get("description", "Instagram Reel")
            info["author"] = meta.get("uploader", "") or meta.get("channel", "")
            info["thumbnail"] = meta.get("thumbnail", "")
            info["duration"] = meta.get("duration", 0)
            info["caption"] = meta.get("description", "")
    except Exception as e:
        info["title"] = "Instagram Reel"
        info["author"] = ""
        info["thumbnail"] = ""
        info["caption"] = ""

    # Transcribe audio with Whisper
    try:
        transcript = transcribe_audio(url)
        info["transcript"] = transcript[:10000]
    except Exception as e:
        info["transcript"] = info.get("caption", "")

    info["platform"] = "instagram"
    return info


def transcribe_audio(url: str) -> str:
    """Download audio and transcribe with Whisper."""
    with tempfile.TemporaryDirectory() as tmpdir:
        audio_path = os.path.join(tmpdir, "audio.mp3")

        ydl_opts = {
            "quiet": True,
            "format": "bestaudio/best",
            "outtmpl": os.path.join(tmpdir, "audio.%(ext)s"),
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "96",
            }],
            # Instagram sometimes needs cookies — add yours here if needed
            # "cookiefile": "/app/cookies.txt",
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        # Find the downloaded file
        for f in os.listdir(tmpdir):
            if f.endswith(".mp3") or f.endswith(".m4a") or f.endswith(".webm"):
                audio_path = os.path.join(tmpdir, f)
                break

        if not os.path.exists(audio_path):
            return ""

        result = whisper_model.transcribe(audio_path, fp16=False)
        return result.get("text", "").strip()


@app.get("/")
def root():
    return {"status": "VidMind backend running ✓"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/analyze")
async def analyze(req: VideoRequest):
    url = req.url.strip()
    platform = detect_platform(url)

    if platform == "unknown":
        raise HTTPException(status_code=400, detail="Only YouTube and Instagram URLs are supported.")

    if platform == "youtube":
        data = get_youtube_transcript(url)
    else:
        data = get_instagram_data(url)

    return data
