import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Sun, Moon, Upload, X, Link2 } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import ImageCropper from "@/components/ImageCropper";

type Mode = "light" | "dark";

interface Props {
  /** Blank until the row has been saved and has an id to attach a file to. */
  disabled?: boolean;
  light: string;
  dark: string;
  onUpload: (file: File, mode: Mode) => Promise<{ url: string }>;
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
  /** The picture waiting to be positioned. `held` marks an object URL. */
  const [crop, setCrop] = useState<{ src: string; name: string; held: boolean } | null>(null);

  // A picked file is read through an object URL, which is a reference into
  // this document and has to be let go of or the file stays in memory for as
  // long as the page is open.
  useEffect(() => {
    if (!crop?.held) return;
    const url = crop.src;
    return () => URL.revokeObjectURL(url);
  }, [crop]);

  const store = async (file: File) => {
    setBusy(true);
    try {
      const { url: next } = await onUpload(file, mode);
      onChange(mode, next);
      setCrop(null);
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
  // it arrives and the frame opens over the stored copy; cancelling out of it
  // keeps what was fetched.
  const fetchFromUrl = async () => {
    if (!onFromUrl || !urlValue.trim()) return;
    setBusy(true);
    try {
      const { url: next } = await onFromUrl(urlValue.trim(), mode);
      onChange(mode, next);
      setUrlValue("");
      setShowUrl(false);
      setCrop({ src: next, name: "picture", held: false });
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const pick = (file?: File) => {
    if (input.current) input.current.value = "";
    if (!file) return;
    setCrop({ src: URL.createObjectURL(file), name: file.name, held: true });
  };

  const clear = async () => {
    setBusy(true);
    try {
      await onRemove(mode);
      onChange(mode, "");
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const Icon = mode === "dark" ? Moon : Sun;

  return (
    <div className="space-y-2">
      <Label className="flex items-center gap-1.5 text-xs">
        <Icon className="h-3.5 w-3.5" />
        {mode === "dark" ? "Dark mode" : "Light mode"}
      </Label>

      <div
        className={`flex h-24 items-center justify-center rounded-md border border-dashed ${
          mode === "dark" ? "bg-neutral-900" : "bg-neutral-50"
        }`}
      >
        {url ? (
          <img src={url} alt="" className="max-h-20 max-w-full object-contain" />
        ) : (
          <span className="text-xs text-muted-foreground">No picture</span>
        )}
      </div>

      <div className="flex gap-2">
        <input
          ref={input}
          type="file"
          accept="image/png,image/jpeg,image/webp,image/svg+xml"
          className="hidden"
          onChange={(e) => pick(e.target.files?.[0])}
        />
        <Button
          size="sm"
          variant="outline"
          className="flex-1"
          disabled={disabled || busy}
          onClick={() => input.current?.click()}
        >
          <Upload className="mr-1.5 h-3.5 w-3.5" />
          {url ? "Replace" : "Upload"}
        </Button>
        {onFromUrl && (
          <Button
            size="sm"
            variant="outline"
            disabled={disabled || busy}
            onClick={() => setShowUrl((v) => !v)}
            aria-label="Use a web address"
            title="Use a web address"
          >
            <Link2 className="h-3.5 w-3.5" />
          </Button>
        )}
        {url && (
          <Button
            size="sm"
            variant="ghost"
            disabled={busy}
            onClick={clear}
            aria-label="Remove picture"
          >
            <X className="h-3.5 w-3.5" />
          </Button>
        )}
      </div>

      {showUrl && onFromUrl && (
        <div className="flex gap-2">
          <Input
            autoFocus
            value={urlValue}
            onChange={(e) => setUrlValue(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") fetchFromUrl();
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

      {crop && (
        <ImageCropper
          src={crop.src}
          name={crop.name}
          title={mode === "dark" ? "Dark picture" : "Light picture"}
          onCancel={() => setCrop(null)}
          onDone={store}
        />
      )}
    </div>
  );
}
