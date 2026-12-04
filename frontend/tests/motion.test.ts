import { describe, expect, it } from "vitest";

import { easeOut, tweenAt } from "../src/lib/motion";

describe("motion", () => {
  it("eases from 0 to 1 and clamps outside that", () => {
    expect(easeOut(0)).toBe(0);
    expect(easeOut(1)).toBe(1);
    expect(easeOut(-1)).toBe(0);
    expect(easeOut(2)).toBe(1);
    expect(easeOut(0.5)).toBeGreaterThan(0.5); // ease-out: past halfway at half time
  });

  it("tweens between two values, either direction", () => {
    expect(tweenAt(10, 20, 0)).toBe(10);
    expect(tweenAt(10, 20, 1)).toBe(20);
    expect(tweenAt(20, 10, 1)).toBe(10);
    const mid = tweenAt(0, 100, 0.5);
    expect(mid).toBeGreaterThan(50);
    expect(mid).toBeLessThan(100);
  });
});
