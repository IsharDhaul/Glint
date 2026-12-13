// The lessons queue in mock mode (WT-67): the engine's export (`web/mocks/fund_lessons.json`,
// written by `glint fixtures synthetic`). `example` is the reflection suite's queue, replayed from
// its recording (a separate fund on ADBE; its decisions are not the illustrative fund's);
// `fund` is the illustrative fund's own, empty with the engine's reason (served for ?mock=empty);
// `no_fund` is the answer before a fund starts (?mock=fresh). Approve and Retire change this
// tab's copy as the engine would: a new event, the lesson moved to its new list, the days from
// the export's own settings. Only the example's lessons can be acted on.

import type { components } from "@/lib/api/types";

type S = components["schemas"];
type Response = S["LessonsResponse"];
type Lesson = S["Lesson"];

type Export = { fund: Response; no_fund: Response; example: Response };
export type Which = "example" | "fund" | "no_fund";

let state: Response | null = null;

async function load(): Promise<Export> {
  return (await import("../../mocks/fund_lessons.json")).default as unknown as Export;
}

export async function lessons(which: Which = "example"): Promise<Response> {
  const data = await load();
  if (which !== "example") return data[which];
  state ??= structuredClone(data.example);
  return state;
}

/** Back to the export (tests). */
export function resetLessons(): void {
  state = null;
}

function addDays(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

export type ActionResult = { ok: Response } | { status: 404 | 409; code: "UNKNOWN_LESSON" | "LESSON_REFUSED"; message: string };

export async function act(id: string, action: "approve" | "retire", reason: string | null): Promise<ActionResult> {
  const r = await lessons();
  const all = [...r.proposed, ...r.active, ...r.past];
  const l = all.find((x) => x.id === id);
  if (!l) return { status: 404, code: "UNKNOWN_LESSON", message: `No lesson '${id}'` };
  if (l.status === "retired") return { status: 409, code: "LESSON_REFUSED", message: `Lesson ${id} was retired; a retired lesson stays retired` };
  const session = r.session ?? new Date().toISOString().slice(0, 10);
  const at = new Date().toISOString();
  let next: Lesson;
  if (action === "approve") {
    const days = r.settings.expiry_days;
    const max = r.settings.max_active;
    if (days == null || max == null) return { status: 409, code: "LESSON_REFUSED", message: "lessons.expiry_days and max_active must be set in config/agents.yaml" };
    if (l.status !== "active" && r.active.length >= max) return { status: 409, code: "LESSON_REFUSED", message: `${r.active.length} lessons are active, the most lessons.max_active allows: retire one first` };
    const until = addDays(session, days);
    next = { ...l, status: "active", expires_on: until, days_left: days, events: [...l.events, { kind: "approved", actor: "local", session, expires_on: until, reason, created_at: at }] };
  } else {
    next = { ...l, status: "retired", expires_on: null, days_left: null, events: [...l.events, { kind: "retired", actor: "local", session, expires_on: null, reason, created_at: at }] };
  }
  const without = (xs: Lesson[]) => xs.filter((x) => x.id !== id);
  const proposed = without(r.proposed);
  const active = without(r.active);
  const past = without(r.past);
  if (next.status === "active") active.push(next);
  else past.unshift(next);
  active.sort((a, b) => (a.expires_on ?? "").localeCompare(b.expires_on ?? "") || a.id.localeCompare(b.id));
  state = { ...r, proposed, active, past, empty_reason: proposed.length ? null : (r.empty_reason ?? "The last reflection left nothing waiting: see its note.") };
  return { ok: state };
}
