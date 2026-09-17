import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { CupSoda, Milk, Trash2, Watch } from "lucide-react";
import { listTags, retireTag } from "@/api";
import type { Tag } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { SwitchRow, SaveStatus } from "@/components/OptionRows";
import { useLiveOptions } from "@/hooks/useLiveOptions";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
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
  // Every screen reads these through the display options, which are fetched
  // once: the welcome overlay to know what question a tag is, the layout to
  // know which tabs to offer. Without this they go on believing the old answer
  // until somebody reloads.
  const { reload: reloadDisplay } = useDisplayOptions();
  const [tags, setTags] = useState<Tag[]>([]);
  const [losing, setLosing] = useState<Tag | null>(null);

  const set = async (
    key: "nfc_enabled" | "nfc_glasses" | "nfc_wristbands" | "nfc_containers",
    on: boolean
  ) => {
    await commit(key, on);
    await reloadDisplay();
  };

  const load = useCallback(() => {
    listTags()
      .then(setTags)
      .catch((err) => toast.error((err as Error).message));
  }, []);

  useEffect(load, [load]);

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
    <PageShell title="Tags" wide>
      <Card>
        <CardContent className="space-y-4">
          <SwitchRow
            label="Read NFC tags"
            hint="Off for a machine with no reader, or a bar that would rather people just pressed the buttons. The reader is opened when the server starts, so turning this on takes a restart."
            checked={options.nfc_enabled}
            onChange={(v) => void set("nfc_enabled", v)}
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
                Two kinds of tag and one reader: one in the base of a glass, one on a wrist, one on
                the bottle standing on a pump. What the machine does with a number it has never seen
                follows from these and nothing else.
              </p>
            </CardHeader>
            <CardContent className="space-y-4">
              <SwitchRow
                label="Glasses"
                hint="Tapping one says which glass it is, and who is drinking out of it. Off, the Glassware tab goes with it."
                checked={options.nfc_glasses}
                onChange={(v) => void set("nfc_glasses", v)}
              />
              <SwitchRow
                label="Wristbands"
                hint="A guest taps one instead of typing their name again. Staff tap one and then a PIN. On, staff get a Wristbands tab for handing them out."
                checked={options.nfc_wristbands}
                onChange={(v) => void set("nfc_wristbands", v)}
              />
              <SwitchRow
                label="Bottles"
                hint="Stock a pump by tapping the bottle standing on it, and tell the machine a refill happened — which is the one thing it cannot otherwise know with the level sensors off."
                checked={options.nfc_containers}
                onChange={(v) => void set("nfc_containers", v)}
              />
              {options.nfc_glasses && options.nfc_wristbands && (
                <p className="text-xs text-muted-foreground">
                  With both on, a tag the machine has not seen makes the welcome screen ask which it
                  is. Turn one off and it stops asking.
                </p>
              )}
              {!options.nfc_glasses && !options.nfc_wristbands && !options.nfc_containers && (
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
                band on the Wristbands tab, a bottle on Bottles.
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
                    ) : tag.kind === "container" ? (
                      <Milk className="text-muted-foreground h-5 w-5 shrink-0" aria-hidden />
                    ) : (
                      <CupSoda className="text-muted-foreground h-5 w-5 shrink-0" aria-hidden />
                    )}
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-mono text-sm">{tag.uid}</p>
                      <p className="text-muted-foreground text-xs">
                        {tag.kind === "band"
                          ? `${tag.user_name || "nobody"}'s wristband`
                          : tag.kind === "container"
                            ? `Bottle ${tag.container_label || tag.container_id}`
                            : `Glass ${tag.glass_label || tag.glass_id}`}
                      </p>
                    </div>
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
