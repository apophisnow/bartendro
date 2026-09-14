import { themedImage } from "@/formula";
import { useTheme } from "@/context/ThemeContext";

/** Anything with a name and a picture per theme -- a drink or an ingredient. */
export interface Pictured {
  name: string;
  image_light: string;
  image_dark: string;
}

/**
 * A small picture for a list row.
 *
 * Falls back to the first letter of the name rather than a generic placeholder
 * icon: most rows will never have a photo, and a column of identical grey
 * icons is harder to scan than a column of letters.
 */
export default function Thumb({ item, size = 40 }: { item: Pictured; size?: number }) {
  // `resolved` is the actual light/dark in effect; `theme` may be "system".
  const { resolved: theme } = useTheme();
  const src = themedImage(item.image_light, item.image_dark, theme);

  if (!src) {
    return (
      <span
        aria-hidden="true"
        className="flex shrink-0 items-center justify-center rounded-md bg-muted font-medium text-muted-foreground"
        style={{ width: size, height: size, fontSize: size * 0.4 }}
      >
        {item.name.trim().charAt(0).toUpperCase() || "?"}
      </span>
    );
  }

  return (
    <img
      src={src}
      alt=""
      // Decorative: the name is always right next to it, so announcing the
      // picture as well would just read the same thing twice.
      aria-hidden="true"
      loading="lazy"
      className="shrink-0 rounded-md object-cover"
      style={{ width: size, height: size }}
    />
  );
}
