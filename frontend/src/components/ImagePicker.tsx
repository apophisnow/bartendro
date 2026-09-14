import { useRef, useState } from "react";
import { toast } from "sonner";
import { Sun, Moon, Upload, X, Link2 } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";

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

  const fetchFromUrl = async () => {
    if (!onFromUrl || !urlValue.trim()) return;
    setBusy(true);
    try {
      const { url: next } = await onFromUrl(urlValue.trim(), mode);
      onChange(mode, next);
      setUrlValue("");
      setShowUrl(false);
      toast.success(`${mode === "dark" ? "Dark" : "Light"} picture fetched`);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const pick = async (file?: File) => {
    if (!file) return;
    setBusy(true);
    try {
      const { url: next } = await onUpload(file, mode);
      onChange(mode, next);
      toast.success(`${mode === "dark" ? "Dark" : "Light"} picture uploaded`);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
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
    </div>
  );
}
