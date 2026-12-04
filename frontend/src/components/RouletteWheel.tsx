// The Wheel page's roulette wheel (context/WHEEL_PLAN.md W4): the other machine besides the
// slots. The wheel turns one way and the ball the other; the ball drops into a pocket and the
// stock shows in the hub. The pockets carry no names: which stock lands always comes from the
// API (the Wheel's spin or a pull), and the pocket is just where the ball happens to stop.
import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { prefersReducedMotion } from "../lib/motion";
import { POCKETS, landingPocket, rouletteTurn } from "../lib/slot";

const C = 150; // the SVG's centre (viewBox 0 0 300 300)
const STEP = 360 / POCKETS;
const R_TRACK = 0.433; // the ball's orbit, as a fraction of the wheel's width
const R_POCKET = 0.335; // where it rests in a pocket
const DURATION = 4600;

const pt = (r: number, deg: number) => {
  const a = (deg * Math.PI) / 180;
  return `${(C + r * Math.sin(a)).toFixed(2)} ${(C - r * Math.cos(a)).toFixed(2)}`;
};

/** One pocket: a wedge between the pocket ring's inner and outer edge. */
const wedge = (i: number, r0: number, r1: number) => {
  const a0 = i * STEP - STEP / 2;
  const a1 = a0 + STEP;
  return `M${pt(r1, a0)} A${r1} ${r1} 0 0 1 ${pt(r1, a1)} L${pt(r0, a1)} A${r0} ${r0} 0 0 0 ${pt(r0, a0)} Z`;
};

const pocketFill = (i: number) => (i === 0 ? "var(--wheel)" : i % 2 ? "var(--roulette-red)" : "var(--roulette-black)");

// Drawn once: the pockets never change.
const POCKET_PATHS = Array.from({ length: POCKETS }, (_, i) => (
  <path key={i} d={wedge(i, 86, 118)} fill={pocketFill(i)} stroke="var(--jackpot)" strokeOpacity="0.55" strokeWidth="0.8" />
));

export function RouletteWheel({ target, spinId, onLanded, label }: {
  target: string | null; // null: nothing to show yet ("?")
  spinId: number; // each new value spins again; 0 shows `target` at rest
  onLanded: () => void;
  label: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const rotor = useRef<HTMLDivElement>(null);
  const orbit = useRef<HTMLDivElement>(null);
  const ball = useRef<HTMLSpanElement>(null);
  const angles = useRef({ wheel: 0, ball: 0 }); // where things rest now, in degrees
  const [phase, setPhase] = useState<"rest" | "spinning" | "won">("rest");
  const landedRef = useRef(onLanded);
  landedRef.current = onLanded;

  useLayoutEffect(() => {
    const [w, o, b, el] = [rotor.current, orbit.current, ball.current, box.current];
    if (!w || !o || !b || !el) return;
    const size = el.offsetWidth || 300;
    const rest = (wheel: number, ballAt: number) => {
      w.style.transform = `rotate(${wheel}deg)`;
      o.style.transform = `rotate(${ballAt}deg)`;
      b.style.transform = `translateY(${-R_POCKET * size}px)`;
      angles.current = { wheel, ball: ballAt };
    };
    if (spinId === 0 || target === null) {
      rest(angles.current.wheel, angles.current.wheel + landingPocket(target ?? "?", 0) * STEP);
      setPhase("rest");
      return;
    }
    const turn = rouletteTurn(angles.current, landingPocket(target, spinId), spinId);
    if (prefersReducedMotion() || typeof w.animate !== "function") {
      rest(turn.wheel, turn.ball);
      setPhase("won");
      landedRef.current();
      return;
    }
    setPhase("spinning");
    const from = angles.current;
    const [track, pocket] = [-R_TRACK * size, -R_POCKET * size];
    const runs = [
      w.animate([{ transform: `rotate(${from.wheel}deg)` }, { transform: `rotate(${turn.wheel}deg)` }], {
        duration: DURATION,
        easing: "cubic-bezier(0.15, 0.55, 0.25, 1)",
      }),
      o.animate([{ transform: `rotate(${from.ball}deg)` }, { transform: `rotate(${turn.ball}deg)` }], {
        duration: DURATION,
        easing: "cubic-bezier(0.1, 0.62, 0.2, 1)",
      }),
      // rolls on the track, drops in, bounces twice and settles
      b.animate(
        [
          { transform: `translateY(${pocket}px)`, offset: 0 },
          { transform: `translateY(${track}px)`, offset: 0.06 },
          { transform: `translateY(${track}px)`, offset: 0.58 },
          { transform: `translateY(${pocket}px)`, offset: 0.7 },
          { transform: `translateY(${pocket - 0.05 * size}px)`, offset: 0.76 },
          { transform: `translateY(${pocket}px)`, offset: 0.82 },
          { transform: `translateY(${pocket - 0.018 * size}px)`, offset: 0.87 },
          { transform: `translateY(${pocket}px)`, offset: 0.92 },
          { transform: `translateY(${pocket}px)`, offset: 1 },
        ],
        { duration: DURATION, easing: "linear" },
      ),
    ];
    rest(turn.wheel, turn.ball); // where everything stays once the animations end
    let live = true;
    runs[0]!.finished.then(
      () => {
        if (!live) return;
        setPhase("won");
        landedRef.current();
      },
      () => {}, // cancelled by a newer spin
    );
    return () => {
      live = false;
      runs.forEach((r) => r.cancel());
    };
  }, [spinId, target]);

  // The win glow fades back to rest.
  useEffect(() => {
    if (phase !== "won") return;
    const t = setTimeout(() => setPhase("rest"), 1600);
    return () => clearTimeout(t);
  }, [phase]);

  return (
    <div className={`roulette ${phase}`} ref={box} role="img" aria-label={label}>
      <svg className="roulette-base" viewBox="0 0 300 300" aria-hidden>
        <circle cx={C} cy={C} r={148} fill="var(--roulette-rim)" stroke="var(--jackpot)" strokeWidth="3" />
        <circle cx={C} cy={C} r={138} fill="var(--surface)" />
        <circle cx={C} cy={C} r={138} fill="none" stroke="var(--border-strong)" strokeWidth="1" />
        {Array.from({ length: 8 }, (_, i) => (
          // the diamonds on the track that knock the ball about
          <path key={i} d={`M${pt(131, i * 45)} L${pt(127, i * 45 + 2.2)} L${pt(123, i * 45)} L${pt(127, i * 45 - 2.2)} Z`} fill="var(--jackpot)" />
        ))}
      </svg>
      <div className="roulette-rotor" ref={rotor} aria-hidden>
        <svg viewBox="0 0 300 300">
          <circle cx={C} cy={C} r={120} fill="var(--roulette-rim)" />
          {POCKET_PATHS}
          <circle cx={C} cy={C} r={86} fill="var(--wheel)" />
          <circle cx={C} cy={C} r={86} fill="none" stroke="var(--jackpot)" strokeWidth="2" />
          {[0, 90, 180, 270].map((a) => (
            <path key={a} d={`M${pt(44, a)} L${pt(78, a)}`} stroke="var(--jackpot)" strokeWidth="5" strokeLinecap="round" />
          ))}
        </svg>
      </div>
      <div className="roulette-orbit" ref={orbit} aria-hidden>
        <span className="roulette-ball" ref={ball} />
      </div>
      <div className="roulette-hub">
        <span className="roulette-ticker" key={`${phase === "spinning" ? "spin" : target}-${spinId}`}>
          {phase === "spinning" || !target ? "?" : target}
        </span>
      </div>
    </div>
  );
}

