// The lessons queue's words and actions (WT-67), and the mock routes that serve the engine's
// export: approve and retire move a lesson as the engine would; a retired lesson stays retired.

import { setupServer } from "msw/node";
import { afterAll, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { handlers } from "@/mocks/handlers";
import { resetLessons } from "@/mocks/lessons";
import mock from "../../../mocks/fund_lessons.json";
import { actionLabel, actionsFor, confirmWords, decisionHref, decisionWords, type Lesson, ledgerWords, reflectionWords, stateWords } from "./lessons";

const example = mock.example as unknown as { proposed: Lesson[] };
const server = setupServer(...handlers);
const API = "http://mock.test";

beforeAll(() => server.listen());
afterAll(() => server.close());
beforeEach(() => resetLessons());

async function call(method: string, path: string, body?: unknown) {
  const res = await fetch(`${API}${path}`, {
    method,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return { status: res.status, json: await res.json() };
}

describe("lesson words", () => {
  it("allows the actions the engine allows in each state", () => {
    expect(actionsFor("proposed")).toEqual(["approve", "retire"]);
    expect(actionsFor("active")).toEqual(["retire"]);
    expect(actionsFor("expired")).toEqual(["approve", "retire"]);
    expect(actionsFor("retired")).toEqual([]);
    expect(actionLabel("approve", "expired")).toBe("Approve again");
    expect(actionLabel("approve", "proposed")).toBe("Approve");
  });

  it("says an approval is advice for a set number of days, never a limit", () => {
    const w = confirmWords("approve", 90);
    expect(w.body).toContain("for 90 days");
    expect(w.body).toContain("never changes a limit");
    expect(confirmWords("approve", null).body).toContain("lessons.expiry_days");
    expect(confirmWords("retire", 90).body).toContain("can't be approved again");
  });

  it("names a lesson's state, and each cited decision", () => {
    const [proposed] = example.proposed;
    expect(stateWords(proposed!)).toMatch(/^Proposed .+, waiting for you$/);
    const active = { ...proposed!, status: "active", expires_on: "2027-03-03", days_left: 1 } as Lesson;
    expect(stateWords(active)).toBe("Active until 2027-03-03, 1 day left");
    const [first] = proposed!.decisions;
    expect(decisionWords(first!)).toMatch(/^ADBE · buy · /);
    expect(ledgerWords(first!)).toMatch(/^Ledger #\d+$/);
    expect(decisionHref(first!)).toBe(`/fund/room/${first!.debate_id}`);
    expect(reflectionWords(mock.example.last_reflection as never)).toContain("run by a person");
    expect(reflectionWords(null)).toBeNull();
  });
});

describe("mock lessons routes", () => {
  it("serves the example queue, approves, retires, and refuses a retired lesson", async () => {
    const queue = await call("GET", "/api/fund/lessons");
    expect(queue.status).toBe(200);
    const [proposed] = queue.json.proposed as Lesson[];
    expect(proposed!.status).toBe("proposed");

    const approved = await call("POST", `/api/fund/lessons/${proposed!.id}/approve`, { reason: "seen it" });
    expect(approved.status).toBe(200);
    expect(approved.json.proposed).toEqual([]);
    const now = (approved.json.active as Lesson[]).find((l) => l.id === proposed!.id)!;
    expect(now.status).toBe("active");
    expect(now.days_left).toBe(90);
    expect(now.events.at(-1)).toMatchObject({ kind: "approved", reason: "seen it" });

    const retired = await call("POST", `/api/fund/lessons/${proposed!.id}/retire`, {});
    expect((retired.json.past as Lesson[])[0]).toMatchObject({ id: proposed!.id, status: "retired" });
    const again = await call("POST", `/api/fund/lessons/${proposed!.id}/approve`, {});
    expect(again.status).toBe(409);
    expect(again.json.error).toBe("LESSON_REFUSED");
    expect((await call("POST", "/api/fund/lessons/nope/approve", {})).json.error).toBe("UNKNOWN_LESSON");
  });
});
