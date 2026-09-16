import { hueFor, initialFor } from "@/lib/avatar";

/**
 * Somebody's face, or the next best thing.
 *
 * Most people have no photo -- staff and admins are made on the people page
 * and never sit in front of the tablet camera, and a guest may decline -- so
 * the fallback is not an afterthought, it is the common case. Their initial on
 * a coloured ground, with the colour derived from the name so the same person
 * is the same colour every time and two people at the bar are usually two
 * different ones.
 */

export default function Avatar({
  name,
  photo,
  size = 32,
  fill = false,
  className = "",
}: {
  name: string;
  photo?: string;
  size?: number;
  /**
   * Let the surrounding layout decide how big it is.
   *
   * A row three lines tall wants a face three lines tall, and that height is
   * not a number this component can be told -- it is whatever the text beside
   * it came out as. Sized in pixels otherwise, which is every other caller.
   */
  fill?: boolean;
  className?: string;
}) {
  const label = name?.trim() || "?";
  const style = fill ? undefined : { width: size, height: size };
  const shape = fill ? "h-full w-auto aspect-square" : "";

  if (photo) {
    return (
      <img
        src={photo}
        alt={label}
        style={style}
        className={`shrink-0 rounded-full object-cover ${shape} ${className}`}
      />
    );
  }

  return (
    <span
      aria-label={label}
      title={label}
      style={{ ...style, backgroundColor: `hsl(${hueFor(label)} 55% 45%)` }}
      className={`flex shrink-0 items-center justify-center rounded-full font-medium text-white select-none ${shape} ${className}`}
    >
      <span
        className={fill ? "text-base" : undefined}
        style={fill ? undefined : { fontSize: size * 0.45 }}
      >
        {initialFor(label)}
      </span>
    </span>
  );
}
