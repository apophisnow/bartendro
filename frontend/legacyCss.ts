import postcss, { type AtRule, type Plugin as PostcssPlugin, type Rule } from "postcss";
import presetEnv from "postcss-preset-env";
import type { Plugin } from "vite";

// A second stylesheet for browsers older than Tailwind v4's floor, which is
// the iPad on iOS 12 and nothing else anybody has asked about.
//
// Tailwind puts every rule inside @layer, and a browser that does not know
// @layer drops the whole block: not a slightly wrong page, an unstyled one.
// Lowering the one stylesheet for everybody was the alternative, and it would
// have reordered every modern screen's cascade by specificity hacks to fix a
// device that is the exception. So modern browsers keep exactly what Tailwind
// wrote, and the page picks between the two before anything paints.
//
// Nothing here is checked by the build. A new utility that iOS 12 cannot draw
// fails on the iPad and nowhere else -- look at it there.

const TARGET = "ios_saf 12";

// The same test Tailwind guards its own colours with. Anything that passes it
// is new enough for @layer, :where() and the `translate` property as well.
const MODERN = `CSS.supports("color", "color-mix(in lab, red, red)")`;

// Safari 12 has neither :where() nor :is(). preset-env expands :is() into
// plain selectors, so :where() goes through the same door; the specificity it
// gains is small next to the :not(#\#) ladder that flattening the layers adds.
const whereToIs: PostcssPlugin = {
  postcssPlugin: "legacy-where-to-is",
  Rule(rule) {
    if (rule.selector.includes(":where("))
      rule.selector = rule.selector.replace(/:where\(/g, ":is(");
  },
};

// `translate` and `rotate` as properties arrived in Safari 14.1; before that
// they are ignored, and every dialog centred with -translate-1/2 opens hanging
// off the bottom right of the screen. Fold them into one `transform`, and put
// the same offset into the enter/exit keyframes, whose own transform would
// otherwise replace it for the length of the animation.
const PLACE =
  "translate(var(--tw-translate-x, 0), var(--tw-translate-y, 0)) rotate(var(--legacy-rotate, 0deg))";

const transforms: PostcssPlugin = {
  postcssPlugin: "legacy-transforms",
  Declaration: {
    translate(decl) {
      decl.cloneBefore({ prop: "transform", value: PLACE });
      decl.remove();
    },
    rotate(decl) {
      decl.cloneBefore({ prop: "--legacy-rotate", value: decl.value });
      decl.cloneBefore({ prop: "transform", value: PLACE });
      decl.remove();
    },
    transform(decl) {
      const frames = decl.parent?.parent;
      if (frames?.type === "atrule" && (frames as AtRule).name === "keyframes") {
        if (!decl.value.startsWith(PLACE))
          decl.value = decl.value === "none" ? PLACE : `${PLACE} ${decl.value}`;
      }
    },
  },
};

// Flex `gap` is Safari 14.1 too, and there is nothing to lower it to: the
// same class means one thing on a flex box and another on a grid, which
// Safari 12 already spaces. What stands in for it is margin between the
// children of a .flex that has the gap class. A wrapping row cannot use
// margin *between* -- the first card on every line after the first would be
// indented -- so there every child carries it on its far side instead, and
// the line ends a gap wide. A fair trade for buttons that do not touch.
//
// One :not(#\#) fewer than the utilities, so a child's own margin class --
// the ml-auto that pushes something to the far side -- still wins.
const UTILITY = ":not(#\\#):not(#\\#):not(#\\#):not(#\\#)";
const BELOW_UTILITY = ":not(#\\#):not(#\\#):not(#\\#)";

function gapOf(rule: Rule): { row?: string; column?: string } {
  const out: { row?: string; column?: string } = {};
  rule.walkDecls((d) => {
    if (d.prop === "gap") {
      const [row, column = row] = postcss.list.space(d.value);
      out.row = row;
      out.column = column;
    } else if (d.prop === "row-gap") out.row = d.value;
    else if (d.prop === "column-gap") out.column = d.value;
  });
  return out;
}

const flexGap: PostcssPlugin = {
  postcssPlugin: "legacy-flex-gap",
  Rule(rule) {
    const { row, column } = gapOf(rule);
    if (!row && !column) return;
    // Only a single compound selector, where `.flex` can be stuck on the
    // front of it. Anything with a combinator is a variant reaching into
    // children, and guessing at those does more harm than leaving them.
    const own = rule.selectors
      .map((s) => (s.endsWith(UTILITY) ? s.slice(0, -UTILITY.length) : null))
      .filter((s): s is string => !!s && /^\.[^\s>+~]+$/.test(s));
    if (!own.length) return;
    const spaced = (flex: string, children: string, prop: string, value: string) =>
      rule.after(
        postcss
          .rule({
            selectors: own.flatMap((s) =>
              [".flex", ".inline-flex"].map((f) => `${f}${flex}${s}${BELOW_UTILITY} > ${children}`)
            ),
          })
          .append({ prop, value })
      );
    if (row) spaced(".flex-col", "* + *", "margin-top", row);
    if (column) spaced(":not(.flex-col):not(.flex-wrap)", "* + *", "margin-left", column);
    if (row) spaced(".flex-wrap:not(.flex-col)", "*", "margin-bottom", row);
    if (column) spaced(".flex-wrap:not(.flex-col)", "*", "margin-right", column);
  },
};

// `bg-foreground/[0.06]` is color-mix() against transparent, and Tailwind's
// fallback for a browser without color-mix() is the colour at full strength.
// For a theme token that is the wrong way round rather than slightly off: a
// six-percent wash of the text colour is a solid near-black bar in light mode,
// and the menu's section headers came out looking like dark mode.
//
// So every token that is a plain colour also gets its bare channels, and each
// of those mixes gets an rgba() of them just ahead of its @supports block --
// after Tailwind's fallback, before the real thing. A token that is already
// translucent (the dark theme's --input, --border) gets its channels taken
// away instead: rgba() of nothing is invalid, the property falls back to
// transparent, and a faint wash drawn as none is closer than one drawn solid.
const TRANSLUCENT = /^color-mix\(in oklab, ?var\((--[\w-]+)\) ([\d.]+)%, ?transparent\)$/;

function channels(value: string): string | null | undefined {
  const rgb = /^rgba?\((\d+), ?(\d+), ?(\d+)(?:, ?([^)]+))?\)$/.exec(value);
  if (rgb) {
    const [, r, g, b, a] = rgb;
    // --card is rgba(..., var(--card-alpha)): opaque unless the bar says not.
    return a === undefined || a.startsWith("var(") || Number(a) === 1 ? `${r}, ${g}, ${b}` : null;
  }
  const hex = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(value);
  if (hex) {
    const h = hex[1].length === 3 ? [...hex[1]].map((c) => c + c).join("") : hex[1];
    return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)).join(", ");
  }
  return undefined;
}

