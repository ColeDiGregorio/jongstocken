import { describe, expect, it } from "vitest";

import { POCKETS, landingPocket, reelStrip, rouletteTurn } from "../src/lib/slot";

const FILLER = ["AAPL", "KO", "F", "NVDA", "DIS", "PLTR"];

describe("slot machine reels", () => {
  it("lands the target second to last, after filler, with later reels travelling further", () => {
    const strips = [0, 1, 2].map((reel) => reelStrip(FILLER, "XOM", 3, reel));
    for (const s of strips) {
      expect(s.at(-2)).toBe("XOM");
      expect(s.filter((t) => t === "XOM")).toHaveLength(1); // only on the payline
    }
    expect(strips[0]!.length).toBeLessThan(strips[1]!.length);
    expect(strips[1]!.length).toBeLessThan(strips[2]!.length);
  });

  it("never shows the target among the filler, even when the sample has it", () => {
    const s = reelStrip(FILLER, "KO", 1, 0);
    expect(s.indexOf("KO")).toBe(s.length - 2);
  });

  it("is stable for the same spin and differs between reels and spins", () => {
    expect(reelStrip(FILLER, "XOM", 5, 1)).toEqual(reelStrip(FILLER, "XOM", 5, 1));
    expect(reelStrip(FILLER, "XOM", 5, 0).slice(0, 6)).not.toEqual(reelStrip(FILLER, "XOM", 5, 1).slice(0, 6));
    expect(reelStrip(FILLER, "XOM", 5, 0).slice(0, 6)).not.toEqual(reelStrip(FILLER, "XOM", 6, 0).slice(0, 6));
  });

  it("works with no filler at all", () => {
    const s = reelStrip([], "XOM", 1, 0);
    expect(s.at(-2)).toBe("XOM");
    expect(new Set(s.filter((t) => t !== "XOM"))).toEqual(new Set(["?"]));
  });
});

describe("roulette wheel", () => {
  it("the ball stops over the chosen pocket, after the wheel turns forward and the ball back", () => {
    let at = { wheel: 0, ball: 0 };
    for (let spin = 1; spin <= 20; spin++) {
      const pocket = landingPocket("NVDA", spin);
      expect(pocket).toBeGreaterThanOrEqual(0);
      expect(pocket).toBeLessThan(POCKETS);
      const next = rouletteTurn(at, pocket, spin);
      expect(next.wheel - at.wheel).toBeGreaterThanOrEqual(3 * 360);
      expect(at.ball - next.ball).toBeGreaterThanOrEqual(4 * 360);
      expect(at.ball - next.ball).toBeLessThan(5 * 360);
      const offset = (((next.ball - next.wheel) % 360) + 360) % 360;
      expect(offset).toBeCloseTo((pocket * 360) / POCKETS, 6);
      at = next;
    }
  });

  it("the pocket is fixed by the stock and the spin", () => {
    expect(landingPocket("KO", 3)).toBe(landingPocket("KO", 3));
    const pockets = new Set(Array.from({ length: 30 }, (_, i) => landingPocket("KO", i + 1)));
    expect(pockets.size).toBeGreaterThan(10);
  });
});
