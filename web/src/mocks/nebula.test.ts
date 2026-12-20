import { describe, expect, it } from "vitest";
import nebulaJson from "../../mocks/nebula.json";
import type { components } from "@/lib/api/types";
import { replies } from "@/lib/nebula/chat";
import { END_MS, FIRST_MS, MockNebula, type NebulaMockFile, RESULT_MS, STEP_GAP_MS, STORE_KEY, timeline } from "./nebula";
import type { MockResult } from "./user";

type S = components["schemas"];
const file = nebulaJson as unknown as NebulaMockFile;

function memory() {
  const m = new Map<string, string>();
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), m };
}

function store(opts: { plain?: S["ChatPlainReason"] | null; storage?: ReturnType<typeof memory>; empty?: boolean } = {}) {
  let now = Date.parse("2026-12-11T15:00:00Z");
  let n = 0;
  const s = new MockNebula(file, { now: () => now, newId: () => `id${++n}`, storage: opts.storage ?? memory(), plain: () => opts.plain ?? null, empty: () => opts.empty ?? false });
  return { s, tick: (ms: number) => (now += ms) };
}

const body = <T,>(r: MockResult<T>): T => {
  if ("error" in r) throw new Error(`${r.status} ${r.error}: ${r.message}`);
  return r.body;
};

describe("the mock store", () => {
  it("lists the seeded chats newest first", () => {
    const { s } = store();
    const list = body(s.list()).conversations;
    expect(list.map((c) => c.title)).toEqual([
      "What protects Adobe's margin?",
      "Find quality compounders and tell me who nearly made it",
      "Should I buy Adobe?",
      "Illustrative: What is ROIC?",
      "Illustrative: the latest news on SYN0033",
      "Illustrative: SYN0033's return on capital and the news",
    ]);
  });

  it("starts a chat with its first message as its title, working, and puts it first", () => {
    const { s } = store();
    const res = s.start({ text: "What protects Adobe's margin?", model: "claude-opus-5-5", effort: "high" });
    expect(res.status).toBe(202);
    const c = body(res);
    expect(c.conversation).toMatchObject({ title: "What protects Adobe's margin?", status: "working", model: "claude-opus-5-5", effort: "high" });
    expect(c.items.map((i) => i.kind)).toEqual(["user"]);
    expect(body(s.list()).conversations[0]!.id).toBe(c.conversation.id);
  });

  it("plays the scripted reply on its clock: four steps, then the answer with its totals", () => {
    const { s, tick } = store();
    const id = body(s.start({ text: "q", model: null, effort: null })).conversation.id;
    const kinds = () => body(s.get(id)).items.map((i) => i.kind);
    tick(FIRST_MS - 1);
    expect(kinds()).toEqual(["user"]);
    tick(1);
    expect(kinds()).toEqual(["user", "tool_call"]);
    tick(RESULT_MS);
    expect(kinds()).toEqual(["user", "tool_call", "tool_result"]);
    tick(STEP_GAP_MS * 3 + END_MS);
    const done = body(s.get(id));
    expect(done.items.map((i) => i.kind)).toEqual(["user", ...Array(4).fill(["tool_call", "tool_result"]).flat(), "answer"]);
    expect(done.items.map((i) => i.seq)).toEqual(done.items.map((_, k) => k + 1));
    expect(done.conversation.status).toBe("idle");
    const end = done.items.at(-1)!;
    expect(end).toMatchObject({ model: "claude-sonnet-5-5", effort: "medium", cost_usd: file.script.cost_usd, build_id: file.script.build_id });
    expect(replies(done.items)[0]!.steps).toHaveLength(4);
  });

  it("ends in the plain view asked for, after that view's steps", () => {
    for (const [reason, steps] of [["no_api_key", 0], ["monthly_budget", 0], ["run_budget", 2], ["refusal", 0], ["grounding_failed", 4]] as const) {
      const { s, tick } = store({ plain: reason });
      const id = body(s.start({ text: "q", model: null, effort: null })).conversation.id;
      tick(60_000);
      const items = body(s.get(id)).items;
      expect(items.filter((i) => i.kind === "tool_call")).toHaveLength(steps);
      const end = items.at(-1)!;
      expect(end.kind).toBe("plain");
      expect(end.plain?.reason).toBe(reason);
      expect(end.plain?.message.length).toBeGreaterThan(20);
    }
  });

  it("refuses a second message while a reply runs, and takes it after", () => {
    const { s, tick } = store();
    const id = body(s.start({ text: "q", model: null, effort: null })).conversation.id;
    expect(s.send(id, { text: "again", model: null, effort: null })).toMatchObject({ status: 409, error: "CONVERSATION_BUSY" });
    tick(timeline(4).at(-1)!.at);
    const res = body(s.send(id, { text: "again", model: "claude-haiku-5-5", effort: "low" }));
    expect(res.conversation).toMatchObject({ status: "working", model: "claude-haiku-5-5", effort: "low" });
    expect(new Set(res.items.map((i) => i.turn_id)).size).toBe(2);
  });

  it("checks a message as the API does", () => {
    const { s } = store();
    expect(s.start({ text: "  ", model: null, effort: null }).status).toBe(422);
    expect(s.start({ text: "x".repeat(file.options.max_message_chars + 1), model: null, effort: null }).status).toBe(422);
    expect(s.start({ text: "q", model: "gpt-9", effort: null }).status).toBe(422);
  });

  it("renames a chat; a delete needs the exact title, hides the chat and erases nothing", () => {
    const storage = memory();
    const { s } = store({ storage });
    const id = body(s.list()).conversations[1]!.id;
    expect(body(s.rename(id, { title: "Five years of margin" })).conversation.title).toBe("Five years of margin");
    expect(s.rename(id, { title: "" }).status).toBe(422);
    expect(s.remove(id, null).status).toBe(422);
    expect(s.remove(id, "How has Adobe's operating margin moved over five years?")).toMatchObject({ status: 409, error: "CONFIRMATION_REQUIRED" });
    expect(s.remove(id, "Five years of margin").status).toBe(204);
    expect(body(s.list()).conversations.map((c) => c.id)).not.toContain(id);
    expect(s.get(id)).toMatchObject({ status: 404, error: "UNKNOWN_CONVERSATION" });
    // Hidden, not erased (CHAT.md C7): the stored chat is still there, marked.
    const kept = JSON.parse(storage.m.get(STORE_KEY)!) as { chats: { summary: { id: string }; deletedAt: string | null }[] };
    expect(kept.chats.find((c) => c.summary.id === id)?.deletedAt).toBeTruthy();
  });

  it("keeps chats across a reload, and a reply carries on from where it was", () => {
    const storage = memory();
    const first = store({ storage });
    const id = body(first.s.start({ text: "q", model: null, effort: null })).conversation.id;
    first.tick(FIRST_MS + RESULT_MS);
    expect(body(first.s.get(id)).items).toHaveLength(3);
    const again = new MockNebula(file, { now: () => Date.parse("2026-12-11T15:01:00Z"), storage, newId: () => "x" + Math.random() });
    const c = body(again.get(id));
    expect(c.items.at(-1)!.kind).toBe("answer");
    expect(c.items.map((i) => i.seq)).toEqual(c.items.map((_, k) => k + 1));
  });

  it("starts empty under ?mock=empty, and says there is no key under ?plain=no_api_key", () => {
    expect(body(store({ empty: true }).s.list()).conversations).toEqual([]);
    expect(body(store({ plain: "no_api_key" }).s.options()).model_available).toBe(false);
    expect(body(store().s.options()).model_available).toBe(true);
  });
});
