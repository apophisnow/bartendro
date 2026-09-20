/**
 * Placing a picture inside a frame.
 *
 * Every picture the machine stores is eventually drawn in a box somebody else
 * chose -- a square thumbnail, a square card, a round avatar -- and the box
 * has always decided what to keep. Cropping to fill is right for a photograph
 * and wrong for a cut-out on nothing: an egg with a transparent background
 * loses its ends to a square and reads as a smear.
 *
 * So the frame is made adjustable, and the zoom is allowed to go *below* the
 * point where the picture covers it. Standing a small thing in the middle of
 * an empty square is the whole of the cut-out case, and it is the same gesture
 * as pushing a face up out of a selfie.
 *
 * The arithmetic lives here rather than in the dialog because it is the part
 * that can be wrong in ways nobody sees until a picture is already saved, and
 * here it can be tested without a DOM, a pointer or an image.
 *
 * Coordinates: `offset` is where the picture's centre sits relative to the
 * frame's centre, in frame pixels, and `zoom` is frame pixels per picture
 * pixel. Both are what the dialog holds and what it hands back.
 */

export interface Size {
  width: number;
  height: number;
}

export interface Point {
  x: number;
  y: number;
}

export interface Rect extends Point, Size {}

/** How far out the zoom goes: a quarter of the size that fits. */
export const MIN_OF_FIT = 0.25;
/** And how far in, past the size that covers the frame. */
export const MAX_OF_FILL = 4;

/**
 * The largest edge a crop is written at.
 *
 * The same number the server shrinks to (`MAX_EDGE` in `images.py`), because
 * anything larger is re-encoded away on arrival and only costs the upload.
 */
export const MAX_OUTPUT_EDGE = 800;

/** A picture with no size yet -- still loading, or broken -- scales by one. */
function usable(natural: Size): boolean {
  return natural.width > 0 && natural.height > 0;
}

/** The zoom at which the whole picture sits inside the frame. */
export function fitScale(frame: Size, natural: Size): number {
  if (!usable(natural)) return 1;
  return Math.min(frame.width / natural.width, frame.height / natural.height);
}

/** The zoom at which the picture covers the frame with nothing left over. */
export function fillScale(frame: Size, natural: Size): number {
  if (!usable(natural)) return 1;
  return Math.max(frame.width / natural.width, frame.height / natural.height);
}

/** The ends of the zoom slider, in the same units as `zoom`. */
export function zoomRange(frame: Size, natural: Size): { min: number; max: number } {
  return {
    min: fitScale(frame, natural) * MIN_OF_FIT,
    max: fillScale(frame, natural) * MAX_OF_FILL,
  };
}

/**
 * Hold the picture against the frame.
 *
 * One rule covers both directions, which is why it is subtraction rather than
 * a branch: a picture larger than the frame may not be dragged far enough to
 * show a gap, and a picture smaller than it may not be dragged out of it. The
 * limit is half the difference either way.
 */
export function clampOffset(offset: Point, frame: Size, natural: Size, zoom: number): Point {
  const limitX = Math.abs(frame.width - natural.width * zoom) / 2;
  const limitY = Math.abs(frame.height - natural.height * zoom) / 2;
  return {
    x: Math.max(-limitX, Math.min(limitX, offset.x)),
    y: Math.max(-limitY, Math.min(limitY, offset.y)),
  };
}

/**
 * What the frame is showing, in the picture's own coordinates.
 *
 * It may well fall outside the picture, and that is not an error: zoomed out,
 * the frame holds the picture and some empty space around it. `drawImage`
 * clips the source rectangle to the image and scales the destination to match,
 * so the space arrives as transparency -- which is the point of allowing it.
 */
export function sourceRect(frame: Size, natural: Size, zoom: number, offset: Point): Rect {
  const width = frame.width / zoom;
  const height = frame.height / zoom;
  return {
    x: natural.width / 2 - offset.x / zoom - width / 2,
    y: natural.height / 2 - offset.y / zoom - height / 2,
    width,
    height,
  };
}

/**
 * The size to write the crop at: its own, down to a ceiling.
 *
 * Never larger than the frame is asking for, so zooming in keeps the pixels it
 * still has rather than stretching them, and never larger than the server will
 * keep.
 */
export function outputSize(rect: Size, max: number = MAX_OUTPUT_EDGE): Size {
  const longest = Math.max(rect.width, rect.height);
  const scale = longest > max ? max / longest : 1;
  return {
    width: Math.max(1, Math.round(rect.width * scale)),
    height: Math.max(1, Math.round(rect.height * scale)),
  };
}

/**
 * Is any of this see-through?
 *
 * Which decides the file type, and it has to be asked of the pixels rather
 * than of the picture that came in. A canvas is always RGBA, so a photograph
 * drawn on one and saved as PNG would be stored as a PNG -- ten times the size
 * of the JPEG it arrived as, for a picture with nothing to preserve. Asked the
 * other way round it is also wrong: a JPEG cropped with room to spare has
 * transparency it did not arrive with.
 */
export function hasAlpha(pixels: ArrayLike<number>): boolean {
  for (let i = 3; i < pixels.length; i += 4) {
    if (pixels[i] < 255) return true;
  }
  return false;
}
