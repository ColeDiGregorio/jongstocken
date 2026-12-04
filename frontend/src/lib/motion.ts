// Small motion helpers (context/DESIGN.md "Polish pass"). Display only: a tween never feeds
// a number back into anything; the final frame always shows the API's own value.
import { useEffect, useRef, useState } from "react";

/** Ease-out cubic: fast start, gentle landing. t in [0, 1]. */
export const easeOut = (t: number) => 1 - (1 - Math.min(1, Math.max(0, t))) ** 3;

/** The value `t` of the way from `from` to `to`, eased. */
export const tweenAt = (from: number, to: number, t: number) => from + (to - from) * easeOut(t);

export const prefersReducedMotion = () =>
  typeof window !== "undefined" && typeof window.matchMedia === "function"
    ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
    : true;

/**
 * Counts from the previous value (0 on first show) to `target` over `ms`. Returns null when the
 * tween is done (or skipped), so callers render the exact value then, never a rounded float.
 */
export function useCountUp(target: number | null, ms = 700): number | null {
  const [frame, setFrame] = useState<number | null>(null);
  const from = useRef<number>(0);
  useEffect(() => {
    if (target === null || !Number.isFinite(target) || prefersReducedMotion()) {
      setFrame(null);
      if (target !== null) from.current = target;
      return;
    }
    const start = from.current;
    if (start === target) return;
    let raf = 0;
    const t0 = performance.now();
    const step = (now: number) => {
      const t = (now - t0) / ms;
      if (t >= 1) {
        from.current = target;
        setFrame(null);
        return;
      }
      const v = tweenAt(start, target, t);
      from.current = v;
      setFrame(v);
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [target, ms]);
  return frame;
}
