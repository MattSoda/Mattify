# AGENTS.md — Mattify Engineering Rules & Conventions

This file provides strict architectural guidelines and conventions for AI coding agents working on **Mattify**.

---

## 1. Repository Structure

```text
mattify/
├── AGENTS.md               # Agent instructions & architectural rules
├── PROMPT.md               # Master product & implementation specification
├── SPEC.md                 # Database schema, API contracts & Song DNA math
├── docker-compose.yml      # Postgres (pgvector) + Redis
├── backend/
│   ├── app/
│   │   ├── main.py         # FastAPI entry + aiogram webhook/lifespan
│   │   ├── config.py       # Pydantic Settings
│   │   ├── auth.py         # Telegram WebApp initData HMAC validation
│   │   ├── models.py       # SQLAlchemy + pgvector models
│   │   ├── bot/            # aiogram routers (audio forward, voice ID, /start)
│   │   ├── api/            # FastAPI routers (tracks, playlists, dna, stream)
│   │   └── workers/        # ARQ background tasks (ingestion, DNA extraction)
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── components/     # PersistentPlayer, DnaVisualizer, PlaylistCard
    │   ├── pages/          # Discover, SearchListen, Library, PlaylistDetail
    │   ├── store/          # Zustand player & queue state
    │   └── lib/            # Telegram SDK wrapper & typed API client
    └── package.json
```

---

## 2. Non-Negotiable Engineering Rules

1. **Telegram Security (`initData`):**
   - Never trust a raw `user_id` sent in a JSON body or query parameter.
   - All `/api/*` routes (except `/api/tracks/stream/{id}` signed URLs) MUST validate the `Authorization: tma <initData>` header using `BOT_TOKEN` HMAC-SHA256 verification.
2. **Non-Blocking Audio Processing:**
   - Never run `yt-dlp`, `ffmpeg`, or `librosa` directly inside a FastAPI request handler or `aiogram` message handler. Always enqueue heavy audio tasks into Redis/ARQ and return a job/track status (`processing` | `ready` | `failed`) immediately.
3. **Telegram `file_id` Caching First:**
   - Always check if a track (by `isrc` or normalized `title + artist` hash) already exists in PostgreSQL with a valid `telegram_file_id` before fetching external sources.
   - When streaming to the Mini App HTML5 `<audio>` player, proxy or resolve the Telegram file stream with HTTP `Range` (206 Partial Content) support so users can scrub/seek tracks smoothly.
4. **Song DNA Consistency:**
   - Always normalize extracted acoustic features (`bpm`, `energy`, `valence`, `acousticness`, `danceability`) to `[0.0, 1.0]` floats and L2-normalize the `dna_vector` before storing in `pgvector`.
5. **Frontend Telegram UX:**
   - Always call `webApp.ready()` and `webApp.expand()` on mount.
   - Respect Telegram safe-area insets (`--tg-viewport-content-safe-area-inset-top/bottom`) so the persistent mini-player never overlaps Telegram's native bottom bar.
   - Integrate the browser `navigator.mediaSession` API whenever a track plays so lock-screen metadata, artwork, and next/previous controls work on iOS and Android.

---

## 3. Code Style & Quality

- **Python:** Use strict type hints, `async/await` everywhere, Pydantic v2 schemas, and `ruff` formatting.
- **TypeScript:** Strict mode enabled (`noImplicitAny: true`), functional React components, Zustand for global audio player state, and TanStack Query for API caching.
- **Error Handling:** External audio sources and recognition APIs can fail or rate-limit. Always handle timeouts gracefully and surface clean toast notifications in the Mini App.