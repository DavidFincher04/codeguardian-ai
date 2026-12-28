/**
 * Navigation helpers shared by auth pages and protected routes (owner W8).
 */

const AUTH_PATHS = new Set(["/login", "/register"]);

/**
 * Accept only same-origin absolute paths. Rejects external URLs, protocol
 * relative URLs (`//evil.example`), backslashes, control characters and the
 * auth pages themselves (to avoid redirect loops).
 */
export function getSafeNextPath(
  raw: string | null | undefined,
  fallback = "/app",
): string {
  if (!raw) {
    return fallback;
  }
  if (!raw.startsWith("/") || raw.startsWith("//")) {
    return fallback;
  }
  if (raw.includes("\\") || /[\u0000-\u001f\u007f]/.test(raw)) {
    return fallback;
  }
  const pathOnly = raw.split(/[?#]/, 1)[0];
  if (!pathOnly || AUTH_PATHS.has(pathOnly)) {
    return fallback;
  }
  return raw;
}

/** Read `next` from a location search string and validate it. */
export function getNextFromSearch(search: string, fallback = "/app"): string {
  const params = new URLSearchParams(search);
  return getSafeNextPath(params.get("next"), fallback);
}

/** Build `/login?next=...` for a protected path (pathname + search + hash). */
export function buildLoginUrl(
  path: string,
  search = "",
  hash = "",
): string {
  const target = getSafeNextPath(`${path}${search}${hash}`, "/app");
  if (target === "/app" && path !== "/app") {
    return "/login";
  }
  return `/login?next=${encodeURIComponent(target)}`;
}

/** Append the current safe `next` value to an auth link, if any. */
export function authLinkWithNext(
  pathname: "/login" | "/register",
  search: string,
): string {
  const params = new URLSearchParams(search);
  const rawNext = params.get("next");
  if (!rawNext) {
    return pathname;
  }
  const safe = getSafeNextPath(rawNext);
  const nextParams = new URLSearchParams();
  nextParams.set("next", safe);
  return `${pathname}?${nextParams.toString()}`;
}
