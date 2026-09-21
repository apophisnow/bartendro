import { describe, it, expect } from "vitest";
import { isTyping, shouldReload, type UpdateState } from "./appUpdate";

const state = (over: Partial<UpdateState> = {}): UpdateState => ({
  started: "aaaaaaaa",
  current: "aaaaaaaa",
  busy: false,
  typing: false,
  settled: true,
  ...over,
});

describe("whether a screen is a version behind", () => {
  it("reloads when the machine is serving something else", () => {
    expect(shouldReload(state({ current: "bbbbbbbb" }))).toBe(true);
  });

  it("sits still while the build has not changed", () => {
    expect(shouldReload(state())).toBe(false);
  });

  it("does nothing where the machine has no opinion", () => {
    // A development server is not serving a built app, and vite replaces
    // modules in place: a page reloading itself there would fight the thing
    // that already works.
    expect(shouldReload(state({ current: "" }))).toBe(false);
  });

  it("treats the first answer as the baseline, not a reason to reload", () => {
    // "" started means this page has not seen a build yet. Reloading on the
    // first status would be a loop on every screen in the building.
    expect(shouldReload(state({ started: "", current: "bbbbbbbb" }))).toBe(false);
  });

  it("waits while the machine is pouring", () => {
    // The pour survives a reload; the person watching cannot tell that, and
    // the modal that would have said "here is your drink" goes with the page.
    expect(shouldReload(state({ current: "bbbbbbbb", busy: true }))).toBe(false);
  });

  it("waits while somebody is typing", () => {
    // A half-written recipe is somebody's work. Running old code for another
    // minute is the cheaper of the two.
    expect(shouldReload(state({ current: "bbbbbbbb", typing: true }))).toBe(false);
  });

  it("waits for a new build to hold still", () => {
    // A deploy is an rsync: for a moment the machine serves a shell naming a
    // bundle that has not landed. Reloading into that is a blank tablet.
    expect(shouldReload(state({ current: "bbbbbbbb", settled: false }))).toBe(false);
  });

  it("goes ahead once they stop", () => {
    // Postponed, not cancelled: the next poll asks again.
    expect(shouldReload(state({ current: "bbbbbbbb", typing: true, busy: true }))).toBe(false);
    expect(shouldReload(state({ current: "bbbbbbbb" }))).toBe(true);
  });
});

describe("whether somebody is typing", () => {
  const el = (tagName: string, isContentEditable = false) => ({ tagName, isContentEditable });

  it("is true for the things you type into", () => {
    expect(isTyping(el("INPUT"))).toBe(true);
    expect(isTyping(el("TEXTAREA"))).toBe(true);
    expect(isTyping(el("SELECT"))).toBe(true);
  });

  it("is true for something made editable in place", () => {
    expect(isTyping(el("DIV", true))).toBe(true);
  });

  it("is false for the body, which is where focus usually is", () => {
    expect(isTyping(el("BODY"))).toBe(false);
    expect(isTyping(el("BUTTON"))).toBe(false);
    expect(isTyping(null)).toBe(false);
  });
});
