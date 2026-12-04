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

// ---- the roulette wheel (components/RouletteWheel.tsx) ----

export const POCKETS = 37;
const STEP = 360 / POCKETS;

/** Which pocket the ball stops in: decoration, fixed by the stock and the spin. */
export function landingPocket(target: string, spin: number): number {
  let h = spin * 31 + 7;
  for (const ch of target) h = (Math.imul(h, 33) + ch.charCodeAt(0)) >>> 0;
  return h % POCKETS;
}

/**
 * Where the wheel and the ball end up, in degrees clockwise from the top, from where they rest
 * now: the wheel turns forward 3 turns and a bit; the ball runs the other way 4 to 5 turns and
 * stops over `pocket` (so its angle is the wheel's plus the pocket's).
 */
export function rouletteTurn(from: { wheel: number; ball: number }, pocket: number, spin: number) {
  const wheel = from.wheel + 3 * 360 + ((spin * 97) % 360);
  const over = wheel + pocket * STEP;
  const gap = (((from.ball - over) % 360) + 360) % 360;
  return { wheel, ball: from.ball - gap - 4 * 360 };
}
