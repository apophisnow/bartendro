import * as React from "react";

import { cn } from "@/lib/utils";

/**
 * What a field looks like here, in one place.
 *
 * Exported because not everything that should look like a field can be an
 * `<Input>`: a native `<select>` and a `<textarea>` want the same border, the
 * same height and the same focus ring, and cannot get them by rendering this
 * component. They were getting them by carrying a copy of the string instead
 * -- eleven copies, and the copies were the previous generation of it, with
 * `focus-visible:ring-1` where this has a three-pixel ring and without the
 * `md:text-sm` that stops a form being oversized on a laptop. So half the
 * fields on the machine focused differently from the other half, and nobody
 * chose that.
 *
 * Compose with `cn`, which is tailwind-merge: `cn(FIELD_CLASS, "w-24
 * text-right")` overrides the width and the alignment and keeps the rest.
 */
export const FIELD_CLASS = cn(
  "flex h-9 w-full min-w-0 rounded-md border border-input bg-transparent px-3 py-1 text-base shadow-xs transition-[color,box-shadow] outline-none",
  "file:inline-flex file:border-0 file:bg-transparent file:text-sm file:font-medium",
  "placeholder:text-muted-foreground selection:bg-primary selection:text-primary-foreground",
  "focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50",
  "disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-50",
  "aria-invalid:border-destructive aria-invalid:ring-destructive/20",
  "md:text-sm"
);

function Input({ className, type, ...props }: React.ComponentProps<"input">) {
  return <input type={type} data-slot="input" className={cn(FIELD_CLASS, className)} {...props} />;
}

export { Input };
