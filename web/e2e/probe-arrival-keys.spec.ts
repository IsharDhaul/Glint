import { expect, test } from "@playwright/test";

// DIAGNOSTIC, not to merge: the reduced-motion arrival, 20 times, logging where every key landed,
// every view transition's phases, the bars coming and going, and every value put in a box by code
// (with who put it), so CI's slow runner shows where the keys the arrival test loses go (it loses
// some in the middle there, never on a Mac).
test.use({ channel: "chromium", reducedMotion: "reduce" });
test.describe.configure({ retries: 0 });
const FORTY = "What protects Adobe's margin over time??";

const LOG = () => {
  const w = window as unknown as { __keys: string[] };
  w.__keys = [];
  const t = () => performance.now().toFixed(1);
  const where = () => {
    const a = document.activeElement;
    return a ? `${a.tagName}${a.id ? "#" + a.id : ""}` : "none";
  };
  document.addEventListener("keydown", (e) => w.__keys.push(`${t()} down ${JSON.stringify(e.key)} @${where()} ${location.pathname}`), true);
  for (const type of ["input", "focusin", "focusout"])
    document.addEventListener(
      type,
      (e) => {
        const el = e.target as HTMLTextAreaElement;
        const what = type === "input" ? ` ${(e as InputEvent).inputType}` : "";
        w.__keys.push(`${t()} ${type}${what} @${el.id || el.tagName} value=${JSON.stringify(el.value ?? "")}`);
      },
      true,
    );
  // A value code puts in a box (not typed), with who put it.
  const desc = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!;
  Object.defineProperty(HTMLTextAreaElement.prototype, "value", {
    ...desc,
    set(this: HTMLTextAreaElement, v: string) {
      const before = desc.get!.call(this) as string;
      if (v !== before) {
        const stack = (new Error().stack ?? "").split("\n").slice(2, 8).join("\n      ");
        w.__keys.push(`${t()} SET @${this.id} ${JSON.stringify(before)} -> ${JSON.stringify(v)}\n      ${stack}`);
      }
      desc.set!.call(this, v);
    },
  });
  const start = Document.prototype.startViewTransition;
  if (start)
    Document.prototype.startViewTransition = function (this: Document, ...args: Parameters<Document["startViewTransition"]>) {
      w.__keys.push(`${t()} VT start`);
      const vt = start.apply(this, args);
      vt.updateCallbackDone.then(
        () => w.__keys.push(`${t()} VT updated`),
        (e: unknown) => w.__keys.push(`${t()} VT update failed ${String(e)}`),
      );
      vt.ready.then(
        () => w.__keys.push(`${t()} VT ready`),
        (e: unknown) => w.__keys.push(`${t()} VT ready failed ${String(e)}`),
      );
      vt.finished.then(() => w.__keys.push(`${t()} VT finished`));
      return vt;
    };
  new MutationObserver((ms) => {
    for (const m of ms) {
      const groups: [string, NodeList][] = [
        ["added", m.addedNodes],
        ["removed", m.removedNodes],
      ];
      for (const [kind, nodes] of groups)
        for (const n of nodes) {
          if (!(n instanceof Element)) continue;
          const boxes = n.tagName === "TEXTAREA" ? [n] : [...n.querySelectorAll("textarea")];
          if (boxes.length) w.__keys.push(`${t()} ${kind} ${n.tagName} with ${boxes.map((x) => "#" + x.id).join(",")}`);
        }
    }
  }).observe(document, { childList: true, subtree: true });
};

for (let i = 1; i <= 20; i++)
  test(`diagnostic ${i}: the reduced-motion arrival keeps every key`, async ({ page }) => {
    await page.addInitScript(LOG);
    await page.goto("/?mock=ok");
    await page.waitForLoadState("networkidle");
    await page.locator("#ask").focus();
    await page.keyboard.type(FORTY);
    await expect(page).toHaveURL(/\/nebula$/, { timeout: 20_000 });
    await page.waitForTimeout(1000);
    const value = await page.locator("#nebula-composer").inputValue();
    if (value !== FORTY) {
      const log = await page.evaluate(() => (window as unknown as { __keys: string[] }).__keys);
      console.log(`LOST ${JSON.stringify(value)}\n${log.join("\n")}`);
    }
    expect(value).toBe(FORTY);
  });
