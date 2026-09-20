import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Sun, Moon, Upload, Trash2, Link2 } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import ImageCropper from "@/components/ImageCropper";
import { originalImage } from "@/api";

type Mode = "light" | "dark";

interface Props {
  /** Blank until the row has been saved and has an id to attach a file to. */
  disabled?: boolean;
  light: string;
  dark: string;
  /** `original` travels only when the picture is a newly chosen file. */
  onUpload: (file: File, mode: Mode, original?: File) => Promise<{ url: string }>;
  /** Fetch the picture from a web address instead of uploading a file. */
  onFromUrl?: (url: string, mode: Mode) => Promise<{ url: string }>;
  onRemove: (mode: Mode) => Promise<unknown>;
  onChange: (mode: Mode, url: string) => void;
}

/**
 * Two pictures, one per theme.
 *
 * A bottle shot cut out on white vanishes against a dark card, so each row can
 * carry a variant for each theme. Neither is required -- whichever exists is
 * used in both themes when its counterpart is missing.
 *
 * Each is shown and nothing else: the picture is the button, and replacing it,
 * fetching one from the web, moving it in its frame and throwing it away all
 * happen in the dialog it opens.
 */
export default function ImagePicker({
  disabled,
  light,
  dark,
  onUpload,
  onFromUrl,
  onRemove,
  onChange,
}: Props) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <Slot
        mode="light"
        url={light}
        disabled={disabled}
        onUpload={onUpload}
        onFromUrl={onFromUrl}
        onRemove={onRemove}
        onChange={onChange}
      />
      <Slot
        mode="dark"
        url={dark}
        disabled={disabled}
        onUpload={onUpload}
        onFromUrl={onFromUrl}
        onRemove={onRemove}
        onChange={onChange}
      />
    </div>
  );
}

type SlotProps = Pick<Props, "disabled" | "onUpload" | "onFromUrl" | "onRemove" | "onChange"> & {
  mode: Mode;
  url: string;
};

