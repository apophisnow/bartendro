import { useEffect, useRef, useState, type ReactNode } from "react";
import { toast } from "sonner";
import { Maximize2, Minimize2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Slider } from "@/components/ui/slider";
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import {
  clampOffset,
  fillScale,
  fitScale,
  hasAlpha,
  outputSize,
  sourceRect,
  zoomRange,
  type Point,
  type Size,
} from "@/lib/crop";

/**
 * How wide the frame is drawn.
 *
 * A number rather than a measurement, because every figure in `lib/crop` is in
 * frame pixels and a frame that has to be measured is a frame that is zero on
 * the first render -- which would put the picture at an infinite zoom before
 * anybody had touched it. The dialog is at most 320 wide with 16 of padding
 * either side, so this is as large as it can be on the narrowest phone.
 */
const FRAME_WIDTH = 272;

/** A nudge from the arrow keys, in frame pixels. */
const NUDGE = 8;

interface Props {
  /** An object URL for a picked file, or an address on this machine. */
  src: string;
  /** What to call the file that comes out; the extension is replaced. */
  name?: string;
  /** Width over height of the box this picture will be drawn in. */
  aspect?: number;
  /** Mask the frame to a circle, for anything drawn as an avatar. */
  round?: boolean;
  title?: string;
  /** What is said in the frame before there is anything in it. */
  empty?: string;
  /**
   * Everything else that can be done to this picture -- replacing it,
   * removing it -- shown under the zoom.
   *
   * Here rather than behind the dialog because the picture is the thing being
   * worked on, and a screen where it is edited in one place and replaced in
   * another is two places to look for one job.
   */
  tools?: ReactNode;
  onCancel: () => void;
  onDone: (file: File) => void | Promise<void>;
}

/**
 * Choose what a picture keeps before it is stored.
 *
 * The frame is the box the picture will end up in -- the square of a card, the
 * circle of an avatar -- and what is inside it at the end is what is written.
 * Nothing is remembered but the result: the machine stores one picture per
 * slot and the crop is baked into it, which is what lets every screen go on
 * drawing an ordinary image with no idea this happened.
 *
 * The zoom reaches below the size that fits, which is the part that is not
 * decoration. A cut-out on a transparent background -- an egg, a cherry, a
 * bottle somebody has masked -- is the wrong shape for every frame it will be
 * drawn in, and standing it in the middle of an empty square is the only way
 * to keep all of it. The space around it stays transparent, so the picture
 * arrives already the shape the row wanted.
 */
