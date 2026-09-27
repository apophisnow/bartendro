import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { CupSoda, Nfc, Trash2, Watch } from "lucide-react";
import { fetchTagReader, listTags, retireTag, simulateScan } from "@/api";
import type { Tag, TagReader } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { SwitchRow, SaveStatus } from "@/components/OptionRows";
import { useLiveOptions } from "@/hooks/useLiveOptions";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";

/** Said on every switch that is being held down, so it is said once here. */
const NO_READER = "Nothing is reading tags, so this would do nothing.";

/**
 * Tags: whether the machine reads them, what one may mean, and every number
 * this bar currently answers to.
 *
 * All three were two screens. One page held the switches -- does this machine
 * read NFC, is a tag a glass or a wristband or a bottle -- and another held
 * the tags themselves, and nothing linked them. So a bar with a box of
 * wristbands had to find the page that says wristbands exist before the page
 * about wristbands would do anything, and neither page said so.
 *
 * Handing a band to somebody is not here. That is done at the bar, all
 * evening, by whoever is working it -- see the Wristbands tab, which appears
 * once the switch below is on. This page is the inventory and the rules.
 *
 * Retiring is how a tag stops answering without taking its history with it:
 * the drinks poured into a broken glass still happened. It also lets the
 * number go, so a sticker peeled off one thing can be put on another -- which
 * is the ordinary case rather than an edge one.
 */
