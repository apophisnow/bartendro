import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { fetchBarBac, fetchUsers, createUser, saveUser, deleteUser } from "@/api";
import { useAuth } from "@/context/AuthContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useUnits } from "@/hooks/useUnits";
import { band } from "@/lib/bac";
import { formatBac } from "@/lib/units";
import { SEXES } from "@/types";
import type { Role, Sex, UserAccount, UserBac } from "@/types";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import Avatar from "@/components/Avatar";
import { Input } from "@/components/ui/input";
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
import { KeyRound, Pencil, Trash2, UserPlus, Wine } from "lucide-react";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";

/**
 * Who can log in, and what each of them may do.
 *
 * This replaces one username and one password kept in the options table, in
 * plain text, shared by everyone who worked the bar and changed by telling them
 * all the new one.
 *
 * Three roles. An admin runs the bar. A staff member works it. A guest is
 * authenticated without being authorised -- being known is the whole point, so
 * the machine can log what they poured and show them their own evening.
 */

const ROLES: { value: Role; title: string; detail: string }[] = [
  { value: "admin", title: "Admin", detail: "Runs the bar: recipes, hardware, settings, people." },
  { value: "staff", title: "Staff", detail: "Works the bar: pours, cleans, calibrates, reports." },
  { value: "guest", title: "Guest", detail: "Drinks at the bar. Their pours are logged to them." },
];

function since(stamp: number): string {
  const days = Math.floor((Date.now() / 1000 - stamp) / 86400);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  if (days < 30) return `${days} days ago`;
  return new Date(stamp * 1000).toLocaleDateString();
}

/**
 * When somebody was last here, in words.
 *
 * 0 means they have never turned up: an account entered on this page for
 * somebody who has not walked in yet. Worth saying plainly, because it is the
 * only thing that tells an account in use from one made months ago and
 * forgotten -- and it used to say "seen today" about both.
 */
function seenPhrase(stamp: number): string {
  return stamp ? `seen ${since(stamp)}` : "never seen";
}

interface Draft {
  id: number | null;
  name: string;
  role: Role;
  password: string;
  hadPassword: boolean;
  pin: string;
  hadPin: boolean;
  /** As typed, in whatever unit is being shown. "" is not given. */
  weight: string;
  sex: Sex;
}

const BLANK: Draft = {
  id: null,
  name: "",
  role: "guest",
  password: "",
  hadPassword: false,
  pin: "",
  hadPin: false,
  weight: "",
  sex: "",
};