const translucent: PostcssPlugin = {
  postcssPlugin: "legacy-translucent",
  Once(root) {
    const known = new Set<string>();
    root.walkDecls(/^--/, (decl) => {
      const rgb = channels(decl.value);
      if (rgb === undefined) return;
      known.add(decl.prop);
      decl.cloneAfter({ prop: `${decl.prop}-rgb`, value: rgb ?? "initial" });
    });
    root.walkAtRules("supports", (at) => {
      if (!at.params.includes("color-mix")) return;
      at.walkDecls((decl) => {
        const mix = TRANSLUCENT.exec(decl.value);
        const rule = decl.parent;
        if (!mix || !known.has(mix[1]) || rule?.type !== "rule") return;
        const alpha = Number(mix[2]) / 100;
        at.before(
          postcss
            .rule({ selector: (rule as Rule).selector })
            .append({ prop: decl.prop, value: `rgba(var(${mix[1]}-rgb), ${alpha})` })
        );
      });
    });
  },
};

// Three passes rather than one list of plugins: preset-env flattens the layers
// on its way out, after every visitor has run, and flexGap needs to see the
// selectors that flattening produces.
export async function lowerCss(css: string): Promise<string> {
  const passes = [
    [whereToIs],
    [presetEnv({ browsers: TARGET, stage: 0, autoprefixer: { overrideBrowserslist: TARGET } })],
    [transforms, flexGap, translucent],
  ];
  for (const plugins of passes)
    css = (await postcss(plugins).process(css, { from: undefined })).css;
  return css;
}

export function legacyCss(): Plugin {
  return {
    name: "bartendro:legacy-css",
    apply: "build",
    enforce: "post",
    async generateBundle(_, bundle) {
      const html = bundle["index.html"];
      if (!html || html.type !== "asset") return;
      let page = String(html.source);
      for (const file of Object.values(bundle)) {
        if (file.type !== "asset" || !file.fileName.endsWith(".css")) continue;
        // Named by its own content, so a change to the lowering alone still
        // reaches an iPad that has the last one cached.
        const legacy = this.getFileName(
          this.emitFile({
            type: "asset",
            name: file.names[0]?.replace(/\.css$/, ".legacy.css"),
            source: await lowerCss(String(file.source)),
          })
        );
        const link = new RegExp(
          `<link rel="stylesheet"([^>]*) href="/${file.fileName.replace(/\./g, "\\.")}">`
        );
        page = page.replace(
          link,
          (_m, attrs: string) =>
            `<script>document.write('<link rel="stylesheet"${attrs} href="/' + ` +
            `(window.CSS && CSS.supports && ${MODERN} ? "${file.fileName}" : "${legacy}") + '">')</script>`
        );
      }
      html.source = page;
    },
  };
}