export default function TagsPage() {
  const { options, loading, saving, savedAt, commit } = useLiveOptions();
  const [tags, setTags] = useState<Tag[]>([]);
  const [losing, setLosing] = useState<Tag | null>(null);
  //: What the machine is reading tags with. "asking" until it answers and
  //: "unknown" if it cannot -- an old server with no such endpoint should
  //: leave the page working rather than empty, so the switches below fall
  //: open rather than shut on anything but a definite no.
  const [reader, setReader] = useState<TagReader | "asking" | "unknown">("asking");
  const found = typeof reader === "string" ? null : reader;
  // Only what was found at startup counts. A reader plugged in since is
  // listed, and says so, but it is not being read.
  const reading = found ? found.running : true;

  const load = useCallback(() => {
    listTags()
      .then(setTags)
      .catch((err) => toast.error((err as Error).message));
  }, []);

  useEffect(load, [load]);

  // Glassware is tagged at the crate, on a different screen from this one.
  useLiveRefresh(load);

  useEffect(() => {
    fetchTagReader()
      .then(setReader)
      .catch(() => {
        // Quietly: the switches are still the switches, and a page that
        // cannot say what the reader is should not refuse to show them.
        setReader("unknown");
      });
  }, []);

  const retire = async (tag: Tag) => {
    try {
      await retireTag(tag.id);
      setLosing(null);
      load();
      toast.success("That tag stops answering");
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  if (loading || !options) {
    return <Waiting />;
  }

  return (
    <PageShell title="Tags" width="wide">
      {/* What the machine is actually reading with, before any switch about
          what a tag means. The usual failure is silent and the usual cause is
          a name: a reader is a keyboard as far as the machine is concerned,
          and it is found among the input devices by what it calls itself. */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-lg">The reader</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex items-start gap-3">
            <Nfc
              className={`h-5 w-5 shrink-0 ${found?.running ? "" : "text-muted-foreground"}`}
              aria-hidden
            />
            <div className="min-w-0 space-y-1">
              {reader === "asking" ? (
                <p className="text-sm text-muted-foreground">Asking the machine…</p>
              ) : reader === "unknown" ? (
                <p className="text-sm text-muted-foreground">
                  This machine did not say. The switches below are left alone rather than held down
                  on the strength of a question that went unanswered.
                </p>
              ) : reader.running ? (
                <>
                  <p className="text-sm font-medium">{reader.name || "A reader"}</p>
                  <p className="text-muted-foreground font-mono text-xs">{reader.path}</p>
                </>
              ) : (
                <>
                  <p className="text-sm font-medium">Nothing is being read</p>
                  <p className="text-muted-foreground text-xs">{reader.why}</p>
                </>
              )}

              {/* The interesting disagreement: something that looks like a
                  reader is plugged in, and this machine is not reading it.
                  The device is opened once when the server starts, so a
                  reader arriving later needs a restart and nothing else. */}
              {found && !found.running && found.attached.length > 0 && (
                <p className="text-xs">
                  {found.attached.map((d) => d.name).join(", ")} is plugged in now. The reader is
                  opened when the server starts, so restart it from System → Diagnostics to use it.
                </p>
              )}

              {found && !found.running && found.attached.length === 0 && (
                <p className="text-muted-foreground text-xs">
                  Readers are found by name, among everything with keys on it — anything else would
                  mean grabbing the keyboard somebody is standing at. This machine looks for{" "}
                  {found.hints.map((h) => `"${h}"`).join(", ")}. Plenty of readers never say “NFC”
                  at all, so if yours calls itself something else, set{" "}
                  <code className="font-mono">BARTENDRO_SCANNER_NAME</code> to a piece of its name,
                  or <code className="font-mono">BARTENDRO_SCANNER</code> to its device path.
                </p>
              )}
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="space-y-4">
          <SwitchRow
            label="Read NFC tags"
            hint="Turning this on takes a server restart."
            checked={options.nfc_enabled}
            onChange={(v) => void commit("nfc_enabled", v)}
            disabled={!reading}
            because="No reader is being read, so nothing would tap."
          />
        </CardContent>
      </Card>

      {/* Everything below is about tags this machine is not reading, so it is
          not offered at all when it is not. The master switch above stays,
          because it is the way back. */}
      {!options.nfc_enabled ? (
        <p className="bg-card rounded-md border border-dashed px-3 py-2 text-sm text-muted-foreground">
          The reader is off, so nothing taps. The screens that read tags — Glassware, Wristbands,
          the tag reader — are put away with it, and come back when it does.
        </p>
      ) : (
        <>
          <Card>
            <CardHeader>
              <CardTitle className="text-lg">What a tag can be</CardTitle>
              <p className="text-xs text-muted-foreground">
                Two kinds of tag and one reader: one on a vessel — the glass in somebody's hand or
                the jug on a pump, which are the same kind of thing — and one on a wrist. What the
                machine does with a number it has never seen follows from these and nothing else.
              </p>
            </CardHeader>
            <CardContent className="space-y-4">
              <SwitchRow
                label="Glassware"
                hint="Covers the jug on a pump too. Off, the Glassware tab goes with it."
                checked={options.nfc_glasses}
                onChange={(v) => void commit("nfc_glasses", v)}
                disabled={!reading}
                because={NO_READER}
              />
              <SwitchRow
                label="Wristbands"
                hint="Staff tap one and then a PIN."
                checked={options.nfc_wristbands}
                onChange={(v) => void commit("nfc_wristbands", v)}
                disabled={!reading}
                because={NO_READER}
              />
              {options.nfc_glasses && options.nfc_wristbands && (
                <p className="text-xs text-muted-foreground">
                  With both on, a tag the machine has not seen makes the welcome screen ask which it
                  is. Turn one off and it stops asking.
                </p>
              )}
              {!options.nfc_glasses && !options.nfc_wristbands && (
                <p className="text-xs text-muted-foreground">
                  Nothing can be entered by tapping it. Tags the machine already knows still work.
                </p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-lg">In use</CardTitle>
              <p className="text-xs text-muted-foreground">
                Every number this bar still answers to. A glass gets its tag on the Glassware tab, a
                band on the Wristbands tab, and a jug when it is tapped onto a pump.
              </p>
            </CardHeader>
            <CardContent className="space-y-2">
              {tags.length === 0 ? (
                <p className="text-sm text-muted-foreground">Nothing yet.</p>
              ) : (
                tags.map((tag) => (
                  <div key={tag.id} className="flex items-center gap-3 rounded-md border p-3">
                    {tag.kind === "band" ? (
                      <Watch className="text-muted-foreground h-5 w-5 shrink-0" aria-hidden />
                    ) : (
                      <CupSoda className="text-muted-foreground h-5 w-5 shrink-0" aria-hidden />
                    )}
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-mono text-sm">{tag.uid}</p>
                      {/* Two kinds, not three. A tag on a jug is a tag on a
                          vessel; whether that vessel is standing on a pump is
                          a question for the dispensers page. */}
                      <p className="text-muted-foreground text-xs">
                        {tag.kind === "band"
                          ? `${tag.user_name || "nobody"}'s wristband`
                          : `Glass ${tag.vessel_label || tag.vessel_id}`}
                      </p>
                    </div>
                    {/* Into the stream the reader publishes into, so every
                        screen listening answers as it would to the real
                        thing. Nothing on this page listens, hence the toast. */}
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={`Simulate a tap of ${tag.uid}`}
                      title="Simulate a tap"
                      onClick={() =>
                        simulateScan(tag.uid)
                          .then(() => toast.success(`Tapped ${tag.uid}`))
                          .catch((err) => toast.error((err as Error).message))
                      }
                    >
                      <Nfc className="h-4 w-4" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={`Retire ${tag.uid}`}
                      onClick={() => setLosing(tag)}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </>
      )}

      <SaveStatus saving={saving} savedAt={savedAt} />

      <AlertDialog open={losing !== null} onOpenChange={(open) => !open && setLosing(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Retire {losing?.uid}?</AlertDialogTitle>
            <AlertDialogDescription>
              It stops answering, and the drinks it was part of keep the name they were poured
              under. The number goes back into circulation, so the same sticker can be put on
              something else.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={() => losing && void retire(losing)}>
              Retire it
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </PageShell>
  );
}
