import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

type Rgb = [number, number, number];
type Rgba = [number, number, number, number];

const tokensCss = readFileSync(resolve(__dirname, "../src/styles/tokens.css"), "utf8");
const appCss = readFileSync(resolve(__dirname, "../src/styles/app.css"), "utf8");

function parseColor(raw: string): Rgba {
  const s = raw.trim();
  if (s.startsWith("#")) {
    const hex = s.slice(1);
    const full = hex.length === 3 ? hex.split("").map((c) => c + c).join("") : hex;
    return [
      parseInt(full.slice(0, 2), 16),
      parseInt(full.slice(2, 4), 16),
      parseInt(full.slice(4, 6), 16),
      1,
    ];
  }
  const m = s.match(/^rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)(?:\s*,\s*([\d.]+))?\s*\)$/);
  if (!m) throw new Error(`Unsupported color format in tokens.css: ${raw}`);
  return [Number(m[1]), Number(m[2]), Number(m[3]), m[4] === undefined ? 1 : Number(m[4])];
}

function composite(fg: Rgba, bg: Rgb): Rgb {
  const a = fg[3];
  return [
    Math.round(fg[0] * a + bg[0] * (1 - a)),
    Math.round(fg[1] * a + bg[1] * (1 - a)),
    Math.round(fg[2] * a + bg[2] * (1 - a)),
  ];
}

function luminance([r, g, b]: Rgb): number {
  const lin = (c: number) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
}

function contrast(a: Rgb, b: Rgb): number {
  const la = luminance(a);
  const lb = luminance(b);
  const [hi, lo] = la > lb ? [la, lb] : [lb, la];
  return (hi + 0.05) / (lo + 0.05);
}

function splitLightDark(val: string): [string, string] | null {
  if (!val.startsWith("light-dark(") || !val.endsWith(")")) return null;
  const inner = val.slice("light-dark(".length, -1);
  let depth = 0;
  for (let i = 0; i < inner.length; i++) {
    const ch = inner[i];
    if (ch === "(") depth++;
    else if (ch === ")") depth--;
    else if (ch === "," && depth === 0) {
      return [inner.slice(0, i).trim(), inner.slice(i + 1).trim()];
    }
  }
  return null;
}

function extractTokens(css: string): { light: Record<string, Rgba>; dark: Record<string, Rgba> } {
  const light: Record<string, Rgba> = {};
  const dark: Record<string, Rgba> = {};
  // Strip comments before matching custom properties.
  const stripped = css.replace(/\/\*[\s\S]*?\*\//g, "");
  for (const m of stripped.matchAll(/(--[a-z0-9-]+)\s*:\s*([^;]+);/g)) {
    const [, name, val] = m;
    const trimmed = val.trim();
    const ld = splitLightDark(trimmed);
    if (ld) {
      if (ld[0].startsWith("#") || ld[0].startsWith("rgb")) {
        light[name] = parseColor(ld[0]);
        dark[name] = parseColor(ld[1]);
      }
    } else if (trimmed.startsWith("#") || trimmed.startsWith("rgb")) {
      const c = parseColor(trimmed);
      light[name] = c;
      dark[name] = c;
    }
  }
  return { light, dark };
}

const palettes = extractTokens(tokensCss);

function rgb(theme: "light" | "dark", token: string): Rgb {
  const c = palettes[theme][token];
  expect(c, `Missing ${token} in ${theme}`).toBeDefined();
  return [c[0], c[1], c[2]];
}

describe("RD1 design tokens & WCAG AA contrast", () => {
  it("uses the 3-voice broadsheet font stack and removes Inter", () => {
    expect(tokensCss).toContain("Fraunces Variable");
    expect(tokensCss).toContain("Source Sans 3 Variable");
    expect(tokensCss).toContain("IBM Plex Mono");
    expect(tokensCss).not.toMatch(/Inter/);
    expect(appCss).not.toMatch(/Inter/);
    expect(appCss).not.toMatch(/backdrop-filter/);
  });

  for (const theme of ["light", "dark"] as const) {
    describe(`${theme} theme`, () => {
      const surfaces = ["--canvas", "--surface", "--band"] as const;

      it("keeps primary, muted, and semantic text >= 4.5:1 on canvas, surface, and band", () => {
        for (const fg of ["--text", "--text-muted", "--claret", "--gain", "--loss", "--warn"]) {
          for (const bg of surfaces) {
            const ratio = contrast(rgb(theme, fg), rgb(theme, bg));
            expect(ratio, `${theme} ${fg} on ${bg} (${ratio.toFixed(2)}:1)`).toBeGreaterThanOrEqual(4.5);
          }
        }
      });

      it("keeps primary CTA label (--on-claret) >= 4.5:1 on --claret", () => {
        const ratio = contrast(rgb(theme, "--on-claret"), rgb(theme, "--claret"));
        expect(ratio, `${theme} --on-claret on --claret (${ratio.toFixed(2)}:1)`).toBeGreaterThanOrEqual(4.5);
      });

      it("keeps badge foregrounds >= 4.5:1 over composited badge fills", () => {
        const pairs = [
          ["--gain", "--gain-bg"],
          ["--loss", "--loss-bg"],
          ["--warn", "--warn-bg"],
          ["--claret", "--claret-soft"],
        ] as const;
        for (const [fg, bgToken] of pairs) {
          for (const base of ["--canvas", "--surface"] as const) {
            const bg = composite(palettes[theme][bgToken], rgb(theme, base));
            const ratio = contrast(rgb(theme, fg), bg);
            expect(ratio, `${theme} ${fg} on ${bgToken}/${base} (${ratio.toFixed(2)}:1)`).toBeGreaterThanOrEqual(4.5);
          }
        }
      });

      it("keeps field borders (--rule-field) and benchmark (--wheel) >= 3:1 (WCAG 1.4.11)", () => {
        for (const bg of ["--canvas", "--surface"] as const) {
          expect(contrast(rgb(theme, "--rule-field"), rgb(theme, bg))).toBeGreaterThanOrEqual(3.0);
        }
        for (const bg of surfaces) {
          expect(contrast(rgb(theme, "--wheel"), rgb(theme, bg))).toBeGreaterThanOrEqual(3.0);
        }
      });

      it("keeps player colors >= 3:1 on canvas/surface and white avatar letters >= 4.5:1", () => {
        const white: Rgb = [255, 255, 255];
        for (const p of ["--player-cole", "--player-jon", "--player-aditya"]) {
          const c = rgb(theme, p);
          expect(contrast(white, c), `white on ${p}`).toBeGreaterThanOrEqual(4.5);
          for (const bg of ["--canvas", "--surface"] as const) {
            expect(contrast(c, rgb(theme, bg)), `${theme} ${p} on ${bg}`).toBeGreaterThanOrEqual(3.0);
          }
        }
      });
    });
  }
});
