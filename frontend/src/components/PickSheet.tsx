// Thumb-zone phone bottom sheet for editing your open week's pick and Wildcard
// (context/REDESIGN_PLAN.md §4 & §5A, RD-D5).
import { useEffect, type ReactNode } from "react";
import { createPortal } from "react-dom";

export type SheetTab = "pick" | "wildcard";

export function PickSheet({
  open,
  tab,
  onTabChange,
  hasWildcard,
  title,
  onClose,
  pickContent,
  wildcardContent,
}: {
  open: boolean;
  tab: SheetTab;
  onTabChange: (t: SheetTab) => void;
  hasWildcard: boolean;
  title: string;
  onClose: () => void;
  pickContent: ReactNode;
  wildcardContent?: ReactNode;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return createPortal(
    <div className="modal-back sheet-back" onClick={onClose}>
      <div
        className="modal sheet-dialog"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="sheet-head">
          <div className="stack" style={{ gap: 2 }}>
            <span className="micro">Your week slip</span>
            <h2 className="section-title">{title}</h2>
          </div>
          <button type="button" className="btn small ghost" onClick={onClose}>
            Done
          </button>
        </div>

        {hasWildcard && (
          <div className="sheet-tabs" role="tablist" aria-label="Edit pick or Wildcard">
            <button
              type="button"
              role="tab"
              aria-selected={tab === "pick"}
              className={`btn chip${tab === "pick" ? " active" : ""}`}
              onClick={() => onTabChange("pick")}
            >
              Regular Pick
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "wildcard"}
              className={`btn chip${tab === "wildcard" ? " active" : ""}`}
              onClick={() => onTabChange("wildcard")}
            >
              Wildcard
            </button>
          </div>
        )}

        <div className="sheet-body">
          {tab === "wildcard" && hasWildcard ? wildcardContent : pickContent}
        </div>
      </div>
    </div>,
    document.body,
  );
}
