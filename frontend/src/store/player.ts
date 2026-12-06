import { create } from "zustand";

export type Track = {
  id: string;
  title: string;
  artist: string;
  cover_url?: string | null;
  duration_sec?: number | null;
};

type PlayerState = {
  queue: Track[];
  currentIndex: number;
  isPlaying: boolean;
  setQueue: (queue: Track[], startIndex?: number) => void;
  play: () => void;
  pause: () => void;
  next: () => void;
  previous: () => void;
};

export const usePlayerStore = create<PlayerState>((set, get) => ({
  queue: [],
  currentIndex: 0,
  isPlaying: false,
  setQueue: (queue, startIndex = 0) =>
    set({ queue, currentIndex: Math.max(0, Math.min(startIndex, queue.length - 1)) }),
  play: () => set({ isPlaying: true }),
  pause: () => set({ isPlaying: false }),
  next: () => {
    const { queue, currentIndex } = get();
    if (queue.length === 0) return;
    set({ currentIndex: (currentIndex + 1) % queue.length, isPlaying: true });
  },
  previous: () => {
    const { queue, currentIndex } = get();
    if (queue.length === 0) return;
    set({
      currentIndex: currentIndex === 0 ? queue.length - 1 : currentIndex - 1,
      isPlaying: true,
    });
  },
}));
