import io
import logging
import uuid
from typing import Any

import httpx
from aiogram import Bot
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_telegram_user, validate_telegram_init_data
from app.config import get_settings
from app.database import get_db
from app.models import Track, TrackOwner, User
from app.schemas import SearchTrackResponse, TrackStatusResponse
from app.workers.queue import get_queue

router = APIRouter(prefix="/api/tracks", tags=["tracks"])
logger = logging.getLogger(__name__)


async def user_owns_track(db: AsyncSession, track_id: uuid.UUID, user_id: int) -> bool:
    owner_id = await db.scalar(
        select(TrackOwner.user_id).where(
            TrackOwner.track_id == track_id,
            TrackOwner.user_id == user_id,
        )
    )
    return owner_id is not None


@router.get("/search", response_model=list[SearchTrackResponse])
async def search_tracks(
    q: str,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    user: User = Depends(get_telegram_user),  # noqa: B008
) -> list[SearchTrackResponse]:
    term = q.strip()
    if not term:
        raise HTTPException(status_code=400, detail="Search query is required")

    local_result = await db.execute(
        select(Track)
        .join(TrackOwner, TrackOwner.track_id == Track.id)
        .where(
            TrackOwner.user_id == user.id,
            Track.title.ilike(f"%{term}%") | Track.artist.ilike(f"%{term}%"),
        )
        .limit(20)
    )
    local_tracks = [
        SearchTrackResponse(
            id=str(track.id),
            isrc=track.isrc,
            title=track.title,
            artist=track.artist,
            album=track.album,
            cover_url=track.cover_url,
            duration_sec=track.duration_sec,
            status=track.status,
        )
        for track in local_result.scalars()
    ]

    external_tracks: list[SearchTrackResponse] = []
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                "https://api.deezer.com/search",
                params={"q": term, "limit": 20},
            )
            response.raise_for_status()
            for item in response.json().get("data", []):
                album = item.get("album") or {}
                artist = item.get("artist") or {}
                external_tracks.append(
                    SearchTrackResponse(
                        isrc=item.get("isrc"),
                        title=item.get("title") or "Unknown Track",
                        artist=artist.get("name") or "Unknown Artist",
                        album=album.get("title"),
                        cover_url=album.get("cover_big"),
                        duration_sec=item.get("duration"),
                    )
                )
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Deezer metadata search failed", exc_info=exc)
        if not local_tracks:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="External music search is temporarily unavailable",
            ) from exc

    deduplicated: dict[tuple[str, str], SearchTrackResponse] = {}
    for track in [*local_tracks, *external_tracks]:
        key = (track.title.lower().strip(), track.artist.lower().strip())
        deduplicated.setdefault(key, track)
    return list(deduplicated.values())[:20]


@router.post("/ingest", response_model=TrackStatusResponse, status_code=status.HTTP_202_ACCEPTED)
async def ingest_track(
    payload: dict[str, Any],
    db: AsyncSession = Depends(get_db),  # noqa: B008
    user: User = Depends(get_telegram_user),  # noqa: B008
) -> TrackStatusResponse:
    url = payload.get("url")
    metadata = payload.get("metadata")
    if not isinstance(url, str) and not isinstance(metadata, dict):
        raise HTTPException(status_code=400, detail="Provide a URL or metadata")

    metadata_dict = metadata if isinstance(metadata, dict) else {}
    title = str(metadata_dict.get("title") or "Unknown Track")
    artist = str(metadata_dict.get("artist") or "Unknown Artist")
    isrc = metadata_dict.get("isrc")

    cached = None
    if isrc:
        result = await db.execute(
            select(Track)
            .join(TrackOwner, TrackOwner.track_id == Track.id)
            .where(TrackOwner.user_id == user.id, Track.isrc == str(isrc))
            .limit(1)
        )
        cached = result.scalars().first()

    if cached is None and title != "Unknown Track" and artist != "Unknown Artist":
        result = await db.execute(
            select(Track)
            .join(TrackOwner, TrackOwner.track_id == Track.id)
            .where(
                TrackOwner.user_id == user.id,
                Track.title.ilike(f"%{title}%"),
                Track.artist.ilike(f"%{artist}%"),
            )
            .limit(1)
        )
        cached = result.scalars().first()

    if cached and cached.telegram_file_id:
        return TrackStatusResponse(track_id=str(cached.id), status="ready")
    if cached and cached.status == "processing":
        return TrackStatusResponse(track_id=str(cached.id), status="processing")
    if not isinstance(url, str):
        raise HTTPException(
            status_code=400,
            detail="No playable audio source was provided. Forward an audio file to the bot.",
        )

    track = Track(
        isrc=str(isrc) if isrc else None,
        title=title,
        artist=artist,
        album=str(metadata_dict.get("album")) if metadata_dict.get("album") else None,
        cover_url=str(metadata_dict.get("cover_url")) if metadata_dict.get("cover_url") else None,
        status="processing",
    )
    db.add(track)
    await db.flush()
    db.add(TrackOwner(track_id=track.id, user_id=user.id))
    await db.commit()
    await db.refresh(track)

    queue = await get_queue()
    await queue.enqueue_job(
        "ingest_track",
        track_id=str(track.id),
        url=url if isinstance(url, str) else None,
        metadata=metadata_dict,
        owner_id=user.id,
    )
    await queue.close()
    return TrackStatusResponse(track_id=str(track.id), status="processing")


