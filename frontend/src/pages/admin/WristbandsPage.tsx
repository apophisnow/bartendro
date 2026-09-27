import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Trash2, Watch } from "lucide-react";
import { listTags, enrolBand, retireTag, fetchUsers, watchScans } from "@/api";
import type { Tag, UserAccount } from "@/types";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input, FIELD_CLASS } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
import ReaderSwitch from "@/components/ReaderSwitch";
import PageShell from "@/components/PageShell";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";

/**
 * Handing out wristbands, and taking them back.
 *
 * A tab rather than a settings page, because this is work done at the bar all
 * evening: somebody arrives and wants a band, somebody loses one, one gets cut
 * off at the end of the night. Staff do it. It used to sit under Admin with
 * the switch that decides wristbands exist at all, which is a thing set once
 * and then left alone -- see the Tags page, which is where that lives now.
 *
 * **A band is an identifier.** It says who, the way a name badge does, and it
 * says nothing about what that person may do. What follows from being
 * identified belongs to the account: a guest's band simply logs them in, and a
 * staff band is followed by the PIN that proves it is theirs, because a tag's
 * number is readable by any phone that gets near it.
 *
 * **Which is why staff are given one rather than claiming one.** A guest claims
 * a band by typing a name into the welcome screen, and a name is not evidence
 * of anything. If that path reached a staff account the band would be the whole
 * of the proof. So somebody already behind the bar holds the band against the
 * reader and says whose it is.
 */
export default function WristbandsPage() {
  const { isAdmin } = useAuth();
  const [tags, setTags] = useState<Tag[]>([]);
  const [people, setPeople] = useState<UserAccount[]>([]);
  const [uid, setUid] = useState("");
  const [wearer, setWearer] = useState<number>(0);
  const [pin, setPin] = useState("");
  const [losing, setLosing] = useState<Tag | null>(null);

  const load = useCallback(() => {
    listTags()
      .then(setTags)
      .catch((err) => toast.error((err as Error).message));
    fetchUsers()
      .then(setPeople)
      .catch(() => {
        // The list of people is a convenience here, not the point of the page.
      });
  }, []);

  useEffect(load, [load]);

  useLiveRefresh(load);

  // A tag held against the reader fills the box, so nobody types a number off
  // the side of a wristband.
  useEffect(() => watchScans(setUid, "staff"), []);

  const chosen = people.find((p) => p.id === wearer) ?? null;
  /**
   * Staff whose account cannot yet be proved.
   *
   * Their band would identify somebody with no way to show it is theirs, so
   * tapping it does nothing. Asked for here, at the moment it matters, rather
   * than refused and left for somebody to discover at the reader.
   */
  const needsPin = Boolean(chosen && chosen.role !== "guest" && !chosen.has_pin);

  const hand = async () => {
    if (!uid.trim()) return toast.error("Hold the band against the reader");
    if (!wearer) return toast.error("Say whose it is");
    if (needsPin && !pin.trim()) return toast.error(`${chosen?.name} needs a PIN first`);
    try {
      await enrolBand(uid.trim(), wearer, needsPin ? pin.trim() : "");
      toast.success(`${chosen?.name ?? "They"} have a band`);
      setUid("");
      setWearer(0);
      setPin("");
      load();
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  const retire = async (tag: Tag) => {
    try {
      await retireTag(tag.id);
      setLosing(null);
      load();
      toast.success("That band stops answering");
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  const bands = tags.filter((t) => t.kind === "band");

  return (
    <PageShell title="Wristbands" width="wide">
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Hand somebody a wristband</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-muted-foreground">
            A band says who somebody is and nothing about what they may do — the same for a guest
            and for an administrator. A guest's band simply logs them in; a staff band is followed
            by the PIN that proves it is theirs, because anybody's phone can read the number off it.
          </p>
          <p className="text-sm text-muted-foreground">
            Staff are given a band rather than claiming one. Claiming means typing a name at the
            welcome screen, and a name is not evidence — so somebody already behind the bar does it
            here instead.
          </p>

          <label className="block space-y-1">
            <span className="text-sm font-medium">The band</span>
            <Input
              value={uid}
              onChange={(e) => setUid(e.target.value)}
              placeholder="Hold it against the reader"
              className="font-mono"
            />
          </label>

          <ReaderSwitch />

          <label className="block space-y-1">
            <span className="text-sm font-medium">Whose</span>
            <select
              className={FIELD_CLASS}
              value={wearer}
              onChange={(e) => {
                setWearer(Number(e.target.value));
                setPin("");
              }}
            >
              <option value={0}>Pick somebody</option>
              {people.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                  {p.role !== "guest" ? ` (${p.role})` : ""}
                </option>
              ))}
            </select>
          </label>

          {needsPin &&
            (isAdmin ? (
              <label className="block space-y-1">
                <span className="text-sm font-medium">A PIN for {chosen?.name}</span>
                <Input
                  type="password"
                  inputMode="numeric"
                  autoComplete="off"
                  value={pin}
                  onChange={(e) => setPin(e.target.value)}
                  placeholder="four digits or so"
                />
                <span className="block text-xs text-muted-foreground">
                  {chosen?.name} has none yet, so their band would name an account they could not
                  prove was theirs. Set one here and the band works from the first tap. They can
                  change it on their own account page.
                </span>
              </label>
            ) : (
              <p className="bg-card rounded-md border border-dashed px-3 py-2 text-xs text-muted-foreground">
                {chosen?.name} has no PIN yet, so a band would name an account they could not prove
                was theirs. An administrator has to set the first one — giving somebody a PIN is
                granting a way into their account, which is not a thing to hand out along with a
                wristband.
              </p>
            ))}

          <Button className="w-full" onClick={() => void hand()}>
            Hand it over
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">In use</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {bands.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Nobody is wearing one. Hand one over above.
            </p>
          ) : (
            bands.map((tag) => (
              <div key={tag.id} className="flex items-center gap-3 rounded-md border p-3">
                <Watch className="text-muted-foreground h-5 w-5 shrink-0" aria-hidden />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">{tag.user_name || "nobody"}</p>
                  <p className="text-muted-foreground truncate font-mono text-xs">{tag.uid}</p>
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

      <AlertDialog open={losing !== null} onOpenChange={(open) => !open && setLosing(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Retire {losing?.user_name || losing?.uid}'s band?</AlertDialogTitle>
            <AlertDialogDescription>
              It stops answering, and the drinks poured while it was theirs keep their name. The
              number goes back into circulation, so the same band can be handed to somebody else.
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
