import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { CupSoda, Trash2, Watch } from "lucide-react";
import { listTags, enrolBand, retireTag, fetchUsers, watchScans } from "@/api";
import type { Tag, UserAccount } from "@/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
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

/**
 * Every number this bar answers to, and what each one means.
 *
 * Two things live here that live nowhere else. A staff wristband can only be
 * handed over by somebody who already works here -- a guest claims their own by
 * typing a name, and staff cannot, because a tag must not be a way round a
 * password. And retiring is how a tag stops answering without taking its
 * history with it: the drinks poured into a broken glass still happened.
 *
 * Retiring also lets the number go. A sticker peeled off one thing can be put
 * on another, which is the ordinary case rather than an edge one.
 */
export default function TagsPage() {
  const [tags, setTags] = useState<Tag[]>([]);
  const [people, setPeople] = useState<UserAccount[]>([]);
  const [uid, setUid] = useState("");
  const [wearer, setWearer] = useState<number>(0);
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

  // A tag held against the reader fills the box, so nobody types a number off
  // the side of a wristband.
  useEffect(() => watchScans(setUid), []);

  const hand = async () => {
    if (!uid.trim()) return toast.error("Hold the band against the reader");
    if (!wearer) return toast.error("Say whose it is");
    try {
      await enrolBand(uid.trim(), wearer);
      const who = people.find((p) => p.id === wearer);
      toast.success(`${who?.name ?? "They"} have a band`);
      setUid("");
      setWearer(0);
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
      toast.success("That tag stops answering");
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  // Somebody who cannot log in by band is not worth offering one to, which the
  // server also refuses -- said here so the refusal is not a surprise.
  const bandable = people.filter((p) => p.role === "guest" || p.has_pin);

  return (
    <div className="mx-auto max-w-2xl space-y-6 p-4">
      <h1 className="text-2xl font-bold">Tags</h1>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Hand somebody a wristband</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-muted-foreground">
            Staff cannot claim a band themselves — a tag must not be a way round a password — so
            this is how they get one. They need a PIN first: the band says who, and the PIN proves
            it.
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

          <label className="block space-y-1">
            <span className="text-sm font-medium">Whose</span>
            <select
              className="border-input h-9 w-full rounded-md border bg-transparent px-3 text-base"
              value={wearer}
              onChange={(e) => setWearer(Number(e.target.value))}
            >
              <option value={0}>Pick somebody</option>
              {bandable.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                  {p.role !== "guest" ? ` (${p.role})` : ""}
                </option>
              ))}
            </select>
          </label>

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
          {tags.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Nothing yet. A glass gets its tag on the glassware page; a band gets one above.
            </p>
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
                  <p className="text-muted-foreground text-xs">
                    {tag.kind === "band"
                      ? `${tag.user_name || "nobody"}'s wristband`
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
    </div>
  );
}
