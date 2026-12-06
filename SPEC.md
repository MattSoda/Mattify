# SPEC.md — Mattify Technical & Song DNA Specification

## 1. Database Schema (PostgreSQL + `pgvector`)

Enable extension: `CREATE EXTENSION IF NOT EXISTS vector;`

### `users`
| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `BIGINT PK` | Telegram `user.id` |
| `username` | `VARCHAR` | Nullable |
| `first_name` | `VARCHAR` | Display name |
| `created_at` | `TIMESTAMPTZ` | Default `now()` |

### `tracks`
| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `UUID PK` | Default `gen_random_uuid()` |
| `isrc` | `VARCHAR UNIQUE` | Nullable, indexed for deduplication |
| `title` | `VARCHAR NOT NULL` | Indexed |
| `artist` | `VARCHAR NOT NULL` | Indexed |
| `album` | `VARCHAR` | Nullable |
| `duration_sec` | `INTEGER` | Track length in seconds |
| `cover_url` | `TEXT` | Album artwork URL or cached file |
| `telegram_file_id` | `VARCHAR` | Permanent `file_id` in private storage channel |
| `status` | `VARCHAR` | `processing`, `ready`, `failed` |
| `bpm` | `FLOAT` | Raw tempo (e.g., `124.0`) |
| `energy` | `FLOAT` | Normalized `0.0` – `1.0` |
| `valence` | `FLOAT` | Normalized `0.0` – `1.0` (sad/dark to happy/bright) |
| `acousticness` | `FLOAT` | Normalized `0.0` – `1.0` |
| `danceability` | `FLOAT` | Normalized `0.0` – `1.0` |
| `dna_vector` | `VECTOR(32)` | L2-normalized acoustic embedding (MFCCs + chroma + spectral + rhythm) |
| `created_at` | `TIMESTAMPTZ` | Default `now()` |

### `playlists` & `playlist_tracks`
- **`playlists`:** `id (UUID PK)`, `owner_id (FK -> users.id)`, `title (VARCHAR)`, `description (TEXT)`, `cover_url (TEXT)`, `is_public (BOOLEAN)`, `share_slug (VARCHAR UNIQUE)`, `created_at (TIMESTAMPTZ)`.
- **`playlist_tracks`:** `playlist_id (FK)`, `track_id (FK)`, `position (INTEGER)`, `added_at (TIMESTAMPTZ)`. Composite PK `(playlist_id, track_id)`.

---

## 2. Song DNA Extraction Pipeline (`librosa`)

When a track audio file is ingested in the ARQ worker:
1. Load a 45-second center crop at `sr=22050` mono via `librosa.load(..., offset=..., duration=45.0)` for fast, consistent analysis.
2. Extract features:
   - **Tempo (`bpm`):** `librosa.beat.beat_track()`
   - **Energy:** Normalized RMS energy (`librosa.feature.rms`)
   - **Acousticness:** Inverse ratio of high-frequency spectral rolloff & percussive energy (`librosa.effects.hpss`)
   - **Valence:** Major/minor chroma profile correlation + spectral centroid brightness
   - **Danceability:** Beat strength regularity + onset autocorrelation
   - **32-Dim `dna_vector`:** Concatenate `[mean(20 MFCCs), mean(7 spectral_contrast_bands), normalized(bpm, energy, valence, acousticness, danceability)]`, then L2-normalize.

### Vibe Recommendation Query
```sql
SELECT id, title, artist, cover_url, bpm, energy, valence, acousticness,
       1 - (dna_vector <=> :seed_vector) AS similarity
FROM tracks
WHERE status = 'ready'
  AND id != :seed_track_id
  AND bpm BETWEEN :min_bpm AND :max_bpm
  AND energy BETWEEN :min_energy AND :max_energy
ORDER BY dna_vector <=> :seed_vector ASC
LIMIT 20;
```

---

## 3. Core API Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/me` | Verify Telegram `initData`, upsert user, return user profile |
| `GET` | `/api/tracks/search?q=` | Search local DB + external metadata; trigger ingestion if selected |
| `POST` | `/api/tracks/ingest` | Queue external track URL or metadata match for background download & DNA extraction |
| `POST` | `/api/tracks/identify` | Accept `multipart/form-data` audio snippet from mic, identify song, auto-ingest |
| `GET` | `/api/tracks/{id}/stream` | HTTP Range-capable audio proxy streaming from Telegram `file_id` |
| `GET` | `/api/tracks/{id}/similar` | Return Song DNA similar tracks (accepts optional `energy`, `bpm`, `acousticness` overrides) |
| `GET/POST` | `/api/playlists` | List user playlists or create a new customizable playlist |
| `PATCH/DELETE` | `/api/playlists/{id}` | Edit title, cover, visibility, or delete playlist |
| `POST/PUT` | `/api/playlists/{id}/tracks` | Add track or update track ordering (`positions[]`) |