import { detailModalEnabled, setDetailModal } from "@/lib/detailModal";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import {
  backgroundFromUrl,
  clearBackground,
  fetchDrinks,
  fetchIngredients,
  uploadBackground,
} from "@/api";
import { useLiveOptions } from "@/hooks/useLiveOptions";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { SwitchRow, NumberRow, ChoiceRow, ColorRow, SaveStatus } from "@/components/OptionRows";
import { Image as ImageIcon, Link2, Ruler } from "lucide-react";
import type { Drink, Ingredient } from "@/types";
import Waiting from "@/components/Waiting";
import PageShell from "@/components/PageShell";
import { Input, FIELD_CLASS } from "@/components/ui/input";
import { cn } from "@/lib/utils";

/**
 * Everything the bar decides about the people standing in front of it.
 *
 * These were seven cards scattered down the Settings page between the liquid
 * level sensors and the restart button -- what the welcome screen asks for,
 * whether anybody is shown how drunk they are, who may pour at all, the
 * picture behind the menu, the joke button. One question runs through all of
 * them ("what is it like to walk up to this machine") and none of them is
 * about the machine, which is what the rest of that page is for.
 *
 * The drinks themselves are still the Menu tab: sizes and what a guest may
 * choose are worked during a party, and this is set before one.
 */
