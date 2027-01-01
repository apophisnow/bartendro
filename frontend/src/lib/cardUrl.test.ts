import { expect, it } from "vitest";
import { cardUrl } from "./cardUrl";

it("keeps the source version on each WebP copy", () => {
  expect(cardUrl("/static/images/drinks/1107_light.png?v=abc123ef")).toEqual(
    "/static/images/cards/drinks/1107_light.webp?v=abc123ef"
  );
  expect(cardUrl("/static/images/ingredients/1_dark.jpg")).toEqual(
    "/static/images/cards/ingredients/1_dark.webp"
  );
});

it("leaves original photos, external URLs and placeholders alone", () => {
  for (const url of [
    "/static/images/drinks/1_light_original.jpg",
    "/images/drinks/default.svg",
    "https://example.org/static/images/drinks/1_light.jpg",
  ])
    expect(cardUrl(url)).toEqual(url);
});
