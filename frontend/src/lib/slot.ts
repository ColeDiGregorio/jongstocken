// The slot machine's reels (components/SlotMachine.tsx). Decoration only: which stock lands
// is decided by the API, never here.

const FILL = 16; // tickers before the target on the first reel
const MORE_PER_REEL = 6; // later reels travel further, so they stop later

/** A small deterministic shuffle (so a re-render doesn't reshuffle mid-spin). */
function shuffled<T>(items: T[], seed: number): T[] {
  const out = [...items];
  let s = (seed * 2654435761) >>> 0 || 1;
  for (let i = out.length - 1; i > 0; i--) {
    s = (Math.imul(s, 1103515245) + 12345) >>> 0;
    const j = s % (i + 1);
    [out[i], out[j]] = [out[j]!, out[i]!];
  }
  return out;
}

/**
 * One reel's strip, top to bottom: filler tickers, then `target`, then one more filler (shown
 * below the payline). The reel scrolls up until `target` sits in the middle row, so the
 * target is always the second-to-last cell.
 */
export function reelStrip(filler: string[], target: string, spin: number, reel: number): string[] {
  const pool = filler.filter((t) => t !== target);
  const source = pool.length > 0 ? pool : ["?"];
  const n = FILL + reel * MORE_PER_REEL;
  const order = shuffled(source, spin * 7 + reel + 1);
  const fill = Array.from({ length: n + 1 }, (_, i) => order[i % order.length]!);
  return [...fill.slice(0, n), target, fill[n]!];
}
