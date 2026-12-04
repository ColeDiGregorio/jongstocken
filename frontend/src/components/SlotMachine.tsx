// The Wheel page's slot machine (context/WHEEL_PLAN.md W4): three reels of tickers that spin
// and stop one after another on `target`. Display only: the stock always comes from the API
// (the Wheel's spin, or a pull); the reels just show it arriving.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { prefersReducedMotion } from "../lib/motion";
import { reelStrip } from "../lib/slot";

const ROW = 52; // px per ticker on a reel; the window shows 3, the middle one on the payline
const REELS = 3;
const BULBS = 11;

export function SlotMachine({ target, spinId, filler, onLanded, onPull, busy = false, label }: {
  target: string | null; // null: nothing to show yet ("?")
  spinId: number; // each new value spins the reels again; 0 shows `target` at rest
  filler: string[]; // tickers to blur past
  onLanded: () => void;
  onPull?: () => void; // the lever
  busy?: boolean;
  label: string; // what the reels are showing, for screen readers
}) {
  const reels = useRef<(HTMLDivElement | null)[]>([]);
  const [phase, setPhase] = useState<"rest" | "spinning" | "won">("rest");
  const [pulled, setPulled] = useState(false);
  const landedRef = useRef(onLanded);
  landedRef.current = onLanded;

  // One strip per reel: filler, then the target on the payline, then one more below it.
  const strips = useMemo(
    () => Array.from({ length: REELS }, (_, i) => reelStrip(filler, target ?? "?", spinId, i)),
    [filler, target, spinId],
  );

  // Before paint, so new strips never flash at the old position.
  useLayoutEffect(() => {
    const els = reels.current.slice(0, REELS);
    const end = (i: number) => -(strips[i]!.length - 3) * ROW; // target in the middle row
    if (spinId === 0 || target === null) {
      els.forEach((el, i) => el && (el.style.transform = `translateY(${end(i)}px)`));
      setPhase("rest");
      return;
    }
    if (prefersReducedMotion() || typeof els[0]?.animate !== "function") {
      els.forEach((el, i) => el && (el.style.transform = `translateY(${end(i)}px)`));
      setPhase("won");
      landedRef.current();
      return;
    }
    setPhase("spinning");
    let live = true;
    const runs = els.map((el, i) => {
      if (!el) return null;
      el.style.transform = `translateY(${end(i)}px)`; // where it rests once the animation ends
      return el.animate(
        [
          { transform: "translateY(0)", filter: "blur(2px)" },
          { transform: `translateY(${end(i)}px)`, filter: "blur(0)" },
        ],
        // each reel stops a beat after the one before, with a small settle past the line
        { duration: 1500 + i * 550, easing: "cubic-bezier(0.18, 0.7, 0.22, 1.04)" },
      );
    });
    runs.at(-1)?.finished.then(
      () => {
        if (!live) return;
        setPhase("won");
        landedRef.current();
      },
      () => {}, // cancelled by a newer spin
    );
    return () => {
      live = false;
      runs.forEach((r) => r?.cancel());
    };
  }, [strips, spinId, target]);

  // The win flash fades back to rest.
  useEffect(() => {
    if (phase !== "won") return;
    const t = setTimeout(() => setPhase("rest"), 1600);
    return () => clearTimeout(t);
  }, [phase]);

  const pull = () => {
    if (!onPull || busy || phase === "spinning") return;
    setPulled(true);
    setTimeout(() => setPulled(false), 450);
    onPull();
  };

  return (
    <div className={`slot ${phase}`}>
      <div className="slot-lights" aria-hidden>
        {Array.from({ length: BULBS }, (_, i) => <i key={i} style={{ animationDelay: `${(i % 3) * 0.22}s` }} />)}
      </div>
      <div className="slot-body">
        <div className="slot-window" role="img" aria-label={label}>
          {strips.map((strip, i) => (
            <div className="slot-reel" key={i}>
              <div className="slot-strip" ref={(el) => { reels.current[i] = el; }}>
                {strip.map((t, j) => (
                  <span className="slot-cell" key={j} style={{ height: ROW }}>{t}</span>
                ))}
              </div>
            </div>
          ))}
          <span className="slot-payline" aria-hidden />
        </div>
        {onPull && (
          <button
            type="button"
            className={`slot-lever${pulled ? " pulled" : ""}`}
            onClick={pull}
            disabled={busy || phase === "spinning"}
            tabIndex={-1}
            aria-hidden
          >
            <span className="slot-knob" />
            <span className="slot-stick" />
          </button>
        )}
      </div>
      <p className="sr-only" aria-live="polite">{phase === "won" ? label : ""}</p>
    </div>
  );
}

