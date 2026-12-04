// Player colors, keyed by participant id (a renamed player keeps their color).
const COLORS: Record<number, string> = {
  1: "var(--player-cole)",
  2: "var(--player-jon)",
  3: "var(--player-aditya)",
};

export const playerColor = (id: number): string => COLORS[id] ?? "var(--text-muted)";
