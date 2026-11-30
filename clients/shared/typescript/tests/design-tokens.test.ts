import { describe, expect, it } from "vitest";
import {
  designTokens,
  getAccessibilityBaseline,
  getColor,
  getFontSize,
  getRadius,
  getSpacing,
  meetsMinimumContrastRatio,
  meetsMinimumTouchTarget,
} from "../src";

describe("design tokens", () => {
  it("exposes the canonical token values with typed accessors", () => {
    expect(designTokens.version).toBe(1);
    expect(designTokens.colors).toEqual({
      background: "#0B1020",
      surface: "#151B2E",
      surfaceAlt: "#1D2540",
      primary: "#4F8DF7",
      onPrimary: "#FFFFFF",
      text: "#E6E9F0",
      mutedText: "#A9B0C0",
      success: "#2E7D32",
      warning: "#B26A00",
      error: "#B3261E",
    });
    expect(designTokens.spacing).toEqual({ xs: 4, sm: 8, md: 16, lg: 24, xl: 32 });
    expect(designTokens.radius).toEqual({ sm: 4, md: 8, lg: 16 });
    expect(designTokens.typography).toEqual({
      caption: 12,
      body: 16,
      title: 24,
    });

    expect(getColor("primary")).toBe("#4F8DF7");
    expect(getSpacing("md")).toBe(16);
    expect(getRadius("lg")).toBe(16);
    expect(getFontSize("body")).toBe(16);
  });

  it("provides the accessibility baseline used by client UI", () => {
    expect(getAccessibilityBaseline()).toEqual({
      minTouchTargetDp: 48,
      minimumContrastRatio: 4.5,
      supportFontScale: true,
      supportReduceMotion: true,
    });
    expect(meetsMinimumTouchTarget(48)).toBe(true);
    expect(meetsMinimumTouchTarget(47)).toBe(false);
    expect(meetsMinimumContrastRatio(4.5)).toBe(true);
    expect(meetsMinimumContrastRatio(4.4)).toBe(false);
  });
});
