import { describe, expect, it } from "vitest";
import { escapeHtml, fmtKm, fmtMin, fmtPct } from "../format";

describe("formatting", () => {
  it("formats minutes, switching to hours past 90 min", () => {
    expect(fmtMin(null)).toBe("—");
    expect(fmtMin(42.4)).toBe("42 min");
    expect(fmtMin(89.6)).toBe("90 min");
    expect(fmtMin(147)).toBe("2 h 27 min");
  });
  it("formats distances and percentages", () => {
    expect(fmtKm(undefined)).toBe("—");
    expect(fmtKm(12.345)).toBe("12.3 km");
    expect(fmtPct(53.25)).toBe("53.3%");
  });
});

describe("escapeHtml", () => {
  it("neutralises HTML in names shown in map popups", () => {
    expect(escapeHtml(`<img src=x onerror="alert(1)">`)).toBe("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;");
    expect(escapeHtml("Tom & Jerry's")).toBe("Tom &amp; Jerry&#39;s");
  });
});