function Slot({ mode, url, disabled, onUpload, onFromUrl, onRemove, onChange }: SlotProps) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [showUrl, setShowUrl] = useState(false);
  const [urlValue, setUrlValue] = useState("");
  /**
   * What the open frame is showing.
   *
   * `held` marks an object URL, which has to be let go of. `file` is the
   * picture as it was chosen, which travels with the crop so the machine can
   * keep it; `was` marks a frame opened on a picture already stored, where the
   * machine has the original already and must not be sent a crop as one.
   */
  const [source, setSource] = useState<{
    src: string;
    name: string;
    held: boolean;
    file?: File;
    was?: "original" | "stored";
  } | null>(null);
  const open = source !== null;

  // A picked file is read through an object URL, which is a reference into
  // this document and has to be let go of or the file stays in memory for as
  // long as the page is open. Cleaning up as the source changes covers
  // replacing a picture as well as closing the dialog on it.
  useEffect(() => {
    if (!source?.held) return;
    const held = source.src;
    return () => URL.revokeObjectURL(held);
  }, [source]);

  const close = () => {
    setSource(null);
    setShowUrl(false);
    setUrlValue("");
  };

  const store = async (file: File) => {
    setBusy(true);
    try {
      const { url: next } = await onUpload(file, mode, source?.file);
      onChange(mode, next);
      close();
      toast.success(`${mode === "dark" ? "Dark" : "Light"} picture saved`);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  // Fetched first and positioned second, because the machine does the
  // downloading -- the browser never sees the address and could not read the
  // pixels off another site's server if it tried. So the picture is stored as
  // it arrives and the frame takes up the stored copy; leaving without saving
  // keeps what was fetched.
  const fetchFromUrl = async () => {
    if (!onFromUrl || !urlValue.trim()) return;
    setBusy(true);
    try {
      const { url: next } = await onFromUrl(urlValue.trim(), mode);
      onChange(mode, next);
      setUrlValue("");
      setShowUrl(false);
      // Stored as both, so what the frame takes up is the original.
      setSource({ src: next, name: "picture", held: false, was: "original" });
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const pick = (file?: File) => {
    if (input.current) input.current.value = "";
    if (!file) return;
    setSource({ src: URL.createObjectURL(file), name: file.name, held: true, file });
  };

  /**
   * Open the frame on the picture it was cut from, where the machine kept one.
   *
   * Cropping is subtraction, so framing a crop again could only ever take more
   * away -- three adjustments and a bottle is a label. Anything stored before
   * originals were kept has none, and is framed as it is.
   */
  const adjust = async () => {
    if (!url) return setSource({ src: "", name: "picture", held: false });
    setBusy(true);
    try {
      const original = await originalImage(url).catch(() => "");
      setSource({
        src: original || url,
        name: "picture",
        held: false,
        was: original ? "original" : "stored",
      });
    } finally {
      setBusy(false);
    }
  };

  const clear = async () => {
    setBusy(true);
    try {
      await onRemove(mode);
      onChange(mode, "");
      close();
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const Icon = mode === "dark" ? Moon : Sun;
  const which = mode === "dark" ? "Dark" : "Light";

  return (
    <div className="space-y-2">
      <Label className="flex items-center gap-1.5 text-xs">
        <Icon className="h-3.5 w-3.5" />
        {mode === "dark" ? "Dark mode" : "Light mode"}
      </Label>

      {/* The picture is the control. What was here was a preview with a row of
          buttons under it and a third row for the address box -- three lines of
          furniture per slot, six on a card with two, for jobs nobody does twice
          a night. Everything they did is in the dialog the picture opens. */}
      <button
        type="button"
        disabled={disabled || busy}
        onClick={() => void adjust()}
        aria-label={url ? `${which} picture — change it` : `Add the ${mode} picture`}
        className={`flex h-24 w-full items-center justify-center rounded-md border border-dashed transition hover:border-foreground/30 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50 ${
          mode === "dark" ? "bg-neutral-900" : "bg-neutral-50"
        }`}
      >
        {url ? (
          <img src={url} alt="" className="max-h-20 max-w-full object-contain" />
        ) : (
          <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <Upload className="h-3.5 w-3.5" />
            Add a picture
          </span>
        )}
      </button>

      <input
        ref={input}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        className="hidden"
        onChange={(e) => pick(e.target.files?.[0])}
      />

      {open && (
        <ImageCropper
          src={source.src}
          name={source.name}
          title={`${which} picture`}
          empty="Upload one, or fetch it from a web address"
          onCancel={close}
          onDone={store}
          tools={
            <div className="space-y-2">
              {/* Why the framing is not where it was left. Both cases need
                  saying: one explains a crop that looks undone, the other is
                  the machine admitting it cannot give the picture back. */}
              {source.was === "original" && (
                <p className="text-xs text-muted-foreground">Framing the picture as it arrived.</p>
              )}
              {source.was === "stored" && (
                <p className="text-xs text-muted-foreground">
                  No original was kept for this one, so it can only be cropped further.
                </p>
              )}

              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  className="flex-1"
                  disabled={busy}
                  onClick={() => input.current?.click()}
                >
                  <Upload className="mr-1.5 h-3.5 w-3.5" />
                  {source.src ? "Replace" : "Upload"}
                </Button>
                {onFromUrl && (
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy}
                    onClick={() => setShowUrl((v) => !v)}
                    aria-label="Fetch from a web address"
                    title="Fetch from a web address"
                  >
                    <Link2 className="h-3.5 w-3.5" />
                  </Button>
                )}
                {url && (
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={busy}
                    onClick={() => void clear()}
                    aria-label="Remove this picture"
                    title="Remove this picture"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                )}
              </div>

              {showUrl && onFromUrl && (
                <div className="flex gap-2">
                  <Input
                    autoFocus
                    value={urlValue}
                    aria-label="The web address of a picture"
                    onChange={(e) => setUrlValue(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") void fetchFromUrl();
                      if (e.key === "Escape") setShowUrl(false);
                    }}
                    placeholder="https://..."
                    className="h-8 text-xs"
                  />
                  <Button size="sm" disabled={busy || !urlValue.trim()} onClick={fetchFromUrl}>
                    {busy ? "..." : "Fetch"}
                  </Button>
                </div>
              )}
            </div>
          }
        />
      )}
    </div>
  );
}
