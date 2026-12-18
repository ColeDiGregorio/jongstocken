// The design system (context/REDESIGN_PLAN.md §3, "Modern Financial Broadsheet").
// Screens are built from these primitives.
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";

import { Link } from "react-router";

import { ApiError } from "../../api/client";
import type { Participant } from "../../api/types";
import { ERROR_MESSAGES, countdown, errorMessage, pct, sign } from "../../lib/format";
import { useCountUp } from "../../lib/motion";
import { THEME_LABEL, nextTheme, useTheme } from "../../lib/theme";
import { playerColor } from "../../lib/players";

/**
 * Ruled ledger panel. `hero` frames the page's primary focus panel in `--rule-strong`;
 * `flat` drops the outer box in favor of a 2px top editorial rule.
 */
export function Card({ label, right, children, className = "", hero = false, flat = false }: {
  label?: ReactNode;
  right?: ReactNode;
  children: ReactNode;
  className?: string;
  hero?: boolean;
  flat?: boolean;
}) {
  const cls = ["card", hero ? "hero" : "", flat ? "flat" : "", className].filter(Boolean).join(" ");
  return (
    <section className={cls}>
      {(label || right) && (
        <div className="card-head">
          {label ? <h2 className="micro" style={{ margin: 0 }}>{label}</h2> : <span />}
          {right}
        </div>
      )}
      {children}
    </section>
  );
}

/** Editorial horizontal rule (`default`, `strong` 2px ink, or `dashed` benchmark divider). */
export const Rule = ({ kind = "default", className = "" }: {
  kind?: "default" | "strong" | "dashed";
  className?: string;
}) => (
  <hr className={["rule", kind === "default" ? "" : kind, className].filter(Boolean).join(" ")} />
);

export type ButtonVariant = "secondary" | "primary" | "chip" | "ghost";

