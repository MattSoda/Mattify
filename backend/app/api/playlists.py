import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_telegram_user
from app.database import get_db
from app.models import Playlist, PlaylistTrack, Track, TrackOwner, User
from app.schemas import (
    AddPlaylistTrack,
    PlaylistCreate,
    PlaylistResponse,
    PlaylistTrackResponse,
    PlaylistUpdate,
    ReorderPlaylistTracks,
)

router = APIRouter(prefix="/api/playlists", tags=["playlists"])


def playlist_share_slug() -> str:
    return secrets.token_urlsafe(10)


async def owned_playlist(
    playlist_id: str,
    db: AsyncSession,
    user: User,
) -> Playlist:
    try:
        playlist_uuid = uuid.UUID(playlist_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid playlist id") from exc

    playlist = await db.get(Playlist, playlist_uuid)
    if playlist is None:
        raise HTTPException(status_code=404, detail="Playlist not found")
    if playlist.owner_id != user.id:
        raise HTTPException(status_code=403, detail="Not the playlist owner")
    return playlist


async def playlist_response(db: AsyncSession, playlist: Playlist) -> PlaylistResponse:
    result = await db.execute(
        select(Track, PlaylistTrack.position)
        .join(PlaylistTrack, PlaylistTrack.track_id == Track.id)
        .where(PlaylistTrack.playlist_id == playlist.id)
        .order_by(PlaylistTrack.position)
    )
    tracks = [
        PlaylistTrackResponse(
            id=str(track.id),
            title=track.title,
            artist=track.artist,
            cover_url=track.cover_url,
            position=position,
        )
        for track, position in result.all()
    ]
    return PlaylistResponse(
        id=str(playlist.id),
        title=playlist.title,
        description=playlist.description,
        cover_url=playlist.cover_url,
        is_public=playlist.is_public,
        share_slug=playlist.share_slug,
        tracks=tracks,
    )


@router.get("", response_model=list[PlaylistResponse])
async def list_playlists(
    db: AsyncSession = Depends(get_db),  # noqa: B008
    user: User = Depends(get_telegram_user),  # noqa: B008
) -> list[PlaylistResponse]:
    result = await db.execute(
        select(Playlist)
        .where(Playlist.owner_id == user.id)
        .order_by(Playlist.created_at.desc())
    )
    playlists = result.scalars().all()
    return [await playlist_response(db, playlist) for playlist in playlists]


@router.post("", response_model=PlaylistResponse, status_code=status.HTTP_201_CREATED)
async def create_playlist(
    payload: PlaylistCreate,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    user: User = Depends(get_telegram_user),  # noqa: B008
) -> PlaylistResponse:
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Playlist title is required")

    playlist = Playlist(
        owner_id=user.id,
        title=title,
        description=payload.description,
        cover_url=payload.cover_url,
        is_public=payload.is_public,
        share_slug=playlist_share_slug(),
    )
    db.add(playlist)
    await db.commit()
    await db.refresh(playlist)
    return await playlist_response(db, playlist)


@router.patch("/{playlist_id}", response_model=PlaylistResponse)
async def update_playlist(
    playlist_id: str,
    payload: PlaylistUpdate,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    user: User = Depends(get_telegram_user),  # noqa: B008
) -> PlaylistResponse:
    playlist = await owned_playlist(playlist_id, db, user)
    updates = payload.model_dump(exclude_unset=True)
    if "title" in updates:
        title = updates["title"].strip() if updates["title"] else ""
        if not title:
            raise HTTPException(status_code=400, detail="Playlist title is required")
        updates["title"] = title
    for field, value in updates.items():
        setattr(playlist, field, value)
    await db.commit()
    await db.refresh(playlist)
    return await playlist_response(db, playlist)


@router.delete("/{playlist_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_playlist(
    playlist_id: str,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    user: User = Depends(get_telegram_user),  # noqa: B008
) -> None:
    playlist = await owned_playlist(playlist_id, db, user)
    await db.delete(playlist)
    await db.commit()


@router.post("/{playlist_id}/tracks", response_model=PlaylistResponse)
async def add_playlist_track(
    playlist_id: str,
    payload: AddPlaylistTrack,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    user: User = Depends(get_telegram_user),  # noqa: B008
) -> PlaylistResponse:
    playlist = await owned_playlist(playlist_id, db, user)
    try:
        track_uuid = uuid.UUID(payload.track_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid track id") from exc

    track = await db.get(Track, track_uuid)
    if track is None:
        raise HTTPException(status_code=404, detail="Track not found")
    if await db.scalar(
        select(TrackOwner.track_id).where(
            TrackOwner.track_id == track.id,
            TrackOwner.user_id == user.id,
        )
    ) is None:
        raise HTTPException(status_code=404, detail="Track not found")
    existing = await db.execute(
        select(PlaylistTrack).where(
            PlaylistTrack.playlist_id == playlist.id,
            PlaylistTrack.track_id == track.id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Track already in playlist")

    position_result = await db.execute(
        select(PlaylistTrack.position)
        .where(PlaylistTrack.playlist_id == playlist.id)
        .order_by(PlaylistTrack.position.desc())
        .limit(1)
    )
    last_position = position_result.scalar_one_or_none()
    db.add(
        PlaylistTrack(
            playlist_id=playlist.id,
            track_id=track.id,
            position=(last_position or 0) + 1,
        )
    )
    await db.commit()
    return await playlist_response(db, playlist)


@router.delete("/{playlist_id}/tracks/{track_id}", response_model=PlaylistResponse)
async def remove_playlist_track(
    playlist_id: str,
    track_id: str,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    user: User = Depends(get_telegram_user),  # noqa: B008
) -> PlaylistResponse:
    playlist = await owned_playlist(playlist_id, db, user)
    try:
        track_uuid = uuid.UUID(track_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid track id") from exc

    await db.execute(
        delete(PlaylistTrack).where(
            PlaylistTrack.playlist_id == playlist.id,
            PlaylistTrack.track_id == track_uuid,
        )
    )
    await db.commit()
    return await playlist_response(db, playlist)


@router.put("/{playlist_id}/tracks", response_model=PlaylistResponse)
async def reorder_playlist_tracks(
    playlist_id: str,
    payload: ReorderPlaylistTracks,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    user: User = Depends(get_telegram_user),  # noqa: B008
) -> PlaylistResponse:
    playlist = await owned_playlist(playlist_id, db, user)
    track_uuids: list[uuid.UUID] = []
    try:
        track_uuids = [uuid.UUID(track_id) for track_id in payload.positions]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid track id in positions") from exc

    for position, track_uuid in enumerate(track_uuids, start=1):
        result = await db.execute(
            select(PlaylistTrack).where(
                PlaylistTrack.playlist_id == playlist.id,
                PlaylistTrack.track_id == track_uuid,
            )
        )
        link = result.scalar_one_or_none()
        if link is None:
            raise HTTPException(status_code=404, detail="Track is not in playlist")
        link.position = position
    await db.commit()
    return await playlist_response(db, playlist)