export default function ImageCropper({
  src,
  name = "picture",
  aspect = 1,
  round = false,
  title = "Position the picture",
  empty = "Nothing here yet",
  tools,
  onCancel,
  onDone,
}: Props) {
  const image = useRef<HTMLImageElement>(null);
  const frameEl = useRef<HTMLDivElement>(null);
  const drag = useRef<{ from: Point; was: Point } | null>(null);

  const [natural, setNatural] = useState<Size>({ width: 0, height: 0 });
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState<Point>({ x: 0, y: 0 });
  const [busy, setBusy] = useState(false);

  const frame: Size = { width: FRAME_WIDTH, height: Math.round(FRAME_WIDTH / aspect) };
  const range = zoomRange(frame, natural);
  const ready = natural.width > 0;

  // Both presets re-centre. Having zoomed out to look at the whole thing, the
  // useful next move is almost always to start again from the middle.
  const fit = () => {
    setZoom(fitScale(frame, natural));
    setOffset({ x: 0, y: 0 });
  };

  const fill = () => {
    setZoom(fillScale(frame, natural));
    setOffset({ x: 0, y: 0 });
  };

  const zoomTo = (next: number) => {
    const held = Math.max(range.min, Math.min(range.max, next));
    setZoom(held);
    // Zooming out can leave the picture further from the middle than it is now
    // allowed to be, so the offset is re-held against the new size rather than
    // only when it is dragged.
    setOffset((was) => clampOffset(was, frame, natural, held));
  };

  // The wheel handler is registered once and reads the current figures from
  // here, rather than being torn down and rebuilt on every zoom.
  const latest = useRef({ zoom, offset, frame, natural, range });
  useEffect(() => {
    latest.current = { zoom, offset, frame, natural, range };
  });

  // Native, and not React's onWheel, because React registers wheel passively
  // at the root: a passive handler cannot stop the page scrolling out from
  // under the frame while somebody is zooming in it.
  useEffect(() => {
    const el = frameEl.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      const now = latest.current;
      if (now.natural.width === 0) return;
      e.preventDefault();
      const next = Math.max(
        now.range.min,
        Math.min(now.range.max, now.zoom * (e.deltaY < 0 ? 1.08 : 1 / 1.08))
      );
      setZoom(next);
      setOffset(clampOffset(now.offset, now.frame, now.natural, next));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, []);

  // A replacement is a different shape, and framing it against the last one's
  // figures would put it at the wrong zoom for as long as it took to arrive.
  useEffect(() => {
    setNatural({ width: 0, height: 0 });
    setOffset({ x: 0, y: 0 });
  }, [src]);

  const loaded = (e: React.SyntheticEvent<HTMLImageElement>) => {
    const img = e.currentTarget;
    const size = { width: img.naturalWidth, height: img.naturalHeight };
    setNatural(size);
    // Filling is what every frame in the place does today, so the dialog opens
    // showing what would have been stored had it not been here.
    setZoom(fillScale(frame, size));
    setOffset({ x: 0, y: 0 });
  };

  const save = async () => {
    const img = image.current;
    if (!img || !ready) return;
    setBusy(true);
    try {
      const rect = sourceRect(frame, natural, zoom, offset);
      const out = outputSize(rect);
      const canvas = document.createElement("canvas");
      canvas.width = out.width;
      canvas.height = out.height;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("This browser cannot cut out a picture");
      ctx.drawImage(img, rect.x, rect.y, rect.width, rect.height, 0, 0, out.width, out.height);

      const png = hasAlpha(ctx.getImageData(0, 0, out.width, out.height).data);
      const blob = await new Promise<Blob | null>((resolve) =>
        canvas.toBlob(resolve, png ? "image/png" : "image/jpeg", 0.92)
      );
      if (!blob) throw new Error("This browser cannot cut out a picture");

      const stem = name.replace(/\.[^./\\]+$/, "") || "picture";
      await onDone(new File([blob], `${stem}.${png ? "png" : "jpg"}`, { type: blob.type }));
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const startDrag = (e: React.PointerEvent) => {
    if (!ready) return;
    drag.current = { from: { x: e.clientX, y: e.clientY }, was: offset };
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const moveDrag = (e: React.PointerEvent) => {
    const held = drag.current;
    if (!held) return;
    const moved = {
      x: held.was.x + (e.clientX - held.from.x),
      y: held.was.y + (e.clientY - held.from.y),
    };
    setOffset(clampOffset(moved, frame, natural, zoom));
  };

  const endDrag = () => {
    drag.current = null;
  };

  const nudge = (e: React.KeyboardEvent) => {
    const by: Record<string, Point> = {
      ArrowLeft: { x: -NUDGE, y: 0 },
      ArrowRight: { x: NUDGE, y: 0 },
      ArrowUp: { x: 0, y: -NUDGE },
      ArrowDown: { x: 0, y: NUDGE },
    };
    const step = by[e.key];
    if (!step) return;
    e.preventDefault();
    setOffset((was) => clampOffset({ x: was.x + step.x, y: was.y + step.y }, frame, natural, zoom));
  };

  return (
    <AlertDialog open onOpenChange={(open) => !open && onCancel()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{title}</AlertDialogTitle>
        </AlertDialogHeader>

        <div
          ref={frameEl}
          tabIndex={0}
          aria-label="Drag to move the picture, arrow keys to nudge it"
          onPointerDown={startDrag}
          onPointerMove={moveDrag}
          onPointerUp={endDrag}
          onPointerCancel={endDrag}
          onKeyDown={nudge}
          // Chequered, because the space around a cut-out is the thing being
          // decided and an empty square of card colour looks like white.
          className={`relative mx-auto touch-none overflow-hidden ring-1 ring-foreground/15 select-none focus-visible:ring-2 focus-visible:ring-ring ${
            round ? "rounded-full" : "rounded-md"
          }`}
          style={{
            width: frame.width,
            height: frame.height,
            cursor: !src ? "default" : ready ? "grab" : "progress",
            backgroundImage:
              "repeating-conic-gradient(color-mix(in oklab, var(--muted) 70%, transparent) 0% 25%, transparent 0% 50%)",
            backgroundSize: "16px 16px",
          }}
        >
          {src ? (
            <img
              ref={image}
              src={src}
              alt=""
              draggable={false}
              onLoad={loaded}
              className="absolute top-1/2 left-1/2"
              style={{
                width: natural.width * zoom,
                height: natural.height * zoom,
                // The picture's centre, placed against the frame's centre,
                // which is exactly what `offset` means in lib/crop.
                transform: `translate(-50%, -50%) translate(${offset.x}px, ${offset.y}px)`,
                maxWidth: "none",
              }}
            />
          ) : (
            <span className="absolute inset-0 flex items-center justify-center px-4 text-center text-xs text-muted-foreground">
              {empty}
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant="ghost"
            disabled={!ready}
            onClick={fit}
            aria-label="Show all of it"
            title="Show all of it"
          >
            <Minimize2 className="h-3.5 w-3.5" />
          </Button>
          <Slider
            value={[zoom]}
            min={range.min}
            max={range.max}
            step={(range.max - range.min) / 200}
            disabled={!ready}
            aria-label="Zoom"
            onValueChange={(v) => zoomTo(Array.isArray(v) ? v[0] : v)}
            className="flex-1"
          />
          <Button
            size="sm"
            variant="ghost"
            disabled={!ready}
            onClick={fill}
            aria-label="Fill the frame"
            title="Fill the frame"
          >
            <Maximize2 className="h-3.5 w-3.5" />
          </Button>
        </div>

        {tools}

        <AlertDialogFooter>
          <Button variant="outline" size="sm" disabled={busy} onClick={onCancel}>
            Cancel
          </Button>
          <Button size="sm" disabled={busy || !ready} onClick={() => void save()}>
            {busy ? "Saving…" : "Save"}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
