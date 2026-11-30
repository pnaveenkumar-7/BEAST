import rawRoutes from "../../navigation/routes.json";

export type Platform = "ANDROID" | "WINDOWS";

export interface RouteDefinition {
  readonly id: string;
  readonly path: string;
  readonly platforms: readonly Platform[];
  readonly capabilities: readonly string[];
  readonly requiresSession: boolean;
}

interface RoutesFile {
  readonly version: number;
  readonly routes: readonly RouteDefinition[];
}

const routesFile = rawRoutes as RoutesFile;

/** Typed, frozen view of the canonical clients/shared/navigation/routes.json. */
export const navigationVersion: number = routesFile.version;
export const navigationRoutes: readonly RouteDefinition[] = Object.freeze(
  routesFile.routes.map((route) => Object.freeze(route)),
);

export function listRoutes(): readonly RouteDefinition[] {
  return navigationRoutes;
}

export function getRoute(routeId: string): RouteDefinition | undefined {
  return navigationRoutes.find((route) => route.id === routeId);
}

/**
 * Route permission check. Unknown routes, unsupported platforms, missing
 * server capabilities and missing sessions all deny navigation.
 */
export function canOpenRoute(
  routeId: string,
  platform: Platform,
  capabilities: readonly string[],
  hasSession: boolean,
): boolean {
  const route = getRoute(routeId);
  if (route === undefined) return false;
  if (!route.platforms.includes(platform)) return false;
  if (route.requiresSession && !hasSession) return false;

  const available = new Set(capabilities);
  return route.capabilities.every((capability) => available.has(capability));
}
