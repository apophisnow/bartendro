import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { toast } from "sonner";
import {
  fetchGlasses,
  createGlass,
  saveGlass,
  deleteGlass,
  releaseGlass,
  releaseAllGlasses,
  simulateScan,
  watchScans,
  fetchGlassTypes,
  setGlassService,
  createGlassType,
  deleteGlassType,
} from "@/api";
import type { Glass, GlassType } from "@/types";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import VolumeInput from "@/components/VolumeInput";
import { useUnits } from "@/hooks/useUnits";
import { useSound } from "@/hooks/useSound";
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
import { Archive, CupSoda, Pencil, Smartphone, Trash2, Undo2 } from "lucide-react";
import { nfcSupport, explainNfcFailure, ignoreRepeats, readTags } from "@/lib/webnfc";
import Avatar from "@/components/Avatar";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";

/**
 * The glasses, and whose hand each one is in.
 *
 * A glass is durable inventory -- it goes through the dishwasher and comes back
 * to the next party -- so it is entered once, here, and then swiped at by
 * guests all evening. Who is holding it is temporary and lapses on its own:
 * otherwise the first person to pick up glass 7 next week would be served as
 * last week's Karl.
 *
 * Writing a glass off is almost always what is wanted over removing it. One
 * written off stays out of circulation and keeps the pours that went into it;
 * a removed one leaves them pointing at nothing. Both of those used to be the
 * same bit, which is why the word here was "retired" -- a glass in the sink and
 * a broken one were indistinguishable until `service` split them.
 */

/**
 * What the next tap is for.
 *
 * Entering a crate of tumblers and clearing a tray of dirties are the same
 * physical act -- a tag against a reader, forty times -- and both used to mean
 * finding forty rows in a list. Picking the answer once and then tapping is
 * the whole feature; the modes are how the page knows which answer.
 */
type Mode =
  null | { kind: "add"; typeId: number } | { kind: "service"; state: "in" | "washing" | "gone" };

const SERVICE_MODES = [
  { state: "washing", label: "To the sink", said: "in the sink" },
  { state: "in", label: "Back in service", said: "back in service" },
  { state: "gone", label: "Broken", said: "written off" },
] as const;

/**
 * The row a scan has just picked out.
 *
 * Green because it means "this one", which is what the loaded dot on the
 * ingredients page already uses it for. Hardcoded for now; it wants to be a
 * theme token alongside the chart colours, which are all blue today.
 */
const FOUND = "border-emerald-500 bg-emerald-500/10 animate-pulse";

//: About as tall as the two or three lines beside it, and capped rather than
//: told to match them: a picture has a size of its own, and a flex row takes
//: its height from the tallest thing in it, so "as tall as the text" and "the
//: text is as tall as the picture" chase each other and a 2000px photograph
//: wins the argument.
const AVATAR = 40;

/** A stable anchor per row, so a scan can light and find the one it read. */
const rowId = (id: number) => `glass-${id}`;

/**
 * What the tag just tapped turned out to be, said in the middle of the screen.
 *
 * This was a toast in the bottom corner. Somebody doing this is holding a
 * glass and looking up, not reading the bottom of a tablet, so the answer
 * comes to them -- large enough to read at arm's length. It does not take the
 * pointer: it is an announcement rather than a question, and the next tap must
 * land whether or not this one has faded.
 *
 * It moves up out of the way when the glass is in somebody's hand, because
 * then there is a row underneath worth looking at: the page scrolls that row
 * to the centre, which is where this would otherwise be sitting. A glass on
 * the shelf has no such row -- nothing is scrolled to, and this is the whole
 * of the answer -- so it takes the middle.
 */