@router.post("/identify", response_model=TrackStatusResponse, status_code=status.HTTP_202_ACCEPTED)
async def identify_track(
    audio: UploadFile = File(...),  # noqa: B008
    _: User = Depends(get_telegram_user),  # noqa: B008
) -> TrackStatusResponse:
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio file")

    queue = await get_queue()
    job = await queue.enqueue_job("recognize_audio", audio_bytes=audio_bytes)
    await queue.close()
    if job is None:
        raise HTTPException(status_code=503, detail="Recognition queue unavailable")
    return TrackStatusResponse(track_id=str(job.job_id), status="processing")


@router.get("/{track_id}/status", response_model=SearchTrackResponse)
async def get_track_status(
    track_id: str,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    user: User = Depends(get_telegram_user),  # noqa: B008
) -> SearchTrackResponse:
    try:
        track_uuid = uuid.UUID(track_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid track id") from exc

    track = await db.get(Track, track_uuid)
    if track is None or not await user_owns_track(db, track_uuid, user.id):
        raise HTTPException(status_code=404, detail="Track not found")
    return SearchTrackResponse(
        id=str(track.id),
        isrc=track.isrc,
        title=track.title,
        artist=track.artist,
        album=track.album,
        cover_url=track.cover_url,
        duration_sec=track.duration_sec,
        status=track.status,
    )


@router.get("/{track_id}/stream")
async def stream_track(
    track_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> Response:
    init_data = request.query_params.get("init_data")
    if not init_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Telegram initData is required",
        )
    telegram_user = validate_telegram_init_data(init_data, get_settings().bot_token)
    try:
        track_uuid = uuid.UUID(track_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid track id") from exc

    track = await db.get(Track, track_uuid)
    if track is None or not await user_owns_track(db, track_uuid, telegram_user["id"]):
        raise HTTPException(status_code=404, detail="Track not found")
    if track.status != "ready" or not track.telegram_file_id:
        raise HTTPException(status_code=409, detail=f"Track is {track.status}")
    settings = get_settings()
    if not settings.bot_token:
        raise HTTPException(status_code=503, detail="Telegram bot unavailable")
    stream_bot = Bot(token=settings.bot_token)

    try:
        telegram_file = await stream_bot.get_file(track.telegram_file_id)
        buffer = io.BytesIO()
        await stream_bot.download(telegram_file, destination=buffer)
        data = buffer.getvalue()
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Could not resolve Telegram audio") from exc
    finally:
        await stream_bot.session.close()

    size = len(data)
    range_header = request.headers.get("range")
    status_code = status.HTTP_200_OK
    start = 0
    end = size - 1
    if range_header:
        try:
            unit, requested = range_header.replace(" ", "").split("=", 1)
            if unit != "bytes":
                raise ValueError
            start_text, end_text = requested.split("-", 1)
            start = int(start_text) if start_text else max(0, size - int(end_text))
            end = int(end_text) if end_text else size - 1
            end = min(end, size - 1)
            if start >= size or start > end:
                raise ValueError
            status_code = status.HTTP_206_PARTIAL_CONTENT
        except (ValueError, OverflowError) as exc:
            raise HTTPException(
                status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
                headers={"Content-Range": f"bytes */{size}"},
            ) from exc

    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(end - start + 1),
        "Content-Type": "audio/mpeg",
        "Cache-Control": "private, max-age=3600",
    }
    if status_code == status.HTTP_206_PARTIAL_CONTENT:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    return Response(content=data[start:end + 1], status_code=status_code, headers=headers)
