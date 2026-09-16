import { Popover } from "@base-ui/react/popover";
import { Info } from "lucide-react";

/**
 * The explanation behind a setting, out of the way until it is wanted.
 *
 * Every one of these settings has a reason, and the reasons are worth keeping
 * -- most of them record something a bar learned the hard way. Printed under
 * every label, though, they turn a settings page into an essay: twenty-odd
 * paragraphs of prose with the switches lost among them, and the one setting
 * somebody came to change is harder to find than if nothing were explained at
 * all.
 *
 * A popover rather than a tooltip, because this machine is operated by a
 * finger on a tablet. A tooltip is a hover, and a hover is a thing a mouse
 * has: on a touch screen it either never fires or fires on the tap that was
 * meant to change the setting. This opens on a tap and closes on the next one.
 */
export default function HintButton({ label, hint }: { label: string; hint: string }) {
  return (
    <Popover.Root>
      <Popover.Trigger
        // A hit area worth aiming a finger at, without the icon growing to
        // match: the padding does the work and the icon stays a footnote.
        className="-m-2 inline-flex min-h-9 min-w-9 shrink-0 items-center justify-center rounded-md p-2 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
        aria-label={`Why: ${label}`}
      >
        <Info className="h-3.5 w-3.5" aria-hidden />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Positioner sideOffset={6} align="end" className="z-50">
          {/* Solid, not translucent: this sits over a settings page that may
              have a photograph behind it, and prose over a photograph is not
              prose anybody reads. */}
          <Popover.Popup className="max-w-72 rounded-lg border bg-popover p-3 text-xs leading-relaxed text-popover-foreground shadow-md outline-none">
            <Popover.Title className="pb-1 text-sm font-medium">{label}</Popover.Title>
            <Popover.Description>{hint}</Popover.Description>
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  );
}
