// The one way the app talks to the backend: same origin, /api/v1, JSON.

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api/v1${path}`, {
      ...init,
      credentials: "same-origin",
      // Cloudflare Access answers an expired session with a redirect to its login page.
      redirect: "manual",
      headers: { Accept: "application/json", "Content-Type": "application/json", ...init.headers },
    });
  } catch {
    throw new ApiError(0, "network", "Couldn't reach the server.");
  }
  if (res.type === "opaqueredirect" || (res.status >= 300 && res.status < 400)) {
    throw new ApiError(401, "signed_out", "Your sign-in expired.");
  }
  if (!res.ok) {
    let body: { code?: string; message?: string } = {};
    try {
      body = await res.json();
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, body.code ?? "http_error", body.message ?? res.statusText);
  }
  if (res.status === 204) return null as T; // no body (DELETE)
  return (await res.json()) as T;
}

/** A 404 with one of these codes means "nothing yet", not an error. */
export async function apiOrNull<T>(path: string, codes: string[]): Promise<T | null> {
  try {
    return await api<T>(path);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404 && codes.includes(err.code)) return null;
    throw err;
  }
}
