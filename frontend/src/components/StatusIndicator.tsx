import { useStatus } from "@/context/StatusContext";
import { Badge } from "@/components/ui/badge";

/** Dot colour by state, so it reads before the label does. */
const TONE: Record<string, string> = {
  ready: "bg-emerald-500",
  low: "bg-amber-500",
  out: "bg-amber-500",
  pouring: "bg-sky-500 animate-pulse",
  starting: "bg-sky-500 animate-pulse",
  checking: "bg-sky-500 animate-pulse",
  error: "bg-destructive",
  offline: "bg-destructive",
};

const LABEL: Record<string, string> = {
  ready: "Ready",
  low: "Low",
  out: "Out",
  pouring: "Pouring",
  starting: "Starting",
  checking: "Checking",
  error: "Error",
  offline: "Offline",
};

export default function StatusIndicator() {
  const { status, offline } = useStatus();

  const state = offline ? "offline" : (status?.state ?? "starting");
  const simulating = status?.software_only && state !== "error";
  const title = offline
    ? "Cannot reach Bartendro."
    : [status?.message, simulating ? "Simulation mode — no hardware." : null]
        .filter(Boolean)
        .join(" ");

  return (
    <span
      className="flex items-center gap-2 text-sm"
      title={title}
      role="status"
      aria-live="polite"
    >
      <span className={`h-2 w-2 shrink-0 rounded-full ${TONE[state] ?? TONE.error}`} />
      <span className="hidden text-muted-foreground sm:inline">{LABEL[state]}</span>
      {simulating && !offline && (
        <Badge variant="outline" className="hidden md:inline-flex">
          sim
        </Badge>
      )}
    </span>
  );
}