function ScanAnnounce({
  glass,
  volume,
  onDismiss,
}: {
  glass: Glass;
  volume: (ml: number) => string;
  onDismiss: () => void;
}) {
  return (
    <div
      className={`pointer-events-none fixed inset-0 z-50 flex justify-center p-4 ${
        glass.held_by ? "items-start pt-[10vh]" : "items-center"
      }`}
    >
      <button
        type="button"
        onClick={onDismiss}
        aria-live="polite"
        className="bg-card pointer-events-auto flex max-w-sm flex-col items-center gap-3 rounded-2xl border-2 border-emerald-500 p-6 text-center shadow-2xl"
      >
        {glass.held_by ? (
          <>
            <Avatar name={glass.held_by.name} photo={glass.held_by.photo} size={72} />
            <span className="text-2xl font-bold">{glass.held_by.name}</span>
            <span className="text-muted-foreground text-sm">
              is holding {glass.label ? `glass ${glass.label}` : "this one"}
              {glass.type_name ? ` — ${glass.type_name}` : ""}
            </span>
            {/* Only ever set while somebody is holding it, so it sits here
                rather than below: a glass on the shelf has no drink in it. */}
            {glass.last_drink && <span className="text-sm">{glass.last_drink}</span>}
          </>
        ) : (
          <>
            <CupSoda className="text-muted-foreground h-12 w-12" aria-hidden />
            <span className="text-2xl font-bold">
              {glass.label ? `Glass ${glass.label}` : "An entered glass"}
            </span>
            <span className="text-muted-foreground text-sm">
              {glass.type_name || "No shape"}
              {glass.capacity_ml > 0 ? ` — ${volume(glass.capacity_ml)}` : ""}
              {" · nobody is holding it"}
            </span>
          </>
        )}
        <span className="text-muted-foreground font-mono text-xs">{glass.nfc_uid}</span>
      </button>
    </div>
  );
}

/**
 * One glass, wherever it happens to be.
 *
 * Reads as a sentence about a person when there is one: Sam, a Collins glass,
 * a Tequila Sunrise in it. Whoever is holding it goes first because that is
 * what somebody scanning the list is looking for; on the shelf there is no
 * such line and the glass itself leads.
 *
 * Where it is is not printed on it -- the card it sits in says that, the way
 * the sink always has -- and the tag goes out to the right, which is dead
 * horizontal space otherwise and is the last thing anybody reads.
 */
function GlassRow({
  glass,
  lit,
  volume,
  children,
}: {
  glass: Glass;
  lit: boolean;
  volume: (ml: number) => string;
  children?: ReactNode;
}) {
  const what = (
    <>
      {glass.type_name || "No shape"}
      {glass.label && <span className="text-muted-foreground"> — {glass.label}</span>}
      {glass.capacity_ml > 0 && (
        <span className="ml-2 text-xs font-normal text-muted-foreground">
          {volume(glass.capacity_ml)}
        </span>
      )}
    </>
  );

  return (
    <div
      id={rowId(glass.id)}
      className={`bg-card flex items-center gap-3 rounded-lg border p-3 transition-colors ${
        lit ? FOUND : ""
      }`}
    >
      {/* Their face, or their initial on a colour of their own -- the fallback
          is the common case, since most guests decline the camera. */}
      {glass.held_by && (
        <Avatar name={glass.held_by.name} photo={glass.held_by.photo} size={AVATAR} />
      )}
      <span className="min-w-0 flex-1">
        <span className="flex items-baseline justify-between gap-3">
          <span className="min-w-0 truncate text-sm font-medium">
            {glass.held_by ? glass.held_by.name : what}
          </span>
          <span className="shrink-0 font-mono text-xs text-muted-foreground">{glass.nfc_uid}</span>
        </span>
        {glass.held_by && <span className="block truncate text-xs">{what}</span>}
        {glass.last_drink && (
          <span className="block truncate text-xs text-muted-foreground">{glass.last_drink}</span>
        )}
      </span>
      {children}
    </div>
  );
}

interface Draft {
  id: number | null;
  /** Read from a tag, never typed: it is what a glass is, not a field. */
  nfc_uid: string;
  label: string;
  capacity_ml: string;
}