export default function PeoplePage() {
  const { session } = useAuth();
  const { options: display } = useDisplayOptions();
  const units = useUnits();
  const [people, setPeople] = useState<UserAccount[] | null>(null);
  const [drunk, setDrunk] = useState<Map<number, UserBac>>(new Map());
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saving, setSaving] = useState(false);
  const [removing, setRemoving] = useState<UserAccount | null>(null);

  const load = useCallback(() => {
    fetchUsers()
      .then(setPeople)
      .catch((err) => toast.error((err as Error).message));
  }, []);

  useEffect(load, [load]);

  // Not while a row is being edited -- that is a form, and a form somebody is
  // typing into is theirs until they save it.
  useLiveRefresh(load, !draft && !removing);

  /**
   * How drunk the machine thinks each of them is.
   *
   * Only for people it has actually poured for today, so most of the list has
   * nothing against it -- which is the point. Failing quietly: a people page
   * that will not load because a guess would not is a worse page.
   */
  useEffect(() => {
    if (!display.show_bac) return;
    fetchBarBac()
      .then((rows) => setDrunk(new Map(rows.map((r) => [r.user_id, r]))))
      .catch(() => undefined);
  }, [display.show_bac]);

  // The last administrator cannot be demoted or removed: there would be nobody
  // left who could put one back. The machine refuses either way -- this only
  // stops the button being offered.
  const admins = useMemo(() => (people ?? []).filter((p) => p.role === "admin").length, [people]);
  const lastAdmin = (person: UserAccount) => person.role === "admin" && admins <= 1;

  const save = async () => {
    if (!draft) return;
    const name = draft.name.trim();
    if (!name) return toast.error("They need a name");

    setSaving(true);
    try {
      // A blank password is left out rather than sent: the machine never gives
      // the current one back, so blank means untouched, not cleared.
      const typed = Number(draft.weight);
      const body = {
        name,
        role: draft.role,
        ...(draft.password ? { password: draft.password } : {}),
        // Same rule as the password: blank is untouched, not cleared. The
        // machine never gives either back, so a screen cannot tell the two
        // apart without being told.
        ...(draft.pin ? { pin: draft.pin } : {}),
        weight_lb: typed > 0 ? units.fromWeight(typed) : 0,
        sex: draft.sex,
      };
      if (draft.id === null) await createUser(body);
      else await saveUser(draft.id, body);
      toast.success(draft.id === null ? `${name} added` : `${name} saved`);
      setDraft(null);
      load();
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const remove = async () => {
    if (!removing) return;
    try {
      await deleteUser(removing.id);
      toast.success(`${removing.name} removed`);
      load();
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setRemoving(null);
    }
  };

  if (!people) {
    return <Waiting />;
  }

  return (
    <PageShell title="People">
      <Button className="w-full" onClick={() => setDraft({ ...BLANK })}>
        <UserPlus className="mr-2 h-4 w-4" />
        Add someone
      </Button>

      {/* Said out loud rather than left to be worked out from an icon: until
          somebody claims one of these, the name is the whole of what stands
          between the account and whoever types it. That is the price of not
          having to invent a password for somebody who has not arrived, and an
          administrator should be able to see what it is costing them. */}
      {people.some((p) => p.awaiting_setup) && (
        <p className="bg-card rounded-md border border-dashed px-3 py-2 text-xs text-muted-foreground">
          Some accounts are waiting to be set up. Whoever gets to the login first and types that
          name chooses the password — so tell the person it is for, and give an account a password
          here if it is going to be sitting unclaimed for a while.
        </p>
      )}

      {drunk.size > 0 && (
        <p className="bg-card rounded-md border border-dashed px-3 py-2 text-xs text-muted-foreground">
          The figures below are guesses from what this machine poured — not from what anybody drank,
          and not from anything they had elsewhere. They are for the bar's own sense of how the
          evening is going, and are no basis for telling anybody they can drive.
        </p>
      )}

      {ROLES.map(({ value, title, detail }) => {
        const group = people.filter((p) => p.role === value);
        if (group.length === 0) return null;
        return (
          <Card key={value}>
            <CardHeader>
              <CardTitle className="text-lg">{title}</CardTitle>
              <p className="text-xs text-muted-foreground">{detail}</p>
            </CardHeader>
            <CardContent className="space-y-2">
              {group.map((person) => (
                <div
                  key={person.id}
                  className="bg-card flex items-center gap-3 rounded-lg border p-3"
                >
                  <Avatar name={person.name} photo={person.photo} size={36} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium">
                      {person.name}
                      {person.id === session.user_id && (
                        <span className="ml-2 text-xs font-normal text-muted-foreground">you</span>
                      )}
                    </span>
                    <span className="flex items-center gap-2 text-xs text-muted-foreground">
                      {person.awaiting_setup ? (
                        <UserPlus className="h-3 w-3" />
                      ) : person.has_password ? (
                        <KeyRound className="h-3 w-3" />
                      ) : (
                        <Wine className="h-3 w-3" />
                      )}
                      {person.awaiting_setup
                        ? "waiting to be set up"
                        : person.has_password
                          ? "password set"
                          : "known by their glass"}
                      {person.has_pin && " · PIN set"}
                      <span aria-hidden>·</span>
                      {/* "never seen", not "seen never" -- the word order has
                          to change with the case, so the whole phrase comes
                          from one place. */}
                      {seenPhrase(person.last_seen)}
                    </span>
                    {/* A guess, and labelled as one on the row rather than
                        explained once in a footnote nobody scrolls to. */}
                    {drunk.has(person.id) && (
                      <span className="flex items-center gap-1.5 text-xs">
                        <span
                          className={`font-semibold tabular-nums ${band(drunk.get(person.id)!.bac).tone}`}
                        >
                          ~{formatBac(drunk.get(person.id)!.bac)}
                        </span>
                        <span className="text-muted-foreground">
                          est. after {drunk.get(person.id)!.drinks.toFixed(1)} drinks
                          {drunk.get(person.id)!.assumed_weight && ", assumed build"}
                        </span>
                      </span>
                    )}
                    {person.email && (
                      <span className="block truncate text-xs text-muted-foreground">
                        {person.email}
                      </span>
                    )}
                  </span>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Edit ${person.name}`}
                    onClick={() =>
                      setDraft({
                        id: person.id,
                        name: person.name,
                        role: person.role,
                        password: "",
                        hadPassword: person.has_password,
                        pin: "",
                        hadPin: person.has_pin,
                        weight: person.weight_lb ? String(units.toWeight(person.weight_lb)) : "",
                        sex: person.sex,
                      })
                    }
                  >
                    <Pencil className="h-4 w-4" />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove ${person.name}`}
                    disabled={person.id === session.user_id || lastAdmin(person)}
                    onClick={() => setRemoving(person)}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              ))}
            </CardContent>
          </Card>
        );
      })}

      {draft && (
        <AlertDialog open onOpenChange={(open) => !open && setDraft(null)}>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>{draft.id === null ? "Add someone" : draft.name}</AlertDialogTitle>
            </AlertDialogHeader>
            <div className="space-y-4">
              <label className="block space-y-1">
                <span className="text-sm font-medium">Name</span>
                <Input
                  value={draft.name}
                  autoFocus
                  onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                />
              </label>

              <fieldset className="space-y-1">
                <legend className="text-sm font-medium">Role</legend>
                <div className="grid grid-cols-3 gap-2">
                  {ROLES.map(({ value, title }) => (
                    <Button
                      key={value}
                      type="button"
                      variant={draft.role === value ? "default" : "secondary"}
                      disabled={
                        // Demoting the last admin would leave nobody who could
                        // put one back.
                        draft.role === "admin" && value !== "admin" && admins <= 1
                      }
                      onClick={() => setDraft({ ...draft, role: value })}
                    >
                      {title}
                    </Button>
                  ))}
                </div>
                <p className="text-xs text-muted-foreground">
                  {ROLES.find((r) => r.value === draft.role)?.detail}
                </p>
              </fieldset>

              <div className="flex gap-3">
                <label className="block flex-1 space-y-1">
                  <span className="text-sm font-medium">Weight</span>
                  <div className="flex items-center gap-2">
                    <Input
                      type="number"
                      inputMode="decimal"
                      min={0}
                      value={draft.weight}
                      placeholder="not given"
                      aria-label={`Weight, in ${units.weightUnit}`}
                      onChange={(e) => setDraft({ ...draft, weight: e.target.value })}
                    />
                    <span className="text-xs text-muted-foreground">{units.weightUnit}</span>
                  </div>
                </label>
                <fieldset className="flex-1 space-y-1">
                  <legend className="text-sm font-medium">Sex</legend>
                  <div className="grid grid-cols-3 gap-1">
                    {SEXES.map((option) => (
                      <Button
                        key={option.value}
                        type="button"
                        size="sm"
                        variant={draft.sex === option.value ? "default" : "secondary"}
                        onClick={() => setDraft({ ...draft, sex: option.value })}
                      >
                        {option.label}
                      </Button>
                    ))}
                  </div>
                </fieldset>
              </div>
              <p className="text-xs text-muted-foreground">
                Both feed the blood-alcohol estimate and nothing else. Left blank, it assumes an
                average build and says so.
              </p>

              <label className="block space-y-1">
                <span className="text-sm font-medium">Password</span>
                <Input
                  type="password"
                  autoComplete="new-password"
                  placeholder={draft.hadPassword ? "unchanged" : "none"}
                  value={draft.password}
                  onChange={(e) => setDraft({ ...draft, password: e.target.value })}
                />
                <span className="block text-xs text-muted-foreground">
                  {draft.role === "guest"
                    ? "Optional, and not offered to guests any more — they use a PIN. Kept for anyone who already had one."
                    : draft.hadPassword
                      ? "Left blank, whatever they have now is kept."
                      : "Leave it blank to let them choose their own the first time they log in. Until they do, anybody who knows the name can."}
                </span>
              </label>

              <label className="block space-y-1">
                <span className="text-sm font-medium">PIN</span>
                <Input
                  type="password"
                  inputMode="numeric"
                  autoComplete="off"
                  placeholder={draft.hadPin ? "unchanged" : "none"}
                  value={draft.pin}
                  onChange={(e) => setDraft({ ...draft, pin: e.target.value })}
                />
                <span className="block text-xs text-muted-foreground">
                  {draft.role === "guest"
                    ? "Guards their own figures and details. Pouring never asks for it."
                    : "What makes a wristband a login: the band says who, the PIN proves it. Without one, tapping their band does nothing."}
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

      <AlertDialog open={removing !== null} onOpenChange={(open) => !open && setRemoving(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Remove {removing?.name}?</AlertDialogTitle>
            <AlertDialogDescription>
              They will not be able to log in again. What they poured stays in the history, with
              nobody's name on it.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={remove}>Remove</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </PageShell>
  );
}
