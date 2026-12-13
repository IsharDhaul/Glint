import { describe, expect, it } from "vitest";
import { lastCompanyStore, parseLastCompany } from "./lastCompany";

describe("the company last opened", () => {
  it("reads what was stored", () => {
    expect(parseLastCompany('{"ticker":"ADBE","name":"Adobe","at":"2026-12-13T10:00:00Z"}')).toEqual({ ticker: "ADBE", name: "Adobe", at: "2026-12-13T10:00:00Z" });
  });

  it("is nothing when storage holds nothing, broken JSON or the wrong shape", () => {
    for (const raw of [null, "", "{", "[]", "42", '{"ticker":"","name":"x","at":"y"}', '{"ticker":"ADBE"}', '{"ticker":1,"name":"x","at":"y"}']) expect(parseLastCompany(raw)).toBeNull();
  });

  it("is nothing on the server", () => {
    expect(lastCompanyStore.server()).toBeNull();
    expect(lastCompanyStore.get()).toBeNull(); // no window in this test
  });
});
