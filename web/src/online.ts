// The public site is plain files on GitHub Pages, with no server behind it. This answers the same
// requests as the API, from files made by site/publish.py. Answers never leave the visitor's browser.
import { ApiError, NetworkError } from "./network";

export const NO_SERVER = import.meta.env.VITE_NO_SERVER === "1";

type Flight = { flight: string; description: string; losses_air: number; losses_ground: number; losses_off: number; failsafes: string[] };
const WHERE: Record<string, (f: Flight) => boolean> = {
  "": () => true, air: (f) => f.losses_air > 0, ground: (f) => f.losses_ground > 0, off: (f) => f.losses_off > 0, failsafe: (f) => f.failsafes.length > 0,
};

async function file(name: string) {
  let response: Response;
  try {
    response = await fetch(`${import.meta.env.BASE_URL}data/${name}.json`);
  } catch {
    throw new NetworkError("You seem to be offline.");
  }
  if (response.status === 404) throw new ApiError(404, "not_found", "There is nothing at that address.");
  if (!response.ok) throw new NetworkError("The site is not answering properly right now.");
  return response.json();
}

export function search(all: Flight[], words: string, where: string) {
  const wanted = words.toLowerCase().split(/\s+/).filter(Boolean).slice(0, 10);
  const flights = all.filter((f) => WHERE[where]!(f) && wanted.every((w) => f.description.toLowerCase().includes(w)));
  return { engine: "browser", found: flights.length, flights: flights.slice(0, 100) };
}

export async function answer(path: string, body: unknown): Promise<unknown> {
  const url = new URL(path, "http://relay");
  const [, section, id, action] = url.pathname.split("/");
  if (section === "sync") return { results: (body as { submissions: { id: string }[] }).submissions.map((s) => ({ id: s.id, status: "accepted" })), solved: [] };
  if (section === "me" || action === "join") return {};
  if (section === "organizer") return url.pathname.includes("/people/") ? file(`people/${url.pathname.split("/").pop()}`) : file("demo");
  if (section === "config") return file("config");
  if (section === "challenges" && /^[A-Z0-9]+$/.test(id ?? "")) return file(`challenges/${id}`);
  if (section === "flights" && id && /^[a-z0-9-]+$/.test(id)) return file(`flights/${id}`);
  if (section === "flights" && !id) {
    const { overview, flights } = await file("flights");
    return { overview, ...search(flights, url.searchParams.get("q") ?? "", url.searchParams.get("where") ?? "") };
  }
  throw new ApiError(404, "not_found", "There is nothing at that address.");
}
