# VidMind Backend

FastAPI server that downloads and transcribes YouTube & Instagram videos using yt-dlp + Whisper AI.

## Deploy on Railway (free)

1. Upload this folder to a GitHub repo
2. Go to railway.app → New Project → Deploy from GitHub
3. Select your repo — Railway auto-detects everything
4. After deploy (~5 min), copy your Railway URL
5. Paste it in the VidMind web app's "Backend URL" field

## What it does
- Downloads video audio via yt-dlp
- Transcribes with OpenAI Whisper (runs locally on Railway)
- Returns transcript + metadata as JSON to your web app
