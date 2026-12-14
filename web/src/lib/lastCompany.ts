// The company last opened in this browser (WT-75), for the first card on Nebula's new chat. Kept
// in this browser only, as the Library's recent list is (web/src/lib/recent.ts): storage can be
// missing or full, so every read and write is allowed to fail quietly.

export type LastCompany = { ticker: string; name: string; at: string };

const KEY = "glint.lastCompany.v1";
const listeners = new Set<() => void>();
let cache: { raw: string | null; item: LastCompany | null } = { raw: null, item: null };

/** What storage holds, if it is a company; anything else is nothing. Pure, so it can be tested. */
export function parseLastCompany(raw: string | null): LastCompany | null {
  if (!raw) return null;
  try {
    const x: unknown = JSON.parse(raw);
    if (!x || typeof x !== "object") return null;
    const { ticker, name, at } = x as Record<string, unknown>;
    if (typeof ticker !== "string" || !ticker || typeof name !== "string" || typeof at !== "string") return null;
    return { ticker, name, at };
  } catch {
    return null;
  }
}

function load(): LastCompany | null {
  let raw: string | null = null;
  try {
    raw = window.localStorage.getItem(KEY);
  } catch {
    return cache.item;
  }
  if (raw === cache.raw) return cache.item;
  cache = { raw, item: parseLastCompany(raw) };
  return cache.item;
}

/** Note that a company was opened. Safe to call anywhere in the browser. */
export function recordCompany(ticker: string, name: string): void {
  if (typeof window === "undefined") return;
  const prev = load();
  if (prev?.ticker === ticker && prev.name === name) return; // nothing new to say
  const item: LastCompany = { ticker, name, at: new Date().toISOString() };
  const raw = JSON.stringify(item);
  try {
    window.localStorage.setItem(KEY, raw);
    cache = { raw, item };
  } catch {
    cache = { raw: cache.raw, item }; // storage refused: keep it for this visit
  }
  for (const l of listeners) l();
}

export const lastCompanyStore = {
  subscribe(l: () => void) {
    listeners.add(l);
    return () => {
      listeners.delete(l);
    };
  },
  get: (): LastCompany | null => (typeof window === "undefined" ? null : load()),
  server: (): LastCompany | null => null,
};