export default function GlassesPage() {
  const units = useUnits();
  const { options: display } = useDisplayOptions();
  // Eyes on the crate rather than the tablet, so a tap that landed
  // should be audible.
  const heard = useSound(String(display.sound_glass_scanned ?? ""));
  // Whether a tag on this machine can be anything but a glass. When it cannot,
  // an unseen number is a new glass by the bar's own rule and the only open
  // question is what shape -- which still has to be asked, because a glass
  // entered without one has no capacity and nothing ever comes back to measure
  // it. When it can, the first question is what the thing even is.
  const onlyGlasses = Boolean(display.nfc_glasses) && !display.nfc_wristbands;
  const [glasses, setGlasses] = useState<Glass[] | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saving, setSaving] = useState(false);
  const [removing, setRemoving] = useState<Glass | null>(null);
  const [clearing, setClearing] = useState(false);
  // The glass the last tap turned out to be, held whole rather than by id:
  // the announcement below says what it is, and looking it up again in a list
  // that reloads underneath it is a lookup that can miss.
  const [recognised, setRecognised] = useState<Glass | null>(null);
  const [types, setTypes] = useState<GlassType[]>([]);
  const [mode, setMode] = useState<Mode>(null);
  //: How many tags this run of tapping has got through, so somebody holding a
  //: crate can see it is working without counting the list.
  const [tally, setTally] = useState(0);
  const [shape, setShape] = useState({ name: "", capacity_ml: 300 });
  //: A glass tapped in add mode that the machine already knows. Held here
  //: until somebody says whether it should take the shape being added.
  const [reshaping, setReshaping] = useState<Glass | null>(null);
  //: A tag tapped in a service mode that the machine has never seen. Held
  //: here until somebody says what it is, because the machine cannot tell.
  const [stranger, setStranger] = useState<{ uid: string; mode: Mode } | null>(null);
  const [simulated, setSimulated] = useState("");
  // Whether the device looking at this page can read a tag itself. Settled
  // once: it cannot change without a reload, and it decides whether this page
  // offers a button or waits on the reader wired to the machine.
  const [support] = useState(nfcSupport);
  const [reading, setReading] = useState(false);
  const [starting, setStarting] = useState(false);
  const stopReading = useRef<(() => void) | null>(null);
  // Read inside the scan handler, which is set up once: without this it would
  // close over an empty list and every tap would look like a new glass.
  const known = useRef<Glass[]>([]);
  // Same reason: the scan handler is set up once and would otherwise close
  // over whichever mode was showing when the page loaded.
  const running = useRef<Mode>(null);
  // Said once and then meant for the rest of the run: a crate of old glasses
  // is not forty dialogs.
  const reshapeAll = useRef(false);
  //: The shape every unknown tag in this run is to be entered as, once
  //: somebody has said so. Null until they have, so the first one still asks.
  //: -1 means "skip them", for a run through a tray of somebody else's tags.
  const enterAll = useRef<number | null>(null);

  const load = useCallback(() => {
    fetchGlasses()
      .then((rows) => {
        known.current = rows;
        setGlasses(rows);
      })
      .catch((err) => toast.error((err as Error).message));
    fetchGlassTypes()
      .then(setTypes)
      .catch((err) => toast.error((err as Error).message));
  }, []);

  useEffect(load, [load]);

  // Held while a shape is being entered or a stranger answered for: the list
  // reloading underneath a question is the one case where a live refresh
  // would take work away rather than add it. The refresh it missed lands as
  // soon as the dialog closes.
  useLiveRefresh(load, !draft && !reshaping && !stranger);

  /** The one place the mode moves, so the ref and the tally move with it. */
  const pick = (next: Mode) => {
    running.current = next;
    reshapeAll.current = false;
    enterAll.current = null;
    setMode(next);
    setTally(0);
  };

  /**
   * Give a glass already on the shelf the shape being added.
   *
   * An update rather than a fresh row, which is the whole point: the glasses
   * entered before shapes existed have a history of pours behind them, and
   * re-entering one would leave that pointing at a glass nobody has.
   */
  const reshape = useCallback(
    async (glass: Glass, typeId: number) => {
      const kind = types.find((t) => t.id === typeId);
      await saveGlass(glass.id, {
        type_id: typeId,
        capacity_ml: kind?.capacity_ml ?? glass.capacity_ml,
      });
      setTally((n) => n + 1);
      load();
    },
    [load, types]
  );

  // Tapping a glass here is how one gets entered, and how you find out which
  // of them you are holding.
  useEffect(
    () =>
      watchScans(async (uid) => {
        heard();
        const now = running.current;
        const match = known.current.find((g) => g.nfc_uid === uid);

        // Nothing picked: the old behaviour, which is how you find out which
        // glass you are holding and how a single one gets entered.
        if (!now) {
          if (match) {
            setRecognised(match);
            setTimeout(() => setRecognised(null), 4000);
          } else {
            setDraft({ id: null, nfc_uid: uid, label: "", capacity_ml: "350" });
          }
          return;
        }

        try {
          if (now.kind === "add") {
            // A tag already entered is not an error worth stopping a crate
            // for -- it is a glass somebody tapped twice.
            // One the machine already knows. Almost always a glass entered
            // before shapes existed, being given one -- so it is offered
            // rather than refused, and its pours stay where they are.
            if (match) {
              if (reshapeAll.current) await reshape(match, now.typeId);
              else setReshaping(match);
              return;
            }
            await createGlass({ nfc_uid: uid, label: "", type_id: now.typeId });
          } else {
            // A tag the machine has never seen is not a glass yet. It could be
            // a new glass mixed in with the dirties, and it could as easily be
            // a wristband, a bottle or somebody's travelcard -- the number
            // looks the same either way, so somebody has to look at the thing.
            //
            // Worth stopping for even mid-crate: a glass entered without a
            // shape has no capacity, the overfill check is silent on one, and
            // nothing ever comes back to measure it.
            if (!match) {
              if (enterAll.current === null) {
                setStranger({ uid, mode: now });
                return;
              }
              if (enterAll.current < 0) return;
              await setGlassService(uid, now.state, { type_id: enterAll.current });
            } else {
              await setGlassService(uid, now.state);
            }
          }
          setTally((n) => n + 1);
          load();
        } catch (err) {
          toast.error((err as Error).message);
        }
      }),
    [heard, load, reshape]
  );

  const save = async () => {
    if (!draft) return;
    setSaving(true);
    try {
      const body = {
        nfc_uid: draft.nfc_uid.trim(),
        label: draft.label.trim(),
        capacity_ml: Number(draft.capacity_ml) || 0,
      };
      if (draft.id === null) await createGlass(body);
      else await saveGlass(draft.id, body);
      toast.success(draft.id === null ? "Glass added" : "Glass saved");
      setDraft(null);
      load();
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  /**
   * Enter the tag being asked about, and mean it for the rest of the run.
   *
   * Said once: a tray of dirties with a few new glasses in it is not a dialog
   * per glass. What it is not is a default -- the first one always asks,
   * because the question is what the thing in your hand actually is.
   */
  const enterStranger = async (typeId: number, said: string) => {
    const it = stranger;
    setStranger(null);
    if (!it || it.mode?.kind !== "service") return;
    const state = it.mode.state;
    enterAll.current = typeId;
    try {
      await setGlassService(it.uid, state, { type_id: typeId });
      setTally((n) => n + 1);
      toast.success(`${said}. The rest of this run will follow.`);
      load();
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  const act = async (what: () => Promise<unknown>, said: string) => {
    try {
      await what();
      toast.success(said);
      load();
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  /**
   * Read tags with this phone, for entering a boxful of new glasses.
   *
   * Each tag goes to the machine rather than straight into the form below, and
   * comes back down the scan stream this page is already listening to. The
   * round trip is the point: a tap read here is then indistinguishable from
   * one read by the reader wired to the machine, so there is one path through
   * this page instead of two that have to be kept agreeing.
   */
  const startReading = async () => {
    setStarting(true);
    try {
      stopReading.current = await readTags({
        // A phone held against a glass reports for as long as it is held
        // there, and every one of those would be another tap on every screen.
        onTag: ignoreRepeats((uid) => {
          simulateScan(uid).catch((err) => toast.error((err as Error).message));
        }),
        onTrouble: (message) => toast.error(message),
      });
      setReading(true);
    } catch (err) {
      toast.error(explainNfcFailure(err));
    } finally {
      setStarting(false);
    }
  };

  const halt = () => {
    stopReading.current?.();
    stopReading.current = null;
    setReading(false);
  };

  /**
   * Bring a glass somebody is holding into view.
   *
   * Only that one. A glass on the shelf is a row in a list of two hundred and
   * there is nothing to do about it -- the announcement has already said which
   * it is, and dragging the page to a line nobody asked to see is the list
   * jumping about under a thumb. A glass in somebody's hand is different:
   * whoever scanned it is about to do something with the row -- put it down,
   * write it off, correct its shape -- and the tools for that are on the row.
   */
  useEffect(() => {
    if (!recognised?.held_by) return;
    document
      .getElementById(rowId(recognised.id))
      ?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [recognised]);

  // Leaving the page puts the radio down, or tags go on arriving at the bar
  // from a phone in somebody's pocket.
  useEffect(() => () => stopReading.current?.(), []);

  if (!glasses) {
    return <Waiting />;
  }

  /** The shape the dialog is offering, when one is being added. */
  const addingShape =
    mode?.kind === "add" ? (types.find((t) => t.id === mode.typeId) ?? null) : null;

  /** Edit and write-off, which every glass still in circulation can have. */
  const rowTools = (glass: Glass) => (
    <>
      <Button
        variant="ghost"
        size="icon"
        aria-label={`Edit glass ${glass.label}`}
        onClick={() =>
          setDraft({
            id: glass.id,
            nfc_uid: glass.nfc_uid,
            label: glass.label,
            capacity_ml: String(glass.capacity_ml),
          })
        }
      >
        <Pencil className="h-4 w-4" />
      </Button>
      <Button
        variant="ghost"
        size="icon"
        aria-label={`Write glass ${glass.label} off`}
        onClick={() => act(() => saveGlass(glass.id, { service: "gone" }), "Out of circulation")}
      >
        <Archive className="h-4 w-4" />
      </Button>
    </>
  );

  const inService = glasses.filter((g) => g.service === "in");
  const held = inService.filter((g) => g.held_by);
  const shelved = inService.filter((g) => !g.held_by);
  const washing = glasses.filter((g) => g.service === "washing");
  const retired = glasses.filter((g) => g.service === "gone");

  return (
    <PageShell title="Glassware">
      {recognised && (
        <ScanAnnounce
          glass={recognised}
          volume={units.volume}
          onDismiss={() => setRecognised(null)}
        />
      )}
      {/* Pick the answer once, then tap. Entering a crate and clearing a tray
          of dirties are the same physical act, and both used to mean finding
          rows in a list. */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-lg">What is the next tap for?</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant={mode === null ? "default" : "secondary"}
              onClick={() => pick(null)}
            >
              Just looking
            </Button>
            {SERVICE_MODES.map((m) => (
              <Button
                key={m.state}
                size="sm"
                variant={
                  mode?.kind === "service" && mode.state === m.state ? "default" : "secondary"
                }
                onClick={() => pick({ kind: "service", state: m.state })}
              >
                {m.label}
              </Button>
            ))}
          </div>

          {types.length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs text-muted-foreground">Add as</span>
              {types.map((t) => (
                <Button
                  key={t.id}
                  size="sm"
                  variant={mode?.kind === "add" && mode.typeId === t.id ? "default" : "secondary"}
                  onClick={() => pick({ kind: "add", typeId: t.id })}
                >
                  {t.name}
                  <span className="ml-1.5 text-xs opacity-70">{units.volume(t.capacity_ml)}</span>
                </Button>
              ))}
            </div>
          )}

          {mode && (
            <p className="text-sm">
              <span className="font-medium">{tally}</span> tapped. Keep going, or pick something
              else above.
            </p>
          )}

          {/* How the tap happens, with what it is for. This had a card of its
              own explaining that tapping a glass reads it, above a card headed
              "What is the next tap for?" -- so the card said nothing the
              heading had not, and the one thing on it worth keeping is this
              button. Carrying the reader to the crate is the answer to
              entering a boxful of glasses. */}
          {support === "ready" && (
            <Button
              size="sm"
              variant="secondary"
              disabled={starting}
              onClick={reading ? halt : startReading}
            >
              <Smartphone className="mr-2 h-4 w-4" />
              {starting
                ? "Starting..."
                : reading
                  ? "Stop scanning with this phone"
                  : "Scan with this phone"}
            </Button>
          )}

          {/* Over http Chrome hides the NFC API altogether, so there is no
              telling a phone that could do this from a tablet that never
              could. Say the condition rather than promise the capability. */}
          {support === "insecure" && (
            <p className="text-xs text-muted-foreground">
              If this device has NFC, open{" "}
              <a
                className="font-medium text-foreground underline"
                href={`https://${window.location.host.replace(/:\d+$/, "")}${window.location.pathname}`}
              >
                this page over https
              </a>{" "}
              and it can read the glasses itself.
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-lg">Inventory</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {types.map((t) => (
            <div key={t.id} className="bg-card flex items-center gap-3 rounded-lg border p-3">
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium">{t.name}</span>
                <span className="block text-xs text-muted-foreground">
                  {units.volume(t.capacity_ml)}
                </span>
              </span>
              {/* The total first, because "have we got enough Collins" is the
                  question this card exists to answer. Where they have got to
                  is the follow-up, for when the answer is no. */}
              <span className="shrink-0 text-right text-xs text-muted-foreground">
                <span className="block text-sm tabular-nums text-foreground">
                  {t.total} {t.total === 1 ? "glass" : "glasses"}
                </span>
                <span className="block">
                  {[
                    `${t.on_shelf} on the shelf`,
                    t.in_hand > 0 && `${t.in_hand} in use`,
                    t.washing > 0 && `${t.washing} in the sink`,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
                {t.gone > 0 && <span className="block">{t.gone} broken</span>}
              </span>
              <Button
                variant="ghost"
                size="icon"
                aria-label={`Forget the ${t.name} shape`}
                onClick={() =>
                  act(() => deleteGlassType(t.id), `${t.name} forgotten. The glasses stay.`)
                }
              >
                <Trash2 className="h-4 w-4" />
              </Button>
            </div>
          ))}

          {/* Named once, then tapped onto a crate. */}
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <Input
              value={shape.name}
              placeholder="Rocks, coupe, highball..."
              aria-label="New glass shape"
              className="min-w-0 flex-1"
              onChange={(e) => setShape({ ...shape, name: e.target.value })}
            />
            <VolumeInput
              value={shape.capacity_ml}
              aria-label={`How much it holds, in ${units.unit}`}
              className="w-20 text-right"
              onCommit={(ml) => setShape({ ...shape, capacity_ml: ml })}
            />
            {/* The box is a bare number and the bar reads in whichever unit it
                was set to, so a coupe entered as 6 is either a thimble or a
                pint depending on an answer that was nowhere on screen. */}
            <span className="text-muted-foreground text-xs">{units.unit}</span>
            <Button
              size="sm"
              disabled={!shape.name.trim()}
              onClick={() =>
                act(async () => {
                  await createGlassType({
                    name: shape.name.trim(),
                    capacity_ml: shape.capacity_ml,
                  });
                  setShape({ name: "", capacity_ml: 300 });
                }, "Shape added")
              }
            >
              Add shape
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Where a glass is, said once by the card it is in rather than on
          every row inside it. */}
      {held.length > 0 && (
        <Card>
          <CardHeader className="flex-row items-center justify-between gap-4 space-y-0">
            <CardTitle className="text-lg">In somebody's hand</CardTitle>
            <Button variant="secondary" size="sm" onClick={() => setClearing(true)}>
              <Undo2 className="mr-2 h-4 w-4" />
              Closing time
            </Button>
          </CardHeader>
          <CardContent className="space-y-2">
            {held.map((glass) => (
              <GlassRow
                key={glass.id}
                glass={glass}
                lit={recognised?.id === glass.id}
                volume={units.volume}
              >
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Put glass ${glass.label} down`}
                  onClick={() => act(() => releaseGlass(glass.id), "Put down")}
                >
                  <Undo2 className="h-4 w-4" />
                </Button>
                {rowTools(glass)}
              </GlassRow>
            ))}
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">On the shelf</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {shelved.length === 0 && (
            <p className="text-sm text-muted-foreground">
              {inService.length === 0
                ? "None yet. Add one, and a guest can tap it to say who they are."
                : "All glasses are in use, can any be washed?"}
            </p>
          )}
          {shelved.map((glass) => (
            <GlassRow
              key={glass.id}
              glass={glass}
              lit={recognised?.id === glass.id}
              volume={units.volume}
            >
              {rowTools(glass)}
            </GlassRow>
          ))}
        </CardContent>
      </Card>

      {washing.length > 0 && (
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-lg">In the sink</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {washing.map((glass) => (
              <GlassRow
                key={glass.id}
                glass={glass}
                lit={recognised?.id === glass.id}
                volume={units.volume}
              >
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Put glass ${glass.label} back in service`}
                  onClick={() =>
                    act(() => saveGlass(glass.id, { service: "in" }), "Back in service")
                  }
                >
                  <Undo2 className="h-4 w-4" />
                </Button>
              </GlassRow>
            ))}
          </CardContent>
        </Card>
      )}

      {retired.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Out of circulation</CardTitle>
            <p className="text-xs text-muted-foreground">
              Kept, so the drinks poured into them stay attributed.
            </p>
          </CardHeader>
          <CardContent className="space-y-2">
            {retired.map((glass) => (
              <GlassRow
                key={glass.id}
                glass={glass}
                lit={recognised?.id === glass.id}
                volume={units.volume}
              >
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Put glass ${glass.label} back in service`}
                  onClick={() =>
                    act(() => saveGlass(glass.id, { service: "in" }), "Back in service")
                  }
                >
                  <Undo2 className="h-4 w-4" />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Remove glass ${glass.label}`}
                  onClick={() => setRemoving(glass)}
                >
                  <Trash2 className="h-4 w-4" />
                </Button>
              </GlassRow>
            ))}
          </CardContent>
        </Card>
      )}

      {draft && (
        <AlertDialog open onOpenChange={(open) => !open && setDraft(null)}>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>
                {draft.id === null ? "Add a glass" : `Glass ${draft.label || draft.nfc_uid}`}
              </AlertDialogTitle>
              <AlertDialogDescription>
                Read from the glass you just tapped. Give it a label so whoever is behind the bar
                can tell it from the others.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <div className="space-y-4">
              <div className="space-y-1">
                <span className="text-sm font-medium">Tag</span>
                <p className="rounded-md border bg-muted/40 px-3 py-2 font-mono text-sm">
                  {draft.nfc_uid}
                </p>
              </div>
              <label className="block space-y-1">
                <span className="text-sm font-medium">Label</span>
                <Input
                  value={draft.label}
                  autoFocus
                  placeholder="7, or the tall one"
                  onChange={(e) => setDraft({ ...draft, label: e.target.value })}
                />
              </label>
              <label className="block space-y-1">
                <span className="text-sm font-medium">Capacity</span>
                <div className="flex items-center gap-2">
                  <VolumeInput
                    min={0}
                    value={Number(draft.capacity_ml) || 0}
                    aria-label={`Capacity, in ${units.unit}`}
                    onCommit={(ml) => setDraft({ ...draft, capacity_ml: String(ml) })}
                  />
                  <span className="text-xs text-muted-foreground">{units.unit}</span>
                </div>
                <span className="block text-xs text-muted-foreground">
                  Filled to the brim. What a pour can be measured against.
                </span>
              </label>
            </div>
            <AlertDialogFooter>
              <AlertDialogCancel onClick={() => setDraft(null)}>Cancel</AlertDialogCancel>
              <AlertDialogAction onClick={save} disabled={saving}>
                {saving ? "Saving..." : "Save"}
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      )}

      {/* A bench tool, and the only place a tag is ever typed. It publishes
          into the same stream the reader publishes into, so what it exercises
          is the real path and not a shortcut past it. */}
      <details className="bg-card rounded-lg border px-3 py-2">
        <summary className="cursor-pointer text-xs text-muted-foreground">
          No reader plugged in? Simulate a tap
        </summary>
        <form
          className="flex gap-2 pt-3"
          onSubmit={(e) => {
            e.preventDefault();
            const uid = simulated.trim();
            if (!uid) return;
            simulateScan(uid)
              .then(() => setSimulated(""))
              .catch((err) => toast.error((err as Error).message));
          }}
        >
          <Input
            value={simulated}
            spellCheck={false}
            placeholder="04:A2:24:B1"
            onChange={(e) => setSimulated(e.target.value)}
          />
          <Button type="submit" variant="secondary" disabled={!simulated.trim()}>
            Tap
          </Button>
        </form>
      </details>

      <AlertDialog open={clearing} onOpenChange={setClearing}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Put every glass back on the shelf?</AlertDialogTitle>
            <AlertDialogDescription>
              Nobody will be holding anything. The next person to tap a glass is asked who they are.
              What was poured tonight keeps the name it was poured under.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              onClick={() =>
                act(() => releaseAllGlasses(), "Everything back on the shelf").then(() =>
                  setClearing(false)
                )
              }
            >
              Clear them
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* A tag the machine has never seen, tapped while glasses are being
          moved on or off the shelf.

          It used to become a glass on the spot, on the grounds that a crate
          back from a party should not be forty questions. That answered the
          wrong one: an unseen number says nothing about what it is stuck to,
          so a wristband or a bottle tapped into a tray of dirties quietly
          became stock -- and the glass it made had no shape and so no
          capacity, which is a fact about it for as long as it exists. */}
      <AlertDialog open={stranger !== null} onOpenChange={(open) => !open && setStranger(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {onlyGlasses ? "What shape is that one?" : "What did you just tap?"}
            </AlertDialogTitle>
            <AlertDialogDescription>
              Nothing here carries <code className="font-mono">{stranger?.uid}</code>.{" "}
              {onlyGlasses
                ? "Tags on this machine are only ever glasses, so it is a new one that got mixed in. Say what shape, so the machine knows how much it holds."
                : "It could be a new glass that got mixed in — or a wristband, a bottle, or something in somebody’s pocket. If it is a glass, say what shape so the machine knows how much it holds."}
            </AlertDialogDescription>
          </AlertDialogHeader>

          <div className="flex flex-wrap gap-2">
            {types.map((t) => (
              <Button
                key={t.id}
                size="sm"
                variant="secondary"
                onClick={() => void enterStranger(t.id, `Entered as ${t.name}`)}
              >
                {t.name}
                <span className="ml-1.5 text-xs opacity-70">{units.volume(t.capacity_ml)}</span>
              </Button>
            ))}
            <Button
              size="sm"
              variant="secondary"
              onClick={() =>
                void enterStranger(
                  0,
                  "Entered with no shape. Nothing will measure a pour against it."
                )
              }
            >
              A glass, shape unknown
            </Button>
          </div>

          <AlertDialogFooter>
            <AlertDialogCancel>Skip this one</AlertDialogCancel>
            <Button
              variant="ghost"
              onClick={() => {
                enterAll.current = -1;
                setStranger(null);
              }}
            >
              Skip every tag it does not know
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* A glass the machine already knows, tapped while a shape is being
          added. Offered rather than refused: these are the glasses entered
          before shapes existed, and they have pours behind them. */}
      <AlertDialog open={reshaping !== null} onOpenChange={(open) => !open && setReshaping(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {reshaping?.label ? `Glass ${reshaping.label}` : "That glass"} is already entered
            </AlertDialogTitle>
            <AlertDialogDescription>
              Make it {addingShape?.name}, {units.volume(addingShape?.capacity_ml ?? 0)}? It keeps
              its tag and every drink poured into it.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Leave it</AlertDialogCancel>
            <Button
              variant="secondary"
              onClick={() => {
                reshapeAll.current = true;
                const glass = reshaping;
                setReshaping(null);
                if (glass && addingShape) {
                  act(() => reshape(glass, addingShape.id), "Updated. The rest will follow.");
                }
              }}
            >
              Update every one I tap
            </Button>
            <AlertDialogAction
              onClick={() => {
                const glass = reshaping;
                setReshaping(null);
                if (glass && addingShape) act(() => reshape(glass, addingShape.id), "Updated");
              }}
            >
              Update it
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <AlertDialog open={removing !== null} onOpenChange={(open) => !open && setRemoving(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Remove {removing?.label || "this glass"}?</AlertDialogTitle>
            <AlertDialogDescription>
              Only for a tag entered by mistake. The drinks poured into it will stop pointing at any
              glass at all — retiring keeps them.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              onClick={() =>
                removing &&
                act(() => deleteGlass(removing.id), "Glass removed").then(() => setRemoving(null))
              }
            >
              Remove
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </PageShell>
  );
}
