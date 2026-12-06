import { useEffect, useState } from "react";
import { Library, Mic, Plus, Search } from "lucide-react";
import PersistentPlayer from "./components/PersistentPlayer";
import { apiUrl } from "./lib/api";

type Playlist = {
  id: string;
  title: string;
  description: string | null;
  cover_url: string | null;
  is_public: boolean;
  share_slug: string | null;
};

type Props = {
  initData?: string;
};

export default function App({ initData }: Props) {
  const [profileName, setProfileName] = useState("Mattify");
  const [playlists, setPlaylists] = useState<Playlist[]>([]);

  useEffect(() => {
    if (!initData) return;

    fetch(apiUrl("/api/me"), {
      headers: { Authorization: `tma ${initData}` },
    })
      .then((response) => {
        if (!response.ok) throw new Error("Could not authenticate");
        return response.json();
      })
      .then((profile: { first_name: string }) => setProfileName(profile.first_name))
      .catch(() => setProfileName("Mattify"));
  }, [initData]);

  useEffect(() => {
    if (!initData) return;
    fetch(apiUrl("/api/playlists"), {
      headers: { Authorization: `tma ${initData}` },
    })
      .then((response) => response.ok ? response.json() : [])
      .then((data: Playlist[]) => setPlaylists(data))
      .catch(() => setPlaylists([]));
  }, [initData]);

  async function createPlaylist() {
    if (!initData) return;
    const title = window.prompt("Playlist name");
    if (!title?.trim()) return;
    const response = await fetch(apiUrl("/api/playlists"), {
      method: "POST",
      headers: {
        Authorization: `tma ${initData}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ title: title.trim() }),
    });
    if (!response.ok) return;
    const playlist = await response.json() as Playlist;
    setPlaylists((current) => [playlist, ...current]);
  }

  return (
    <main className="app-shell">
      <header>
        <p className="eyebrow">Welcome back</p>
        <h1>{profileName}</h1>
      </header>

      <section className="discovery-card">
        <div>
          <p className="eyebrow">Mattify Foundation</p>
          <h2>Music starts here</h2>
        </div>
        <button className="mic-button" aria-label="Identify a song">
          <Mic size={24} />
        </button>
      </section>

      <section className="library-section">
        <div className="section-heading">
          <h2>Your library</h2>
          <button onClick={createPlaylist} aria-label="Create playlist"><Plus size={18} /></button>
        </div>
        {playlists.length === 0 ? (
          <p className="empty-state">Create your first playlist.</p>
        ) : (
          <div className="playlist-grid">
            {playlists.map((playlist) => (
              <article key={playlist.id} className="playlist-card">
                {playlist.cover_url ? (
                  <img src={playlist.cover_url} alt="" />
                ) : (
                  <div className="playlist-placeholder" />
                )}
                <strong>{playlist.title}</strong>
              </article>
            ))}
          </div>
        )}
      </section>

      <nav className="bottom-tabs" aria-label="Primary navigation">
        <button className="active"><Search size={20} />Discover</button>
        <button><Mic size={20} />Listen</button>
        <button><Library size={20} />Library</button>
      </nav>
      <PersistentPlayer initData={initData} />
    </main>
  );
}
