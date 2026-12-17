/**
 * Typed client for the vision service's `/api` (accounts, profiles, modules).
 *
 * Every call carries the bearer token issued at sign-in, and every error comes
 * back as an {@link ApiError} carrying the backend's own `code` and message, so
 * screens can show the real reason ("That username is already taken") instead of
 * a generic failure.
 */
import { VISION_HOST } from '../app.config';

export const API_URL = `http://${VISION_HOST}/api`;

export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

/**
 * Absolute URL for something the vision service serves, such as an avatar.
 *
 * `avatarPhoto` comes back as a path (`/api/users/u_1/avatar`), and the app is
 * served from a different port, so a bare path would resolve against the app
 * and 404.
 */
export function apiAssetUrl(path: string): string {
  return `http://${VISION_HOST}${path}`;
}

let token: string | null = null;

export function setToken(value: string | null): void {
  token = value;
}

export function getToken(): string | null {
  return token;
}

interface ApiOk {
  ok: true;
  [key: string]: unknown;
}

interface ApiFail {
  ok: false;
  error: { code: string; message: string };
}

/** Call `/api<path>`; throws ApiError on anything but a 2xx `{ok:true}`. */
export async function api<T extends object = ApiOk>(
  path: string,
  init: { method?: string; body?: unknown } = {},
): Promise<T> {
  const headers: Record<string, string> = {};
  if (init.body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = `Bearer ${token}`;

  let res: Response;
  try {
    res = await fetch(API_URL + path, {
      method: init.method ?? (init.body === undefined ? 'GET' : 'POST'),
      headers,
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
    });
  } catch {
    // The service is down or still starting: the sign-in screen says so.
    throw new ApiError('offline', 'Cannot reach the vision service. Is it running?', 0);
  }

  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    /* empty or non-JSON body */
  }
  if (!res.ok || !data || (data as ApiFail).ok === false) {
    const err = (data as ApiFail | null)?.error;
    throw new ApiError(err?.code ?? 'error', err?.message ?? `Request failed (${res.status}).`, res.status);
  }
  return data as T;
}
