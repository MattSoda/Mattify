import { useEffect, useRef } from "react";
import { Pause, Play, SkipBack, SkipForward } from "lucide-react";
import { usePlayerStore } from "../store/player";
import { apiUrl } from "../lib/api";

type Props = {
  initData?: string;
};

export default function PersistentPlayer({ initData }: Props) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const { queue, currentIndex, isPlaying, play, pause, next, previous } =
    usePlayerStore();
  const track = queue[currentIndex];

  useEffect(() => {
    if (!track || !initData) return;
    const audio = audioRef.current;
    if (!audio) return;
    audio.src = apiUrl(
      `/api/tracks/${track.id}/stream?init_data=${encodeURIComponent(initData)}`,
    );
    audio.load();
    if (isPlaying) {
      void audio.play().catch(() => pause());
    } else {
      audio.pause();
    }
  }, [track?.id, initData, isPlaying, pause]);

  useEffect(() => {
    if (!("mediaSession" in navigator) || !track) return;
    navigator.mediaSession.metadata = new MediaMetadata({
      title: track.title,
      artist: track.artist,
      artwork: track.cover_url
        ? [{ src: track.cover_url, sizes: "512x512", type: "image/jpeg" }]
        : undefined,
    });
    navigator.mediaSession.setActionHandler("play", play);
    navigator.mediaSession.setActionHandler("pause", pause);
    navigator.mediaSession.setActionHandler("previoustrack", previous);
    navigator.mediaSession.setActionHandler("nexttrack", next);
  }, [track, play, pause, previous, next]);

  if (!track) return null;

  return (
    <aside className="persistent-player" aria-label="Now playing">
      {track.cover_url ? (
        <img src={track.cover_url} alt="" className="player-cover" />
      ) : (
        <div className="player-cover player-cover-placeholder" />
      )}
      <div className="player-meta">
        <strong>{track.title}</strong>
        <span>{track.artist}</span>
      </div>
      <div className="player-controls">
        <button onClick={previous} aria-label="Previous track"><SkipBack size={18} /></button>
        <button
          className="player-primary"
          onClick={isPlaying ? pause : play}
          aria-label={isPlaying ? "Pause" : "Play"}
        >
          {isPlaying ? <Pause size={18} /> : <Play size={18} />}
        </button>
        <button onClick={next} aria-label="Next track"><SkipForward size={18} /></button>
      </div>
      <audio
        ref={audioRef}
        onEnded={next}
        onPlay={play}
        onPause={pause}
      />
    </aside>
  );
}
