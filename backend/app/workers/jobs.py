import asyncio
import io
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from aiogram import Bot
from arq.connections import RedisSettings
from mutagen import File as MutagenFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import get_settings
from app.database import engine
from app.models import Track, TrackOwner, User

settings = get_settings()


def normalize_feature(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def extract_dna(audio_path: str) -> dict[str, Any]:
    try:
        import librosa
    except ImportError as exc:
        raise RuntimeError("librosa is required for Song DNA extraction") from exc

    audio, sample_rate = librosa.load(audio_path, sr=22050, mono=True, offset=10.0, duration=45.0)
    if audio.size == 0:
        raise ValueError("Audio file contains no samples")

    tempo, _ = librosa.beat.beat_track(y=audio, sr=sample_rate)
    rms = librosa.feature.rms(y=audio).mean()
    chroma = librosa.feature.chroma_cqt(y=audio, sr=sample_rate)
    spectral_centroid = librosa.feature.spectral_centroid(y=audio, sr=sample_rate).mean()
    spectral_contrast = librosa.feature.spectral_contrast(y=audio, sr=sample_rate).mean(axis=1)
    mfcc = librosa.feature.mfcc(y=audio, sr=sample_rate, n_mfcc=20).mean(axis=1)

    bpm = float(np.asarray(tempo).reshape(-1)[0])
    chroma_major = chroma[0].mean() + chroma[4].mean() + chroma[7].mean()
    valence = normalize_feature((chroma_major + (spectral_centroid / 5000.0)) / 2.0)
    energy = normalize_feature(rms * 8.0)
    acousticness = normalize_feature(1.0 - min(1.0, spectral_centroid / 5000.0))
    onset = librosa.onset.onset_strength(y=audio, sr=sample_rate)
    danceability = normalize_feature(float(np.std(onset) / (np.mean(onset) + 1e-6)))

    raw_vector = np.concatenate(
        (
            mfcc,
            spectral_contrast,
            np.array(
                [
                    normalize_feature(bpm / 220.0),
                    energy,
                    valence,
                    acousticness,
                    danceability,
                ]
            ),
        )
    ).astype(np.float32)
    norm = float(np.linalg.norm(raw_vector))
    dna_vector = raw_vector / norm if norm > 0 else raw_vector

    return {
        "bpm": round(bpm, 2),
        "energy": energy,
        "valence": valence,
        "acousticness": acousticness,
        "danceability": danceability,
        "dna_vector": dna_vector.tolist(),
    }


def read_metadata(audio_path: str) -> dict[str, Any]:
    metadata = MutagenFile(audio_path, easy=True)
    if metadata is None:
        return {}
    tags = metadata.tags or {}

    def first(key: str) -> str | None:
        values = tags.get(key)
        if isinstance(values, list) and values:
            return str(values[0])
        return str(values) if values else None

    return {
        "title": first("title"),
        "artist": first("artist"),
        "album": first("album"),
        "duration_sec": int(metadata.info.length) if hasattr(metadata, "info") else None,
        "isrc": first("isrc"),
    }


def normalize_title_artist(title: str, artist: str) -> tuple[str, str]:
    import re

    def clean(value: str) -> str:
        return re.sub(r"\s+", " ", value).strip().lower()

    return clean(title), clean(artist)


async def find_cached_track(
    db: AsyncSession,
    isrc: str | None,
    title: str,
    artist: str,
    owner_id: int | None,
) -> Track | None:
    if owner_id is None:
        return None

    owned_tracks = select(Track).join(TrackOwner).where(TrackOwner.user_id == owner_id)
    if isrc:
        result = await db.execute(owned_tracks.where(Track.isrc == isrc).limit(1))
        track = result.scalars().first()
        if track:
            return track

    if title and artist:
        normalized_title, normalized_artist = normalize_title_artist(title, artist)
        result = await db.execute(
            owned_tracks.where(
                Track.title.ilike(f"%{normalized_title}%"),
                Track.artist.ilike(f"%{normalized_artist}%"),
            )
        )
        return result.scalars().first()
    return None


async def download_audio(url: str, output_path: str) -> None:
    def run() -> None:
        import yt_dlp

        options = {
            "format": "bestaudio/best",
            "outtmpl": output_path,
            "noplaylist": True,
            "quiet": True,
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ],
        }
        with yt_dlp.YoutubeDL(options) as downloader:
            downloader.download([url])

    await asyncio.to_thread(run)


async def upload_to_telegram(bot: Bot, track: Track, audio_path: str) -> str:
    if not settings.storage_channel_id:
        raise RuntimeError("STORAGE_CHANNEL_ID is not configured")
    sent = await bot.send_audio(
        chat_id=settings.storage_channel_id,
        audio=audio_path,
        title=track.title,
        performer=track.artist,
        duration=track.duration_sec,
    )
    if not sent.audio or not sent.audio.file_id:
        raise RuntimeError("Telegram did not return an audio file_id")
    return sent.audio.file_id