export default function ExperiencePage() {
  const { options, loading, saving, savedAt, commit, update, reload } = useLiveOptions();
  // The picture is the one setting on this page that is not written through
  // the options endpoint, so it is the one the hook cannot refresh for us. The
  // screen behind this card is drawing the old background until it does.
  const { reload: reloadDisplay } = useDisplayOptions();
  const [modal, setModal] = useState(detailModalEnabled);
  const [papering, setPapering] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const [showUrl, setShowUrl] = useState(false);
  const [urlValue, setUrlValue] = useState("");

  // Both ways in end the same: the machine has the picture, and two sets of
  // options are a fetch behind until they are read back -- this page's, for
  // the preview and the darken and blur rows, and every screen's, for the
  // background itself.
  const papered = async (put: () => Promise<unknown>, done: string) => {
    setPapering(true);
    try {
      await put();
      await Promise.all([reload(), reloadDisplay()]);
      toast.success(done);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setPapering(false);
    }
  };

  const fetchPicture = async () => {
    const address = urlValue.trim();
    if (!address) return;
    await papered(async () => {
      await backgroundFromUrl(address);
      setUrlValue("");
      setShowUrl(false);
    }, "Background set");
  };

  if (loading) {
    return <Waiting />;
  }
  if (!options) return null;

  return (
    <PageShell title="UI and Guest Experience">
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">What this machine is called</CardTitle>
          <p className="text-xs text-muted-foreground">
            The heading at the top of every screen, and the name in the browser tab. Worth setting
            for a bar running two of them, which otherwise has two machines with the same name over
            both and no way to tell which is which but walking over to one.
          </p>
        </CardHeader>
        <CardContent>
          <Input
            value={options.machine_name}
            aria-label="What this machine is called"
            placeholder="Bender 9000"
            onChange={(e) => update("machine_name", e.target.value)}
            onBlur={(e) => commit("machine_name", e.target.value)}
          />
          <p className="pt-2 text-xs text-muted-foreground">
            Left blank, it goes back to calling itself Bender 9000 — an empty heading reads as a
            broken screen rather than as a choice.
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Units and money</CardTitle>
          <p className="text-xs text-muted-foreground">
            Volumes are stored in millilitres whatever this says, so switching changes nothing the
            machine pours. Weights follow it: pounds with ounces, kilos with millilitres.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <span className="inline-flex items-center gap-1 text-sm">Show volumes in</span>
            </div>
            <div className="flex shrink-0 gap-2">
              {[
                { metric: false, label: "oz" },
                { metric: true, label: "ml" },
              ].map((choice) => (
                <Button
                  key={choice.label}
                  type="button"
                  size="sm"
                  variant={options.metric === choice.metric ? "default" : "secondary"}
                  onClick={() => commit("metric", choice.metric)}
                >
                  <Ruler className="mr-1.5 h-3.5 w-3.5" />
                  {choice.label}
                </Button>
              ))}
            </div>
          </div>
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <span className="inline-flex items-center gap-1 text-sm">Currency</span>
            </div>
            <input
              type="text"
              maxLength={3}
              value={options.currency_symbol}
              aria-label="Currency symbol"
              onChange={(e) => update("currency_symbol", e.target.value)}
              onBlur={(e) => commit("currency_symbol", e.target.value || "$")}
              className={cn(FIELD_CLASS, "w-16 shrink-0 text-center")}
            />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Who may pour</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <SwitchRow
            label="Require login to dispense"
            checked={options.must_login_to_dispense}
            onChange={(v) => commit("must_login_to_dispense", v)}
          />
          <NumberRow
            label="Log a guest out after"
            unit="seconds"
            hint="0 never does. Staff are unaffected."
            value={options.guest_idle_seconds}
            onChange={(v) => update("guest_idle_seconds", v)}
            onCommit={(v) => commit("guest_idle_seconds", v)}
          />
          {/* The other half of the same question, which was on the Screens
              page -- a policy filed under device management, so an operator
              locking a machine down had to find two pages. */}
          <SwitchRow
            label="Only paired screens may pour"
            hint="Staff and admins still reach everything from anywhere, so this cannot lock you out."
            checked={options.devices_must_be_paired}
            onChange={(v) => commit("devices_must_be_paired", v)}
          />
          <SwitchRow
            label="Guests can add their own glass"
            checked={options.guests_may_add_glasses}
            onChange={(v) => commit("guests_may_add_glasses", v)}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Data collection &amp; privacy</CardTitle>
          <p className="text-xs text-muted-foreground">
            What the welcome screen asks when somebody taps a glass. A name is always asked; the
            rest is optional, and nothing is ever sent to an address or a number.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          <SwitchRow
            label="Ask for a photo"
            hint="Taken at the tablet."
            checked={options.ask_for_photo}
            onChange={(v) => commit("ask_for_photo", v)}
          />
          <SwitchRow
            label="Ask for an email address"
            checked={options.ask_for_email}
            onChange={(v) => commit("ask_for_email", v)}
          />
          <SwitchRow
            label="Ask for a phone number"
            checked={options.ask_for_phone}
            onChange={(v) => commit("ask_for_phone", v)}
          />
          <SwitchRow
            label="Offer a PIN"
            hint="Pouring never asks for it."
            checked={options.ask_for_pin}
            onChange={(v) => commit("ask_for_pin", v)}
          />
          <SwitchRow
            label="Show guest names on dashboard"
            checked={options.wall_shows_names}
            onChange={(v) => commit("wall_shows_names", v)}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Blood alcohol</CardTitle>
          <p className="text-xs text-muted-foreground">
            A rough guess at how drunk somebody is, from what this machine has poured them —
            arithmetic on the log, not a measurement. Admins see the whole bar on the People page;
            everybody else sees only their own.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          <SwitchRow
            label={'Offer "Show my BAC"'}
            hint="Falls back to an average build, and says so."
            checked={options.show_bac}
            onChange={(v) => commit("show_bac", v)}
          />
          {/* Under this heading rather than with the rest of the form, because
              these two are only ever asked for the number above -- and a bar
              that has switched it off has no reason to ask at all. */}
          <SwitchRow
            label="Ask for a weight"
            hint="Skipped, it assumes 140 lb."
            checked={options.ask_for_weight}
            onChange={(v) => commit("ask_for_weight", v)}
          />
          <SwitchRow
            label="Ask for a sex"
            hint="Skipped, it assumes male."
            checked={options.ask_for_sex}
            onChange={(v) => commit("ask_for_sex", v)}
          />
          {/* Warn first, refuse second, which is also the order they are read
              in. Both are independent: a bar may set either, or both, and 0
              switches one off. */}
          <NumberRow
            label="Warn a guest at"
            hint="Told the figure and served anyway. 0 says nothing."
            step={0.01}
            value={options.bac_warn}
            onChange={(v) => update("bac_warn", v)}
            onCommit={(v) => commit("bac_warn", v)}
          />
          <NumberRow
            label="Stop serving a guest at"
            hint="0 never refuses. Guests only -- staff are never locked out mid-service."
            step={0.01}
            value={options.bac_cutoff}
            onChange={(v) => update("bac_cutoff", v)}
            onCommit={(v) => commit("bac_cutoff", v)}
          />
          {/* Both of these are about what a cutoff does, so neither is shown
              where there is no cutoff to do it. */}
          {options.bac_cutoff > 0 && (
            <>
              {/* One control rather than a switch and a second switch about
                  whether to mention it: three arrangements are three states,
                  and a control that can only be in one of them needs no
                  sentence explaining which of two flags wins.

                  "Quietly" pours and says only that something poured. It
                  never claims the drink asked for was made -- see
                  options.py. */}
              <ChoiceRow
                label="When a guest is cut off"
                value={(options.cutoff_pour ?? "no") as "no" | "told" | "quiet"}
                choices={[
                  { value: "no", label: "Just refuse" },
                  { value: "told", label: "Pour, and say so" },
                  { value: "quiet", label: "Pour, quietly" },
                ]}
                onChange={(v) => commit("cutoff_pour", v)}
              />

              {options.cutoff_pour !== "no" && (
                <InsteadRow
                  value={String(options.cutoff_pour_choice ?? "")}
                  onChange={(v) => commit("cutoff_pour_choice", v)}
                />
              )}
            </>
          )}

          {/* The one arrangement where a setting does nothing, said where it
              is set rather than left to be discovered. Not prevented: both
              numbers are the bar's, and somebody halfway through changing the
              pair should not be argued with. */}
          {options.bac_warn > 0 &&
            options.bac_cutoff > 0 &&
            options.bac_warn >= options.bac_cutoff && (
              <p className="bg-card rounded-md border border-dashed px-3 py-2 text-xs text-muted-foreground">
                The warning sits at or above the cutoff, so nobody will ever see it — they are
                refused first.
              </p>
            )}
          {!options.show_bac && (options.ask_for_weight || options.ask_for_sex) && (
            <p className="bg-card rounded-md border border-dashed px-3 py-2 text-xs text-muted-foreground">
              Nothing is showing the estimate, so these two are being collected and never used.
            </p>
          )}
        </CardContent>
      </Card>

      {/* The switch that turns the button on used to live on the Menu page
          and the joke that rides on it lived here, two sections apart, so
          turning the joke on did nothing visible and nothing said why. */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">I'm feeling lucky</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <SwitchRow
            label={'Offer "Feeling lucky"'}
            hint="Pours a random drink or shot straight away, with no confirmation."
            checked={options.show_feeling_lucky}
            onChange={(v) => commit("show_feeling_lucky", v)}
          />
          {options.show_feeling_lucky && (
            <>
              <SwitchRow
                label="Bill Murray"
                hint="When Bill Murray hands you a shot of tequila, you're drinking a damn shot of tequila!"
                checked={options.bill_murray}
                onChange={(v) => commit("bill_murray", v)}
              />
              {options.bill_murray && (
                <NumberRow
                  label="Bill Murray chance"
                  unit="%"
                  hint="How often a lucky press pours tequila instead."
                  value={options.bill_murray_chance}
                  onChange={(v) => update("bill_murray_chance", v)}
                  onCommit={(v) => commit("bill_murray_chance", v)}
                />
              )}
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Appearance</CardTitle>
          <p className="text-xs text-muted-foreground">
            What the machine looks like. A picture behind the drinks menu, darkened and blurred so
            the drinks stay readable, and the colour everything else is drawn in.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          <SwitchRow
            label="Open drink details in a modal"
            hint="Experimental. Applies only to this browser."
            checked={modal}
            onChange={(enabled) => {
              try {
                setDetailModal(enabled);
                setModal(enabled);
              } catch {
                toast.error("This browser blocked saving the preference.");
              }
            }}
          />
          <input
            ref={picker}
            type="file"
            accept="image/*"
            className="hidden"
            onChange={async (e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (!file) return;
              await papered(() => uploadBackground(file), "Background set");
            }}
          />
          {options.background_image && (
            <div
              className="h-28 w-full rounded-md border bg-cover bg-center"
              style={{ backgroundImage: `url(${JSON.stringify(options.background_image)})` }}
              aria-label="The picture currently behind the menu"
            />
          )}
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              className="flex-1"
              disabled={papering}
              onClick={() => picker.current?.click()}
            >
              <ImageIcon className="mr-2 h-4 w-4" />
              {options.background_image ? "Replace" : "Upload a picture"}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={papering}
              onClick={() => setShowUrl((v) => !v)}
              aria-label="Use a web address"
              title="Use a web address"
            >
              <Link2 className="h-4 w-4" />
            </Button>
            {options.background_image && (
              <Button
                variant="ghost"
                size="sm"
                disabled={papering}
                onClick={() => papered(clearBackground, "Back to plain")}
              >
                Remove
              </Button>
            )}
          </div>

          {showUrl && (
            <div className="flex gap-2">
              <Input
                autoFocus
                value={urlValue}
                aria-label="The web address of a picture"
                placeholder="https://..."
                className="h-8 text-xs"
                onChange={(e) => setUrlValue(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") fetchPicture();
                  if (e.key === "Escape") setShowUrl(false);
                }}
              />
              <Button size="sm" disabled={papering || !urlValue.trim()} onClick={fetchPicture}>
                {papering ? "..." : "Fetch"}
              </Button>
            </div>
          )}

          {options.background_image && (
            <>
              <NumberRow
                label="Darken"
                unit="%"
                value={options.background_darken}
                onChange={(v) => update("background_darken", v)}
                onCommit={(v) => commit("background_darken", v)}
              />
              <NumberRow
                label="Blur"
                unit="px"
                value={options.background_blur}
                onChange={(v) => update("background_blur", v)}
                onCommit={(v) => commit("background_blur", v)}
              />
            </>
          )}

          {/* Outside the picture's block on purpose. The other two only mean
              something once there is a photograph to darken and blur; this one
              works against a plain colour too, and a bar may well want it
              before it has chosen a picture. */}
          <ColorRow
            label="Colour"
            hint="Buttons, the focus ring and the pour chart."
            value={options.primary_color}
            fallback="#3b82f6"
            onChange={(v) => update("primary_color", v)}
            onCommit={(v) => commit("primary_color", v)}
          />
          <NumberRow
            label="Card opacity"
            unit="%"
            hint="Applies to every screen, this one included."
            value={options.card_opacity}
            onChange={(v) => update("card_opacity", v)}
            onCommit={(v) => commit("card_opacity", v)}
          />
        </CardContent>
      </Card>

      <SaveStatus saving={saving} savedAt={savedAt} />
    </PageShell>
  );
}

/**
 * What a cut-off guest gets instead: one bottle, or one recipe.
 *
 * Both in one list, because it is one decision. A bottle fills the glass in
 * front of them; a recipe is made at its own size, so a bar can answer a
 * refused cocktail with a Shirley Temple rather than with a glass of water.
 *
 * Only what has no alcohol in it is offered. Something stronger would be
 * refused by the cutoff it is standing in for -- see `pourable_when_cutoff` --
 * so offering it here would be offering a setting that cannot work.
 */
function InsteadRow({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const [drinks, setDrinks] = useState<Drink[]>([]);
  const [ingredients, setIngredients] = useState<Ingredient[]>([]);

  useEffect(() => {
    fetchDrinks({ all: true })
      .then(setDrinks)
      .catch(() => undefined);
    fetchIngredients()
      .then(setIngredients)
      .catch(() => undefined);
  }, []);

  const soft = ingredients.filter((i) => (i.abv ?? 0) <= 0);
  // A recipe qualifies the same way the pour itself does: every line of it.
  const virgin = drinks.filter(
    (d) => d.ingredients.length > 0 && d.ingredients.every((line) => (line.abv ?? 0) <= 0)
  );

  return (
    <div className="flex items-start justify-between gap-4">
      <span className="text-sm">They get</span>
      <select
        aria-label="What a cut-off guest gets instead"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={FIELD_CLASS.replace("w-full", "max-w-[60%]")}
      >
        <option value="">Nothing — just the notice</option>
        {soft.length > 0 && (
          <optgroup label="A bottle, filling their glass">
            {soft.map((i) => (
              <option key={`ingredient:${i.id}`} value={`ingredient:${i.id}`}>
                {i.name}
              </option>
            ))}
          </optgroup>
        )}
        {virgin.length > 0 && (
          <optgroup label="A recipe, at its own size">
            {virgin.map((d) => (
              <option key={`drink:${d.id}`} value={`drink:${d.id}`}>
                {d.name}
              </option>
            ))}
          </optgroup>
        )}
      </select>
    </div>
  );
}
