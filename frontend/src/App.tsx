import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Library,
  LoaderCircle,
  Mic,
  Music2,
  Play,
  Plus,
  RefreshCw,
  Search,
} from "lucide-react";
import PersistentPlayer from "./components/PersistentPlayer";
import { apiUrl } from "./lib/api";
import { usePlayerStore } from "./store/player";

type Playlist = {
  id: string;
  title: string;
  description: string | null;
  cover_url: string | null;
  is_public: boolean;
  share_slug: string | null;
  tracks?: { id: string }[];
};

type TrackResult = {
  id: string | null;
  title: string;
  artist: string;
  cover_url?: string | null;
  duration_sec?: number | null;
  isrc: string | null;
  album: string | null;
  status: "processing" | "ready" | "failed";
};

type Props = {
  initData?: string;
};

type Tab = "discover" | "listen" | "library";

function messageFromError(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}

function formatDuration(seconds?: number | null): string {
  if (!seconds) return "";
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

export default function App({ initData }: Props) {
  const [profileName, setProfileName] = useState("Mattify");
  const [playlists, setPlaylists] = useState<Playlist[]>([]);
  const [activeTab, setActiveTab] = useState<Tab>("discover");
  const [searchText, setSearchText] = useState("");
  const [searchedTerm, setSearchedTerm] = useState("");
  const [searchResults, setSearchResults] = useState<TrackResult[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [libraryError, setLibraryError] = useState("");
  const [playlistError, setPlaylistError] = useState("");
  const [addingTrackId, setAddingTrackId] = useState("");
  const setQueue = usePlayerStore((state) => state.setQueue);
  const play = usePlayerStore((state) => state.play);

  const refreshSearch = useCallback(async (term: string, showLoading = true) => {
    if (!initData) {
      setSearchError("Open Mattify from Telegram to search your library.");
      return;
    }

    if (showLoading) setIsSearching(true);
    setSearchError("");
    try {
      const response = await fetch(
        apiUrl(`/api/tracks/search?q=${encodeURIComponent(term)}`),
        { headers: { Authorization: `tma ${initData}` } },
      );
      if (!response.ok) {
        const body = await response.json().catch(() => null) as { detail?: string } | null;
        throw new Error(body?.detail ?? `Search failed (${response.status})`);
      }
      const tracks = await response.json() as TrackResult[];
      setSearchResults(tracks);
    } catch (error) {
      setSearchError(messageFromError(error));
    } finally {
      if (showLoading) setIsSearching(false);
    }
  }, [initData]);

  useEffect(() => {
    if (!initData) return;
    let active = true;
    fetch(apiUrl("/api/me"), {
      headers: { Authorization: `tma ${initData}` },
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Could not load your Telegram profile.");
        return response.json() as Promise<{ first_name: string }>;
      })
      .then((profile) => {
        if (active) setProfileName(profile.first_name);
      })
      .catch(() => {
        if (active) setProfileName("Mattify");
      });
    return () => {
      active = false;
    };
  }, [initData]);

  const loadPlaylists = useCallback(async () => {
    if (!initData) return;
    setLibraryError("");
    try {
      const response = await fetch(apiUrl("/api/playlists"), {
        headers: { Authorization: `tma ${initData}` },
      });
      if (!response.ok) throw new Error(`Could not load playlists (${response.status}).`);
      setPlaylists(await response.json() as Playlist[]);
    } catch (error) {
      setLibraryError(messageFromError(error));
    }
  }, [initData]);

  useEffect(() => {
    void loadPlaylists();
  }, [loadPlaylists]);

  const hasProcessingTracks = searchResults.some(
    (track) => track.id && track.status === "processing",
  );
  useEffect(() => {
    if (!searchedTerm || !hasProcessingTracks) return;
    const timer = window.setInterval(() => {
      void refreshSearch(searchedTerm, false);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [hasProcessingTracks, refreshSearch, searchedTerm]);

  async function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const term = searchText.trim();
    if (!term) {
      setSearchError("Enter a song title or artist to search.");
      return;
    }
    setSearchedTerm(term);
    await refreshSearch(term);
  }

  async function createPlaylist() {
    if (!initData) {
      setPlaylistError("Open Mattify from Telegram to create a playlist.");
      return;
    }
    const title = window.prompt("Playlist name");
    if (!title?.trim()) return;

    setPlaylistError("");
    try {
      const response = await fetch(apiUrl("/api/playlists"), {
        method: "POST",
        headers: {
          Authorization: `tma ${initData}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ title: title.trim() }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => null) as { detail?: string } | null;
        throw new Error(body?.detail ?? `Could not create playlist (${response.status}).`);
      }
      const playlist = await response.json() as Playlist;
      setPlaylists((current) => [playlist, ...current]);
    } catch (error) {
      setPlaylistError(messageFromError(error));
    }
  }

  async function addTrackToPlaylist(trackId: string, playlistId: string) {
    if (!initData) return;
    setAddingTrackId(trackId);
    setPlaylistError("");
    try {
      const response = await fetch(apiUrl(`/api/playlists/${playlistId}/tracks`), {
        method: "POST",
        headers: {
          Authorization: `tma ${initData}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ track_id: trackId }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => null) as { detail?: string } | null;
        throw new Error(body?.detail ?? `Could not add track (${response.status}).`);
      }
      const updatedPlaylist = await response.json() as Playlist;
      setPlaylists((current) =>
        current.map((playlist) =>
          playlist.id === updatedPlaylist.id ? updatedPlaylist : playlist,
        ),
      );
    } catch (error) {
      setPlaylistError(messageFromError(error));
    } finally {
      setAddingTrackId("");
    }
  }

  function playTrack(track: TrackResult) {
    if (!track.id || track.status !== "ready") return;
    setQueue([{
      id: track.id,
      title: track.title,
      artist: track.artist,
      cover_url: track.cover_url,
      duration_sec: track.duration_sec,
    }]);
    play();
  }

  return (
    <main className="app-shell">
      <header>
        <p className="eyebrow">Welcome back</p>
        <h1>{profileName}</h1>
      </header>

      {activeTab === "discover" && (
        <>
          <section className="discovery-card">
            <div>
              <p className="eyebrow">Mattify</p>
              <h2>Find a track</h2>
            </div>
            <button
              className="mic-button"
              onClick={() => setActiveTab("listen")}
              aria-label="Open song identification"
            >
              <Mic size={24} />
            </button>
          </section>

          <section className="search-section">
            <form className="search-form" onSubmit={submitSearch}>
              <Search size={20} aria-hidden="true" />
              <input
                type="search"
                value={searchText}
                onChange={(event) => setSearchText(event.target.value)}
                placeholder="Search songs or artists"
                aria-label="Search songs or artists"
              />
              <button type="submit" disabled={isSearching}>
                {isSearching ? <LoaderCircle className="spin" size={18} /> : "Search"}
              </button>
            </form>

            <p className="helper-text">
              Forward an audio file to the Mattify bot to make it playable in your library.
            </p>

            {searchError && <p className="error-message"><AlertCircle size={16} />{searchError}</p>}

            {searchedTerm && searchResults.length === 0 && !isSearching && !searchError && (
              <p className="empty-state">No matching tracks found.</p>
            )}

            <div className="track-results">
              {searchResults.map((track, index) => {
                const playable = Boolean(track.id && track.status === "ready");
                return (
                  <article
                    className="track-result"
                    key={track.id ?? `${track.title}-${track.artist}-${index}`}
                  >
                    {track.cover_url ? (
                      <img src={track.cover_url} alt="" className="track-cover" />
                    ) : (
                      <div className="track-cover track-cover-placeholder">
                        <Music2 size={20} />
                      </div>
                    )}
                    <div className="track-details">
                      <strong>{track.title}</strong>
                      <span>{track.artist}{track.duration_sec ? ` · ${formatDuration(track.duration_sec)}` : ""}</span>
                      <small>
                        {!track.id
                          ? "Catalog info only · send an audio file to the bot to play"
                          : track.status === "processing"
                            ? "Processing audio…"
                            : track.status === "failed"
                              ? "Processing failed · send the audio again"
                              : "In your library"}
                      </small>
                    </div>
                    {playable && track.id && (
                      <div className="track-actions">
                        <button
                          className="play-track-button"
                          onClick={() => playTrack(track)}
                          aria-label={`Play ${track.title}`}
                        >
                          <Play size={17} fill="currentColor" />
                        </button>
                        {playlists.length > 0 && (
                          <select
                            aria-label={`Add ${track.title} to playlist`}
                            defaultValue=""
                            disabled={addingTrackId === track.id}
                            onChange={(event) => {
                              if (event.target.value && track.id) {
                                void addTrackToPlaylist(track.id, event.target.value);
                                event.target.value = "";
                              }
                            }}
                          >
                            <option value="">+ Playlist</option>
                            {playlists.map((playlist) => (
                              <option key={playlist.id} value={playlist.id}>{playlist.title}</option>
                            ))}
                          </select>
                        )}
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
            {hasProcessingTracks && (
              <button
                className="refresh-button"
                onClick={() => void refreshSearch(searchedTerm)}
                disabled={isSearching}
              >
                <RefreshCw size={16} /> Refresh status
              </button>
            )}
          </section>
        </>
      )}

      {activeTab === "listen" && (
        <section className="feature-panel">
          <div className="feature-icon"><Mic size={24} /></div>
          <h2>Identify a song</h2>
          <p>In-app microphone recognition is coming next. For now, send audio to the bot or search for a track already in your library.</p>
          <button className="secondary-button" onClick={() => setActiveTab("discover")}>
            <Search size={17} /> Search tracks
          </button>
        </section>
      )}

      {activeTab === "library" && (
        <section className="library-section">
          <div className="section-heading">
            <h2>Your library</h2>
            <button onClick={createPlaylist} aria-label="Create playlist"><Plus size={18} /></button>
          </div>
          {playlistError && <p className="error-message"><AlertCircle size={16} />{playlistError}</p>}
          {libraryError && <p className="error-message"><AlertCircle size={16} />{libraryError}</p>}
          {playlists.length === 0 ? (
            <p className="empty-state">Create a playlist, then add ready tracks from Search.</p>
          ) : (
            <div className="playlist-grid">
              {playlists.map((playlist) => (
                <article key={playlist.id} className="playlist-card">
                  {playlist.cover_url ? (
                    <img src={playlist.cover_url} alt="" />
                  ) : (
                    <div className="playlist-placeholder"><Library size={28} /></div>
                  )}
                  <strong>{playlist.title}</strong>
                  <span>{playlist.tracks?.length ?? 0} tracks</span>
                </article>
              ))}
            </div>
          )}
        </section>
      )}

      <nav className="bottom-tabs" aria-label="Primary navigation">
        <button
          className={activeTab === "discover" ? "active" : ""}
          onClick={() => setActiveTab("discover")}
        >
          <Search size={20} />Discover
        </button>
        <button
          className={activeTab === "listen" ? "active" : ""}
          onClick={() => setActiveTab("listen")}
        >
          <Mic size={20} />Listen
        </button>
        <button
          className={activeTab === "library" ? "active" : ""}
          onClick={() => setActiveTab("library")}
        >
          <Library size={20} />Library
        </button>
      </nav>
      <PersistentPlayer initData={initData} />
    </main>
  );
}
