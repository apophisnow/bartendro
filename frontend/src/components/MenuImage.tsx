import { cardUrl } from "@/lib/cardUrl";
import type { ComponentProps } from "react";

export default function MenuImage({
  src,
  onError,
  ...props
}: ComponentProps<"img"> & { src: string }) {
  const card = cardUrl(src);
  return (
    <img
      {...props}
      loading="lazy"
      decoding="async"
      src={card}
      onError={(event) => {
        const img = event.currentTarget;
        if (card !== src && img.getAttribute("src") === card) img.src = src;
        else onError?.(event);
      }}
    />
  );
}
