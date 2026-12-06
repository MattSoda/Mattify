from datetime import datetime

from pydantic import BaseModel, ConfigDict


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str | None
    first_name: str
    created_at: datetime


class TrackStatusResponse(BaseModel):
    track_id: str
    status: str


class SearchTrackResponse(BaseModel):
    id: str | None = None
    isrc: str | None = None
    title: str
    artist: str
    album: str | None = None
    cover_url: str | None = None
    duration_sec: int | None = None
    status: str = "ready"


class PlaylistCreate(BaseModel):
    title: str
    description: str | None = None
    cover_url: str | None = None
    is_public: bool = False


class PlaylistUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    cover_url: str | None = None
    is_public: bool | None = None


class PlaylistTrackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    artist: str
    cover_url: str | None
    position: int


class PlaylistResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    description: str | None
    cover_url: str | None
    is_public: bool
    share_slug: str | None
    tracks: list[PlaylistTrackResponse] = []


class AddPlaylistTrack(BaseModel):
    track_id: str


class ReorderPlaylistTracks(BaseModel):
    positions: list[str]
