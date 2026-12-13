import { describe, expect, it } from "vitest";
import { projectDistance, rubberband, shouldDismiss } from "@/lib/motion/fling";

describe("projectDistance", () => {
  it("is zero at rest and keeps the velocity's sign", () => {
    expect(projectDistance(0)).toBe(0);
    expect(projectDistance(-500)).toBeLessThan(0);
  });

  it("decays like a flicked scroll view: 1000 px/s comes to rest about 499 px on", () => {
    expect(projectDistance(1000)).toBeCloseTo(499, 0);
  });
});

describe("shouldDismiss", () => {
  const size = 760;

  it("a long slow drag past half closes; one short of half stays", () => {
    expect(shouldDismiss(400, 0, size)).toBe(true);
    expect(shouldDismiss(300, 0, size)).toBe(false);
  });

  it("a short fast flick closes", () => {
    expect(shouldDismiss(40, 900, size)).toBe(true);
  });

  it("a drag that is thrown back up stays open", () => {
    expect(shouldDismiss(350, -600, size)).toBe(false);
  });

  it("never closes a sheet with no size", () => {
    expect(shouldDismiss(100, 2000, 0)).toBe(false);
  });
});

describe("rubberband", () => {
  it("follows less the further it goes, and never past the constant's share of the size", () => {
    const a = rubberband(50, 800);
    const b = rubberband(400, 800);
    expect(a).toBeGreaterThan(0);
    expect(b / 400).toBeLessThan(a / 50);
    expect(rubberband(1e6, 800)).toBeLessThan(800);
    expect(rubberband(-50, 800)).toBeCloseTo(-a);
  });
});