/** Tactile keycap button (context/REDESIGN_PLAN.md RD-D3). */
export function Button({
  variant = "secondary",
  size = "md",
  active = false,
  className = "",
  type = "button",
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: "md" | "sm";
  active?: boolean;
}) {
  const cls = [
    "btn",
    variant === "secondary" ? "" : variant,
    size === "sm" ? "small" : "",
    active ? "active" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");
  return <button type={type} className={cls} aria-pressed={variant === "chip" ? active : rest["aria-pressed"]} {...rest} />;
}

export type BadgeKind = "info" | "warn" | "good" | "loss" | "urgent" | "neutral";

/** `pulse` adds a slow pulsing dot, for things that are live right now. */
export const Badge = ({ kind, children, pulse = false }: { kind: BadgeKind; children: ReactNode; pulse?: boolean }) => (
  <span className={`badge ${kind}${pulse ? " pulse" : ""}`}>{children}</span>
);

/**
 * A number that counts up when it first shows and glides when it changes. `format` gets the
 * tweened number mid-flight and the exact API value (string) at rest, so the resting text is
 * always the API's own number. Screen readers get only the resting text.
 */
export function CountUp({ value, format }: {
  value: string | number | null | undefined;
  format: (v: string | number | null | undefined) => string;
}) {
  const n = value === null || value === undefined || value === "" ? null : Number(value);
  const frame = useCountUp(n !== null && Number.isFinite(n) ? n : null);
  const final = format(value);
  if (frame === null) return <>{final}</>;
  return (
    <>
      <span aria-hidden>{format(frame)}</span>
      <span className="sr-only">{final}</span>
    </>
  );
}

export const Avatar = ({ p }: { p: Participant }) => (
  <span className="avatar" style={{ background: playerColor(p.id) }} aria-hidden>
    {p.display_name.slice(0, 1).toUpperCase()}
  </span>
);

export const Monogram = ({ ticker }: { ticker: string }) => (
  <span className="monogram" aria-hidden>
    {ticker.replace(/[^A-Z]/g, "").slice(0, 4)}
  </span>
);

/** Signed % in gain/loss color with an arrow, so the sign is never color-only. */
export function Return({ v, strong = false, animate = false }: {
  v: string | number | null | undefined;
  strong?: boolean;
  animate?: boolean; // count up to the value (hero numbers only)
}) {
  const s = sign(v);
  const cls = s > 0 ? "gain" : s < 0 ? "loss" : "";
  const arrow = s > 0 ? "▲ " : s < 0 ? "▼ " : "";
  return (
    <span className={`mono ${cls}${strong ? " strong" : ""}`}>
      {v === null || v === undefined ? "—" : (
        <>
          <span aria-hidden style={{ fontSize: "0.75em" }}>{arrow}</span>
          {animate ? <CountUp value={v} format={pct} /> : pct(v)}
        </>
      )}
    </span>
  );
}

export function Row({ lead, title, meta, value, sub, href }: {
  lead: ReactNode;
  title: ReactNode;
  meta?: ReactNode;
  value?: ReactNode;
  sub?: ReactNode;
  href?: string;
}) {
  const body = (
    <>
      {lead}
      <div className="lrow-body">
        <span className="lrow-title">{title}</span>
        {meta && <span className="meta">{meta}</span>}
      </div>
      {(value !== undefined || sub) && (
        <div className="lrow-value">
          <span className="strong">{value}</span>
          {sub && <span className="meta">{sub}</span>}
        </div>
      )}
    </>
  );
  return href ? <Link className="lrow" to={href}>{body}</Link> : <div className="lrow">{body}</div>;
}

export function Tabs<T extends string>({ value, options, onChange, segmented = false, label }: {
  value: T;
  options: { value: T; label: ReactNode }[];
  onChange: (v: T) => void;
  segmented?: boolean;
  label: string;
}) {
  // Non-segmented tabs get a sliding 2px claret underline. Segmented switches render as
  // tactile keycap chips, so they skip the sliding bar.
  const ref = useRef<HTMLDivElement>(null);
  const [pill, setPill] = useState<{ x: number; w: number; moving: boolean } | null>(null);
  useLayoutEffect(() => {
    if (segmented) {
      setPill(null);
      return;
    }
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const place = () => {
      const b = el.querySelector<HTMLElement>('[aria-selected="true"]');
      setPill((prev) => (b ? { x: b.offsetLeft, w: b.offsetWidth, moving: prev !== null } : null));
    };
    place();
    const ro = new ResizeObserver(place);
    el.querySelectorAll("button").forEach((b) => ro.observe(b));
    return () => ro.disconnect();
  }, [segmented, value, options.length]);
  return (
    <div
      ref={ref}
      className={`${segmented ? "segmented" : "tabs"}${!segmented && pill ? " has-pill" : ""}`}
      role="tablist"
      aria-label={label}
    >
      {!segmented && pill && (
        <span
          className={`tab-pill${pill.moving ? " moving" : ""}`}
          style={{ width: pill.w, transform: `translateX(${pill.x}px)` }}
          aria-hidden
        />
      )}
      {options.map((o) => (
        <button
          key={o.value}
          role="tab"
          type="button"
          aria-selected={o.value === value}
          onClick={() => onChange(o.value)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export const Skeleton = ({ h = 16, w = "100%", r }: { h?: number; w?: number | string; r?: number }) => (
  <div className="skeleton" style={{ height: h, width: w, borderRadius: r }} aria-hidden />
);

export const SkeletonRows = ({ n = 3 }: { n?: number }) => (
  <div className="list" aria-busy="true" aria-label="Loading">
    {Array.from({ length: n }, (_, i) => (
      <div className="lrow" key={i}>
        <Skeleton h={32} w={32} r={16} />
        <div className="lrow-body" style={{ gap: 6 }}>
          <Skeleton h={12} w="45%" />
          <Skeleton h={10} w="30%" />
        </div>
        <Skeleton h={14} w={56} />
      </div>
    ))}
  </div>
);

/** A request that failed. "Nothing here" answers (404s) read as plain text, not an alert. */
export function ErrorNote({ error, retry }: { error: unknown; retry?: () => void }) {
  const code = error instanceof ApiError ? error.code : undefined;
  const status = error instanceof ApiError ? error.status : 0;
  const signedOut = code === "signed_out" || code === "not_signed_in" || code === "invalid_access_token";
  if (status === 404 || status === 409) return <Empty>{code && ERROR_MESSAGES[code] ? errorMessage(code) : "Nothing here yet."}</Empty>;
  return (
    <div className="note" role="alert">
      <span>{code && ERROR_MESSAGES[code] ? errorMessage(code) : "Couldn't load this. Try again in a minute."}</span>
      {signedOut ? (
        <button className="btn small" onClick={() => window.location.reload()}>Reload</button>
      ) : retry ? (
        <button className="btn small" onClick={retry}>Retry</button>
      ) : null}
    </div>
  );
}

/** Nothing to show yet: a small dashed mark, then the message. */
export const Empty = ({ children }: { children: ReactNode }) => (
  <div className="empty">
    <span className="empty-mark" aria-hidden>{Icons.spark}</span>
    <p>{children}</p>
  </div>
);

/** "Locks in 2d 4h"; reads the lock time from the API, refreshes every 30 s. */
export function Countdown({ at, prefix = "Locks in" }: { at: string; prefix?: string }) {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30_000);
    return () => clearInterval(t);
  }, []);
  const left = countdown(at, now);
  return <span className="meta">{left ? <>{prefix} <span className="mono">{left}</span></> : "Locked"}</span>;
}

export function Modal({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    ref.current?.querySelector<HTMLElement>("input, button")?.focus();
    return () => window.removeEventListener("keydown", key);
  }, [onClose]);
  // Portaled to <body>: a hovered card lifts with a transform, which would otherwise become the
  // containing block of this fixed overlay.
  return createPortal(
    <div className="modal-back" onClick={onClose}>
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        ref={ref}
        onClick={(e) => e.stopPropagation()}
      >
        <h2 className="page-title" style={{ fontSize: 18 }}>{title}</h2>
        {children}
      </div>
    </div>,
    document.body,
  );
}

/** System / Light / Dark: one tap moves to the next. Icon-only on phones. */
export function ThemeSwitch() {
  const [theme, cycle] = useTheme();
  return (
    <button
      type="button"
      className="theme-switch"
      onClick={cycle}
      aria-label={`Theme: ${THEME_LABEL[theme]}. Switch to ${THEME_LABEL[nextTheme(theme)]}`}
      title={`Theme: ${THEME_LABEL[theme]}`}
    >
      {theme === "light" ? Icons.sun : theme === "dark" ? Icons.moon : Icons.auto}
      <span>{THEME_LABEL[theme]}</span>
    </button>
  );
}

// ---- toast ----

const ToastContext = createContext<(msg: string) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [msg, setMsg] = useState<string | null>(null);
  const [leaving, setLeaving] = useState(false);
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  const show = useCallback((m: string) => {
    setMsg(m);
    setLeaving(false);
    timers.current.forEach(clearTimeout);
    timers.current = [setTimeout(() => setLeaving(true), 2800), setTimeout(() => setMsg(null), 3000)];
  }, []);
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div aria-live="polite">{msg && <div className={`toast${leaving ? " leaving" : ""}`}>{msg}</div>}</div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);

// ---- icons (1.75px strokes, currentColor) ----

const icon = (d: ReactNode) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    {d}
  </svg>
);

export const Icons = {
  week: icon(<><rect x="3.5" y="5" width="17" height="15" rx="3" /><path d="M3.5 10h17M8 3v4M16 3v4" /></>),
  standings: icon(<path d="M6 20V11M12 20V5M18 20v-6" />),
  portfolio: icon(<><path d="M4 18l5-5 4 4 7-8" /><path d="M15 9h5v5" /></>),
  history: icon(<><circle cx="12" cy="12" r="8.5" /><path d="M12 7.5V12l3 2" /></>),
  rules: icon(<><path d="M6 4h9l3 3v13H6z" /><path d="M9 11h6M9 15h6" /></>),
  research: icon(<><circle cx="10.5" cy="10.5" r="6" /><path d="M15 15l5 5" /></>),
  market: icon(<path d="M3 12h4l2.5-6 5 12 2.5-6h4" />),
  calendar: icon(<><rect x="3.5" y="5" width="17" height="15" rx="3" /><path d="M3.5 10h17M8 3v4M16 3v4" /><circle cx="12" cy="15" r="1.5" /></>),
  sun: icon(<><circle cx="12" cy="12" r="4" /><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M18.7 5.3l-1.4 1.4M6.7 17.3l-1.4 1.4" /></>),
  moon: icon(<path d="M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10z" />),
  auto: icon(<><circle cx="12" cy="12" r="8.5" /><path d="M12 3.5v17a8.5 8.5 0 0 0 0-17z" fill="currentColor" stroke="none" /></>),
  wheel: icon(<><circle cx="12" cy="12" r="8.5" /><circle cx="12" cy="12" r="2" /><path d="M12 3.5V10M12 14v6.5M3.5 12H10M14 12h6.5M6 6l4.6 4.6M13.4 13.4 18 18M18 6l-4.6 4.6M10.6 13.4 6 18" /></>),
  wildcard: icon(<><rect x="5" y="3.5" width="14" height="17" rx="2.5" /><path d="M12 8.5l1.1 2.3 2.4.3-1.8 1.7.5 2.4-2.2-1.2-2.2 1.2.5-2.4-1.8-1.7 2.4-.3z" /></>),
  spark: icon(<path d="M12 4v4M12 16v4M4 12h4M16 12h4M7 7l2 2M15 15l2 2M17 7l-2 2M9 15l-2 2" />),
};
