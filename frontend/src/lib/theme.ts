// Light / dark theme (context/DESIGN.md "Dark mode"). "system" follows the device; light and dark
// pin it via <html data-theme>. index.html applies the saved choice before first paint.
import { useEffect, useState } from "react";

export type ThemeChoice = "system" | "light" | "dark";

export const THEME_KEY = "jongstocken-theme";

export const THEME_LABEL: Record<ThemeChoice, string> = { system: "System", light: "Light", dark: "Dark" };

/** System → Light → Dark → System. */
export const nextTheme = (t: ThemeChoice): ThemeChoice => (t === "system" ? "light" : t === "light" ? "dark" : "system");

export const parseTheme = (v: string | null | undefined): ThemeChoice => (v === "light" || v === "dark" ? v : "system");

function readTheme(): ThemeChoice {
  try {
    return parseTheme(localStorage.getItem(THEME_KEY));
  } catch {
    return "system"; // storage blocked (private mode): follow the device
  }
}

function saveTheme(t: ThemeChoice) {
  try {
    if (t === "system") localStorage.removeItem(THEME_KEY);
    else localStorage.setItem(THEME_KEY, t);
  } catch {
    // not saved; the choice still holds until the page reloads
  }
}

/** Point the browser's own chrome (phone status bar) at the page's canvas color. */
function syncThemeColor() {
  const meta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]');
  const bg = getComputedStyle(document.documentElement).backgroundColor;
  if (meta && bg) meta.content = bg;
}

function applyTheme(t: ThemeChoice) {
  const root = document.documentElement;
  if (t === "system") delete root.dataset.theme;
  else root.dataset.theme = t;
  syncThemeColor();
}

export function useTheme() {
  const [theme, setTheme] = useState<ThemeChoice>(readTheme);
  useEffect(() => {
    applyTheme(theme);
    saveTheme(theme);
    if (theme !== "system" || typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    mq.addEventListener("change", syncThemeColor);
    return () => mq.removeEventListener("change", syncThemeColor);
  }, [theme]);
  return [theme, () => setTheme(nextTheme)] as const;
}
