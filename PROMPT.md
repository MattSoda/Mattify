Mattify — Master Build Prompt

Build Mattify, a Telegram Mini App (Web App) + Telegram Bot music platform that allows users to listen to any song, recognize ambient music via microphone, build customizable playlists, and discover tracks through Song DNA (acoustic feature and vibe similarity search).

1. Product Overview & Core User Flows

Universal Song Ingestion & Playback ("Listen to Any Song"):

On-Demand Search: Users search by track, artist, or paste a track URL. The backend queries metadata (Deezer/MusicBrainz APIs) and checks the local database. If cached, stream immediately; if not, resolve the audio stream on the fly, extract its Song DNA, upload the audio to a private Telegram storage channel to capture a permanent file_id, and save the record.

Chat Forwarding & Direct Upload: Users can forward any .mp3/.m4a/.flac file directly to the Mattify Telegram bot or upload via the Mini App. The bot parses ID3 tags, extracts Song DNA, and adds the track to the user's library.

Live Audio Recognition ("Listen"): A prominent mic button in the Mini App (and voice-note handler in the bot) captures a 6–8 second audio snippet, identifies the track via AudD or shazamio, and auto-adds it to the user's "Identified" playlist.

Persistent Mini App Player: Bottom-docked player supporting play/pause, scrubbing, queue management, background playback, and a "Send to Telegram Chat" button (using send_audio with file_id for native background playback when Telegram is minimized).

Customizable Playlists:

Full CRUD for playlists (custom title, description, cover image upload or auto-generated 4-track mosaic, reorderable tracks, collaborative/shareable deep links via t.me/<bot_username>?startapp=playlist_<id>).

Song DNA & Vibe Discovery:

Every ingested track receives a Song DNA profile:

Human-readable traits (0–100 scale): Tempo (BPM), Energy, Valence/Mood, Acousticness, Danceability.

Dense Vector Embedding: Extracted acoustic feature vector stored in pgvector.

Vibe Search & Radio: Users can tap "More Like This" on any track or adjust interactive DNA sliders (e.g., Higher Energy, Slower Tempo, More Acoustic) to query nearest-neighbor tracks via cosine similarity.

2. Tech Stack

Frontend (Telegram Mini App): React 19 + TypeScript + Vite + Tailwind CSS + @telegram-apps/sdk-react + Lucide Icons.

Bot & Backend API: Python 3.12 + FastAPI + aiogram (v3) running in a unified async service (webhook mode in production, polling in dev).

Database & Vector Store: PostgreSQL 16 with pgvector extension + SQLAlchemy (async) + Alembic.

Audio & Song DNA Pipeline: yt-dlp, ffmpeg, librosa (or essentia), mutagen (ID3 tags), shazamio / AudD API.

Caching & Background Jobs: Redis + ARQ (async task queue for non-blocking audio ingestion and DNA extraction).

3. UI/UX Direction (Mattify Aesthetic)

Theme: Sleek, dark-first interface adapting dynamically to Telegram theme parameters (themeParams) with a signature Mattify Emerald/Neon-Mint (#10B981) and Deep Obsidian (#090D16) accent palette.

Navigation (Bottom Tab Bar):

Home / Discover: Quick-play history, Vibe Radio starter cards, trending cached tracks.

Search & Listen: Unified search bar + floating pulsing Mic ("Identify Song") button + Song DNA filter drawer.

Library: Custom playlists, Liked Songs, Identified History, and Upload Track modal.

Song DNA Visualizer: Compact radar/bar badge on the Now Playing screen displaying Energy, Tempo, Mood, and Acousticness, plus a "Tune Vibe" drawer with live sliders.

4. Phased Implementation Plan

Phase 1: Foundation, Auth & Database

Initialize project structure (/backend, /frontend).

Implement Telegram initData HMAC-SHA256 verification middleware in FastAPI so every API call is securely tied to telegram_user_id.

Create PostgreSQL models (users, tracks, playlists, playlist_tracks) with pgvector support.

Phase 2: Ingestion Pipeline & Telegram Storage Caching

Build the background worker (ARQ) that downloads/processes tracks, extracts ID3 metadata, runs librosa to compute Song DNA metrics + vector embedding, and uploads the audio to the configured STORAGE_CHANNEL_ID via the bot to store the file_id.

Implement /api/tracks/search, /api/tracks/stream/{track_id}, and /api/tracks/identify.

Wire up aiogram bot handlers for forwarded audio files and voice notes.

Phase 3: Mini App Player & Custom Playlists

Build the React Mini App with persistent audio player (<audio> + Media Session API for lock-screen controls).

Build Playlist CRUD endpoints and UI (drag-to-reorder, cover customization, Telegram switchInlineQuery sharing).

Phase 4: Song DNA Engine & Vibe Recommendations

Implement cosine-similarity vector query in PostgreSQL (embedding <=> :target_vector) weighted by user slider adjustments (BPM range, Energy, Acousticness).

Build the "Vibe Radio" infinite queue mode that automatically appends matching tracks when the queue runs low.

5. Environment Variables Required

BOT_TOKEN=
BOT_USERNAME=
STORAGE_CHANNEL_ID=        # Private Telegram channel ID (e.g. -100xxxxxxxxxx)
WEBAPP_URL=                # Public HTTPS URL for the Telegram Mini App
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/mattify
REDIS_URL=redis://localhost:6379/0
AUDD_API_KEY=              # Optional fallback for shazamio
