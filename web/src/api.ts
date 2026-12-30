import { ApiError, NetworkError } from "./network";
import { answer, NO_SERVER } from "./online";

export { ApiError, NetworkError };

export async function api<T>(path: string, options: { method?: string; key?: string; device?: string; body?: unknown } = {}): Promise<T> {
  if (NO_SERVER) return (await answer(path, options.body, options.device)) as T;
  let response: Response;
  try {
    response = await fetch("/api" + path, {
      method: options.method ?? (options.body === undefined ? "GET" : "POST"),
      headers: {
        ...(options.key ? { Authorization: `Bearer ${options.key}` } : {}),
        ...(options.device ? { "X-Relay-Device": options.device } : {}),
        ...(options.body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: AbortSignal.timeout(15000),
    });
    if (response.status === 204) return undefined as T;
    const type = response.headers.get("content-type") ?? "";
    if (response.ok && type.includes("text/csv")) return (await response.blob()) as T;
    const data = await response.json().catch(() => null);
    if (response.ok && data !== null) return data as T;
    if (response.status === 429) throw new NetworkError(data?.message ?? "Too many requests. Wait a minute, then try again.");
    if (response.status < 500 && data?.error) throw new ApiError(response.status, data.error, data.message, data.details);
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new NetworkError("Could not reach Relay.");
  }
  // 5xx, or a page that is not ours (a Wi-Fi sign-in page, say): treat as "try again later".
  throw new NetworkError("Relay is not answering properly right now.");
}
