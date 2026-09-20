/**
 * One picture, or one per theme.
 *
 * A bottle shot cut out on white vanishes against a dark card, which is why
 * every picture in the place comes in two. A cut-out on *nothing* does not:
 * it reads on either card, and asking for it twice is asking somebody to
 * upload the same file to two boxes.
 *
 * Nothing is stored to say which kind a picture is. It does not need to be --
 * `themedImage` already falls back to whichever variant exists, so one picture
 * in one slot is already a picture shown in both themes. What the editor is
 * missing is a way to *say* that, and these are the two questions it has to
 * answer to draw it.
 */

export type Mode = "light" | "dark";

/**
 * Is this a picture that serves both themes?
 *
 * True for one picture, and for none at all -- a fresh row starts with a
 * single box, because one picture is what most things get.
 */
export function sharedPicture(light: string, dark: string): boolean {
  return !(light && dark);
}

/**
 * Which slot the single picture lives in.
 *
 * Light, unless the only one there is the dark one. That case arrives from a
 * row someone filled in the other order, or from deleting the light one of a
 * pair, and moving it would mean re-uploading it -- so the one box edits
 * whichever slot is actually holding the picture.
 */
export function soleMode(light: string, dark: string): Mode {
  return !light && dark ? "dark" : "light";
}
