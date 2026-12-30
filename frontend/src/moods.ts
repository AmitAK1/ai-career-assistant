import type { Mood } from "./api";

/** One order, name and color for moods everywhere, so charts can be compared. */
export const MOODS: { mood: Mood; name: string; emoji: string; color: string; ink: string }[] = [
  { mood: "happy", name: "Happy", emoji: "🙂", color: "#0aac23", ink: "#0b0b0b" },
  { mood: "neutral", name: "Neutral", emoji: "😐", color: "#c2c2c2", ink: "#0b0b0b" },
  { mood: "not_happy", name: "Not happy", emoji: "🙁", color: "#dc3c3d", ink: "#ffffff" },
];
