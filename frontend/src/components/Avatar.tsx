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
  className = "",
}: {
  name: string;
  photo?: string;
  size?: number;
  className?: string;
}) {
  const label = name?.trim() || "?";
  const style = { width: size, height: size };

  if (photo) {
    return (
      <img
        src={photo}
        alt={label}
        style={style}
        className={`shrink-0 rounded-full object-cover ${className}`}
      />
    );
  }

  return (
    <span
      aria-label={label}
      title={label}
      style={{ ...style, backgroundColor: `hsl(${hueFor(label)} 55% 45%)` }}
      className={`flex shrink-0 items-center justify-center rounded-full font-medium text-white select-none ${className}`}
    >
      <span style={{ fontSize: size * 0.45 }}>{initialFor(label)}</span>
    </span>
  );
}
