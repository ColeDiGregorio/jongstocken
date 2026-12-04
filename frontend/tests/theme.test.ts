import { describe, expect, it } from "vitest";

import { nextTheme, parseTheme } from "../src/lib/theme";

describe("theme", () => {
  it("cycles System → Light → Dark → System", () => {
    expect(nextTheme("system")).toBe("light");
    expect(nextTheme("light")).toBe("dark");
    expect(nextTheme("dark")).toBe("system");
  });

  it("reads a saved choice, anything else follows the system", () => {
    expect(parseTheme("light")).toBe("light");
    expect(parseTheme("dark")).toBe("dark");
    expect(parseTheme(null)).toBe("system");
    expect(parseTheme("blue")).toBe("system");
  });
});
