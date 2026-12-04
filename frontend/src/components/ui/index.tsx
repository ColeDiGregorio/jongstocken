// The design system (context/DESIGN.md, "Components"). Screens are built only from these.
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";

import { Link } from "react-router";

import { ApiError } from "../../api/client";
import type { Participant } from "../../api/types";
import { ERROR_MESSAGES, countdown, errorMessage, pct, sign } from "../../lib/format";
import { playerColor } from "../../lib/players";

export function Card({ label, right, children, className = "" }: {
  label?: ReactNode;
  right?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`card ${className}`}>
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

export type BadgeKind = "info" | "warn" | "good" | "neutral";

export const Badge = ({ kind, children }: { kind: BadgeKind; children: ReactNode }) => (
  <span className={`badge ${kind}`}>{children}</span>
);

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
export function Return({ v, strong = false }: { v: string | number | null | undefined; strong?: boolean }) {
  const s = sign(v);
  const cls = s > 0 ? "gain" : s < 0 ? "loss" : "";
  const arrow = s > 0 ? "▲ " : s < 0 ? "▼ " : "";
  return (
    <span className={`${cls} ${strong ? "strong" : ""}`}>
      {v === null || v === undefined ? "—" : (
        <>
          <span aria-hidden style={{ fontSize: "0.75em" }}>{arrow}</span>
          {pct(v)}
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
  return (
    <div className={segmented ? "segmented" : "tabs"} role="tablist" aria-label={label}>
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

export const Empty = ({ children }: { children: ReactNode }) => <p className="empty">{children}</p>;

/** "Locks in 2d 4h"; reads the lock time from the API, refreshes every 30 s. */
export function Countdown({ at, prefix = "Locks in" }: { at: string; prefix?: string }) {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30_000);
    return () => clearInterval(t);
  }, []);
  const left = countdown(at, now);
  return <span className="meta">{left ? `${prefix} ${left}` : "Locked"}</span>;
}

export function Modal({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    ref.current?.querySelector<HTMLElement>("input, button")?.focus();
    return () => window.removeEventListener("keydown", key);
  }, [onClose]);
  return (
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
    </div>
  );
}

// ---- toast ----

const ToastContext = createContext<(msg: string) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [msg, setMsg] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const show = useCallback((m: string) => {
    setMsg(m);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setMsg(null), 3000);
  }, []);
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div aria-live="polite">{msg && <div className="toast">{msg}</div>}</div>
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
};