async def ingest_track(ctx: dict[str, Any], track_id: str | None = None, url: str | None = None,
                       metadata: dict[str, Any] | None = None,
                       audio_path: str | None = None,
                       telegram_file_id: str | None = None,
                       owner_id: int | None = None,
                       owner_username: str | None = None,
                       owner_first_name: str | None = None) -> dict[str, str]:
    bot: Bot | None = ctx.get("bot")
    sessions: async_sessionmaker[AsyncSession] = ctx["sessions"]
    async with sessions() as db:
        if owner_id is not None and await db.get(User, owner_id) is None:
            db.add(
                User(
                    id=owner_id,
                    username=owner_username,
                    first_name=owner_first_name or "",
                )
            )
            await db.flush()

        track: Track | None = None
        if track_id:
            track = await db.get(Track, uuid.UUID(track_id))
            if track is None:
                raise ValueError(f"Track {track_id} was not found")

        title = (metadata or {}).get("title") or (track.title if track else "")
        artist = (metadata or {}).get("artist") or (track.artist if track else "")
        isrc = (metadata or {}).get("isrc") or (track.isrc if track else None)

        if track is None:
            cached = await find_cached_track(
                db,
                str(isrc) if isrc else None,
                str(title),
                str(artist),
                owner_id,
            )
            if cached and cached.telegram_file_id:
                return {"track_id": str(cached.id), "status": "ready"}
            if cached and cached.status == "processing":
                return {"track_id": str(cached.id), "status": "processing"}

            track = Track(
                isrc=str(isrc) if isrc else None,
                title=str(title or "Unknown Track"),
                artist=str(artist or "Unknown Artist"),
                status="processing",
            )
            db.add(track)
            await db.flush()

        if owner_id is not None:
            owner_link = await db.get(TrackOwner, (track.id, owner_id))
            if owner_link is None:
                db.add(TrackOwner(track_id=track.id, user_id=owner_id))
                await db.flush()

        title = str(title or track.title)
        artist = str(artist or track.artist)

        temp_dir = tempfile.TemporaryDirectory()
        source_path = audio_path
        try:
            if url:
                source_path = os.path.join(temp_dir.name, "source")
                await download_audio(url, source_path)
                matches = list(Path(temp_dir.name).glob("source.*"))
                if not matches:
                    raise RuntimeError("yt-dlp did not produce an audio file")
                source_path = str(matches[0])
            elif telegram_file_id and bot:
                source_path = os.path.join(temp_dir.name, "telegram-source")
                telegram_file = await bot.get_file(telegram_file_id)
                await bot.download(telegram_file, destination=source_path)

            if not source_path or not os.path.exists(source_path):
                raise RuntimeError("No local audio source was available")

            extracted_metadata = read_metadata(source_path)
            track.title = extracted_metadata.get("title") or title
            track.artist = extracted_metadata.get("artist") or artist
            track.album = extracted_metadata.get("album")
            track.duration_sec = extracted_metadata.get("duration_sec")
            track.isrc = extracted_metadata.get("isrc")

            dna = await asyncio.to_thread(extract_dna, source_path)
            track.bpm = dna["bpm"]
            track.energy = dna["energy"]
            track.valence = dna["valence"]
            track.acousticness = dna["acousticness"]
            track.danceability = dna["danceability"]
            track.dna_vector = dna["dna_vector"]

            if bot:
                track.telegram_file_id = await upload_to_telegram(bot, track, source_path)
            track.status = "ready"
            await db.commit()
            await db.refresh(track)
            return {"track_id": str(track.id), "status": "ready"}
        except Exception as exc:
            track.status = "failed"
            await db.commit()
            raise RuntimeError(str(exc)) from exc
        finally:
            temp_dir.cleanup()


async def recognize_audio(ctx: dict[str, Any], audio_bytes: bytes | None = None,
                          telegram_file_id: str | None = None) -> dict[str, Any]:
    bot: Bot | None = ctx.get("bot")

    if telegram_file_id and bot:
        file = await bot.get_file(telegram_file_id)
        stream = io.BytesIO()
        await bot.download(file, destination=stream)
        audio_bytes = stream.getvalue()
    if not audio_bytes:
        raise ValueError("No audio data was provided")

    if settings.audd_api_key:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                "https://api.audd.io/",
                data={"api_token": settings.audd_api_key, "return": "apple_music,deezer"},
                files={"file": ("snippet.ogg", audio_bytes, "audio/ogg")},
            )
            response.raise_for_status()
            payload = response.json()
        result = payload.get("result")
        if result:
            recognized = {
                "title": result.get("title"),
                "artist": result.get("artist"),
                "album": result.get("album"),
                "cover_url": (result.get("spotify") or {}).get("album", {}).get("cover"),
                "isrc": result.get("isrc"),
                "preview_url": result.get("deezer", {}).get("preview")
                or result.get("itunes", {}).get("previewUrl"),
            }
            if recognized["preview_url"]:
                await ingest_track(
                    ctx,
                    metadata=recognized,
                    url=recognized["preview_url"],
                )
            return recognized
    raise ValueError("The uploaded audio could not be recognized")


async def startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    ctx["sessions"] = async_sessionmaker(engine, expire_on_commit=False)
    ctx["bot"] = Bot(token=settings.bot_token) if settings.bot_token else None


async def shutdown(ctx: dict[str, Any]) -> None:
    bot: Bot | None = ctx.get("bot")
    await engine.dispose()
    if bot:
        await bot.session.close()


def redis_settings() -> RedisSettings:
    url = settings.redis_url
    return RedisSettings.from_dsn(url)


class WorkerSettings:
    functions = [ingest_track, recognize_audio]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = redis_settings()
