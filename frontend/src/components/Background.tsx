import { useDisplayOptions } from "@/context/DisplayOptionsContext";

/**
 * The picture behind everything, if the bar has set one.
 *
 * Two layers rather than one, because the blur and the darkening cannot live
 * on the same element: `filter: blur()` samples outside the element's edges,
 * so a blurred image feathers to transparent at the screen edge and shows the
 * plain background in a band all the way round. Scaling the image layer up
 * past the viewport pushes that artefact off-screen, and the darkening sits
 * above it unblurred.
 *
 * Fixed and behind everything, so it stays put while the menu scrolls -- a
 * background that scrolls with eighty drink cards is a background nobody
 * wanted.
 *
 * z-0 with the content above it at z-10, rather than a negative z-index behind
 * an opaque wrapper. A negative-z child is painted above the page background
 * but below any in-flow element that paints one of its own, so the layout's
 * `bg-background` would have covered this completely.
 */
export default function Background() {
  const { options } = useDisplayOptions();
  const image = options.background_image;
  if (!image) return null;

  const blur = Math.max(0, Number(options.background_blur ?? 0));
  const darken = Math.min(100, Math.max(0, Number(options.background_darken ?? 0)));

  return (
    <div className="pointer-events-none fixed inset-0 z-0" aria-hidden>
      <div
        className="absolute inset-0 bg-cover bg-center"
        style={{
          backgroundImage: `url(${JSON.stringify(image)})`,
          filter: blur > 0 ? `blur(${blur}px)` : undefined,
          // Only when blurred: scaling an unblurred picture would crop it for
          // no reason.
          transform: blur > 0 ? `scale(${1 + blur / 40})` : undefined,
        }}
      />
      <div className="absolute inset-0 bg-black" style={{ opacity: darken / 100 }} />
    </div>
  );
}
