import { expect, test } from "vitest";
import { normalizeQuery, referenceFor } from "./collection";

test("aliases and accent-insensitive search", () => {
  expect(normalizeQuery("Piña Colada")).toBe("pina colada");
  expect(referenceFor({ name: "Cape Codder" })?.aliases).toContain("Vodka Cranberry");
  expect(referenceFor({ name: "Negroni" })?.rank).toBe(1);
  expect(referenceFor({ name: "My own creation" })).toBeUndefined();
});
