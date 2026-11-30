import rawTokens from "../../design/tokens.json";

export type ColorTokenName =
  | "background"
  | "surface"
  | "surfaceAlt"
  | "primary"
  | "onPrimary"
  | "text"
  | "mutedText"
  | "success"
  | "warning"
  | "error";

export type SpacingTokenName = "xs" | "sm" | "md" | "lg" | "xl";
export type RadiusTokenName = "sm" | "md" | "lg";
export type TypographyTokenName = "caption" | "body" | "title";

export interface AccessibilityBaseline {
  readonly minTouchTargetDp: number;
  readonly minimumContrastRatio: number;
  readonly supportFontScale: boolean;
  readonly supportReduceMotion: boolean;
}

export interface DesignTokens {
  readonly version: number;
  readonly colors: Readonly<Record<ColorTokenName, string>>;
  readonly spacing: Readonly<Record<SpacingTokenName, number>>;
  readonly radius: Readonly<Record<RadiusTokenName, number>>;
  readonly typography: Readonly<Record<TypographyTokenName, number>>;
  readonly accessibility: AccessibilityBaseline;
}

/** Typed view of the canonical clients/shared/design/tokens.json file. */
export const designTokens: DesignTokens = rawTokens as DesignTokens;

export function getColor(name: ColorTokenName): string {
  return designTokens.colors[name];
}

export function getSpacing(name: SpacingTokenName): number {
  return designTokens.spacing[name];
}

export function getRadius(name: RadiusTokenName): number {
  return designTokens.radius[name];
}

export function getFontSize(name: TypographyTokenName): number {
  return designTokens.typography[name];
}

export function getAccessibilityBaseline(): AccessibilityBaseline {
  return designTokens.accessibility;
}

export function meetsMinimumTouchTarget(sizeDp: number): boolean {
  return sizeDp >= designTokens.accessibility.minTouchTargetDp;
}

export function meetsMinimumContrastRatio(contrastRatio: number): boolean {
  return contrastRatio >= designTokens.accessibility.minimumContrastRatio;
}
