import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { clearBackground, restartServer, uploadBackground } from "@/api";
import { useLiveOptions } from "@/hooks/useLiveOptions";
import { useStatus } from "@/context/StatusContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { SwitchRow, NumberRow, VolumeRow, SaveStatus } from "@/components/OptionRows";
import HintButton from "@/components/HintButton";
import {
  BarChart3,
  ChevronRight,
  Database,
  Droplet,
  Milk,
  Image as ImageIcon,
  Nfc,
  Ruler,
  Smartphone,
  Stethoscope,
  Tablet,
  Users,
  Volume2,
  Wifi,
} from "lucide-react";

/**
 * The machine, as opposed to the drinks.
 *
 * Kept out of the top bar on purpose: this is set up once and then left alone,
 * while the drink tabs are worked in constantly during a party.
 */
const SECTIONS = [
  {
    to: "/admin/people",
    icon: Users,
    title: "People",
    detail: "Who can log in, and what each of them may do.",
  },
  {
    to: "/admin/nfc",
    icon: Nfc,
    title: "What a tag can be",
    detail: "Whether the machine reads NFC, and whether a tag is a glass or a wristband.",
  },
  {
    to: "/admin/devices",
    icon: Tablet,
    title: "Screens",
    detail: "Which browsers are part of the bar, and whether that is asked for.",
  },
  {
    to: "/admin/tags",
    icon: Nfc,
    title: "Tags",
    detail: "Which numbers the bar answers to. Hand out a wristband, or retire one.",
  },
  {
    to: "/admin/containers",
    icon: Milk,
    title: "Bottles",
    detail: "The vessels that stand on the pumps, and what each one holds.",
  },
  {
    to: "/admin/sounds",
    icon: Volume2,
    title: "Sounds",
    detail: "What the machine says, and when. Upload your own, or turn a moment off.",
  },
  {
    to: "/admin/network",
    icon: Wifi,
    title: "Network",
    detail: "Run its own hotspot, or join your wifi.",
  },
  {
    to: "/admin/levels",
    icon: Droplet,
    title: "Liquid levels",
    detail: "Calibrate the bottle sensors.",
  },
  {
    to: "/admin/backup",
    icon: Database,
    title: "Backup & restore",
    detail: "Download everything, or put a backup back.",
  },
  {
    to: "/admin/reports",
    icon: BarChart3,
    title: "Pours",
    detail: "What has been poured, and what it went through.",
  },
  {
    to: "/admin/debug",
    icon: Stethoscope,
    title: "Diagnostics",
    detail: "Logs and the machine's own account of itself.",
  },
];

/**
 * Reachable, but not in anybody's way.
 *
 * The glasses page reads tags with the phone that is looking at it, which is
 * what anybody entering glasses actually wants. This is the same reader
 * without the glasses list attached: useful for checking that a tag reads at
 * all, or for putting one on the stream while working on something else.
 */
const ADVANCED = [
  {
    to: "/admin/scan",
    icon: Smartphone,
    title: "Tag reader",
    detail: "Read tags with this phone and put them on the machine's scan stream.",
  },
];

function SectionLink({
  to,
  icon: Icon,
  title,
  detail,
}: {
  to: string;
  icon: typeof Users;
  title: string;
  detail: string;
}) {
  return (
    <Link
      to={to}
      className="bg-card flex items-center gap-3 rounded-lg border p-3 transition-colors hover:bg-accent"
    >
      <Icon className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
      <span className="min-w-0 flex-1">
        <span className="block text-sm font-medium">{title}</span>
        <span className="block text-xs text-muted-foreground">{detail}</span>
      </span>
      <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden />
    </Link>
  );
}

export default function SettingsPage() {
  const { options, loading, saving, savedAt, commit, update, reload } = useLiveOptions();
  const { status } = useStatus();
  // Units and currency are read by every screen through the display options,
  // which are fetched once. Without this the admin flips to millilitres and
  // the menu behind them goes on saying ounces until somebody reloads.
  const { reload: reloadDisplay } = useDisplayOptions();
  const [restarting, setRestarting] = useState(false);
  const [papering, setPapering] = useState(false);
  const picker = useRef<HTMLInputElement>(null);

  if (loading) {
    return (
      <div className="flex justify-center pt-12">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }
  if (!options) return null;

  return (
    <div className="max-w-lg mx-auto px-4 py-6 space-y-6">
      <h2 className="text-2xl font-bold text-center">Settings</h2>

      <div className="space-y-2">
        {SECTIONS.map((section) => (
          <SectionLink key={section.to} {...section} />
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Units and money</CardTitle>
          <p className="text-xs text-muted-foreground">
            How numbers are shown, everywhere — the menu, recipes, orders, reports. Volumes are
            stored in millilitres whatever this says, so switching back and forth changes nothing
            the machine pours.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <span className="inline-flex items-center gap-1 text-sm">
                Show volumes in
                <HintButton
                  label="Show volumes in"
                  hint="Weights follow it too: pounds with ounces, kilos with millilitres."
                />
              </span>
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
                  onClick={async () => {
                    await commit("metric", choice.metric);
                    reloadDisplay();
                  }}
                >
                  <Ruler className="mr-1.5 h-3.5 w-3.5" />
                  {choice.label}
                </Button>
              ))}
            </div>
          </div>
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <span className="inline-flex items-center gap-1 text-sm">
                Currency
                <HintButton label="Currency" hint="The symbol put in front of what a drink cost." />
              </span>
            </div>
            <input
              type="text"
              maxLength={3}
              value={options.currency_symbol}
              aria-label="Currency symbol"
              onChange={(e) => update("currency_symbol", e.target.value)}
              onBlur={async (e) => {
                await commit("currency_symbol", e.target.value || "$");
                reloadDisplay();
              }}
              className="flex h-9 w-16 shrink-0 rounded-md border border-input bg-transparent px-3 py-1 text-center text-base shadow-xs focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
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
            hint="Guests say who they are before the machine will pour."
            checked={options.must_login_to_dispense}
            onChange={(v) => commit("must_login_to_dispense", v)}
          />
          <NumberRow
            label="Forget whoever is standing there after (seconds)"
            hint="How long the machine keeps assuming the same person is standing there. An idle guest is logged out, and a welcome screen somebody waved away comes back. 0 does neither. Staff and admins are unaffected."
            value={options.guest_idle_seconds}
            onChange={(v) => update("guest_idle_seconds", v)}
            onCommit={(v) => commit("guest_idle_seconds", v)}
          />
          <SwitchRow
            label="Guests can add their own glass"
            hint="Tapping a glass the machine has not seen offers the welcome form and enters it. Off, an unknown glass has to be added by staff."
            checked={options.guests_may_add_glasses}
            onChange={(v) => commit("guests_may_add_glasses", v)}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Background</CardTitle>
          <p className="text-xs text-muted-foreground">
            A picture behind the drinks menu. Darkened and blurred so the drinks stay readable — the
            two settings below are how much.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          <input
            ref={picker}
            type="file"
            accept="image/*"
            className="hidden"
            onChange={async (e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (!file) return;
              setPapering(true);
              try {
                await uploadBackground(file);
                await reload();
                toast.success("Background set");
              } catch (err) {
                toast.error((err as Error).message);
              } finally {
                setPapering(false);
              }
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
            {options.background_image && (
              <Button
                variant="ghost"
                size="sm"
                disabled={papering}
                onClick={async () => {
                  setPapering(true);
                  try {
                    await clearBackground();
                    await reload();
                    toast.success("Back to plain");
                  } catch (err) {
                    toast.error((err as Error).message);
                  } finally {
                    setPapering(false);
                  }
                }}
              >
                Remove
              </Button>
            )}
          </div>
          {options.background_image && (
            <>
              <NumberRow
                label="Darken (%)"
                hint="Black laid over the picture. More of it makes the drinks easier to read."
                value={options.background_darken}
                onChange={(v) => update("background_darken", v)}
                onCommit={(v) => commit("background_darken", v)}
              />
              <NumberRow
                label="Blur (px)"
                hint="Softens the picture so its detail stops competing with the text."
                value={options.background_blur}
                onChange={(v) => update("background_blur", v)}
                onCommit={(v) => commit("background_blur", v)}
              />
            </>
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
            label="Offer the button"
            hint="Picks something off the menu and pours it, once the guest has their glass under the nozzle."
            checked={options.show_feeling_lucky}
            onChange={(v) => {
              commit("show_feeling_lucky", v);
              reloadDisplay();
            }}
          />
          {options.show_feeling_lucky && (
            <>
              <SwitchRow
                label="Bill Murray"
                hint={
                  "Every so often it is not a drink off the menu but a shot of tequila nobody " +
                  "ordered. Needs a tequila plumbed in; with none loaded it never fires. Off by " +
                  "default, because a bar that has not asked for this will not enjoy it."
                }
                checked={options.bill_murray}
                onChange={(v) => commit("bill_murray", v)}
              />
              {options.bill_murray && (
                <NumberRow
                  label="Chance (%)"
                  hint="How often a lucky press goes that way rather than offering a drink."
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
          <CardTitle className="text-lg">Data collection</CardTitle>
          <p className="text-xs text-muted-foreground">
            What the welcome screen asks for when somebody taps a glass. A name is always asked;
            everything here is optional, and a guest who skips a field still gets their drink.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          <SwitchRow
            label="Ask for a photo"
            hint="Taken at the tablet. It becomes their icon, so staff can see whose glass is whose."
            checked={options.ask_for_photo}
            onChange={(v) => commit("ask_for_photo", v)}
          />
          <SwitchRow
            label="Ask for an email address"
            hint="Stored and nothing more: nothing is sent to it and nobody logs in with it."
            checked={options.ask_for_email}
            onChange={(v) => commit("ask_for_email", v)}
          />
          <SwitchRow
            label="Ask for a phone number"
            hint="Stored and nothing more, like the address."
            checked={options.ask_for_phone}
            onChange={(v) => commit("ask_for_phone", v)}
          />
          <SwitchRow
            label="Offer a PIN"
            hint="Guards a guest's own figures and details, and nothing else — pouring never asks for it. Off, a guest is known by their glass alone. Staff set one on the people page; it is what makes a wristband a login."
            checked={options.ask_for_pin}
            onChange={(v) => commit("ask_for_pin", v)}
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
            hint="A button on somebody's own account page. Works whether or not they told the machine anything about themselves — it falls back to an average build and says so."
            checked={options.show_bac}
            onChange={(v) => commit("show_bac", v)}
          />
          {/* Under this heading rather than with the rest of the form, because
              these two are only ever asked for the number above -- and a bar
              that has switched it off has no reason to ask at all. */}
          <SwitchRow
            label="Ask for a weight"
            hint="Makes the guess theirs rather than an average person's. Skipped, it assumes 140 lb."
            checked={options.ask_for_weight}
            onChange={(v) => commit("ask_for_weight", v)}
          />
          <SwitchRow
            label="Ask for a sex"
            hint="Alcohol spreads through body water, and the average fraction differs by sex. Skipped, it assumes male."
            checked={options.ask_for_sex}
            onChange={(v) => commit("ask_for_sex", v)}
          />
          <NumberRow
            label="Stop serving a guest at"
            hint={
              "Blood alcohol the machine refuses to pour past. 0.20 is deep into " +
              "what the charts call stupor, so a bar that has not thought about it " +
              "still stops somewhere. 0 never refuses. Guests only -- staff typed a " +
              "password to get in, every drink they pour for somebody else is logged " +
              "to them, and a bartender locked out mid-service is the worse failure."
            }
            step={0.01}
            value={options.bac_cutoff}
            onChange={(v) => update("bac_cutoff", v)}
            onCommit={(v) => commit("bac_cutoff", v)}
          />
          {!options.show_bac && (options.ask_for_weight || options.ask_for_sex) && (
            <p className="bg-card rounded-md border border-dashed px-3 py-2 text-xs text-muted-foreground">
              Nothing is showing the estimate, so these two are being collected and never used.
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Machine</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* What it found, above the switches that change what it does with
              it. This was a card of its own at the bottom of the page, which
              put the answer to "is the hardware there" below three screens of
              settings about the hardware. */}
          <div className="bg-card space-y-1 rounded-md border border-dashed px-3 py-2 text-sm">
            <div className="flex justify-between gap-4">
              <span className="text-muted-foreground">Dispensers found</span>
              <span className="font-medium">{status?.dispensers ?? "--"}</span>
            </div>
            <div className="flex justify-between gap-4">
              <span className="text-muted-foreground">Hardware</span>
              <span className="font-medium">
                {status?.software_only ? "Simulated (no router board)" : "Connected"}
              </span>
            </div>
          </div>
          <SwitchRow
            label="Liquid level sensors"
            hint="Refuse to pour from a bottle the sensors say is empty."
            checked={options.use_liquid_level_sensors}
            onChange={(v) => commit("use_liquid_level_sensors", v)}
          />
          {/* Settled when the process comes up, so it cannot take effect on
              its own -- the serial port and the dispenser count are read once.
              Saying so, with the way to do it right there, beats a setting
              that appears to do nothing. */}
          <SwitchRow
            label="Simulate the hardware"
            hint="Run with no router board attached, pretending every pour worked. Takes effect when the server restarts."
            checked={options.simulate_hardware}
            onChange={(v) => commit("simulate_hardware", v)}
          />
          {status?.simulate_forced && (
            <p className="bg-card rounded-md border border-dashed px-3 py-2 text-xs text-muted-foreground">
              Simulation is being forced by <code>BARTENDRO_SOFTWARE_ONLY</code> in{" "}
              <code>/etc/default/bartendro</code>, so this setting cannot turn it off until that is
              changed.
            </p>
          )}

          {!status?.simulate_forced &&
            options.simulate_hardware !== (status?.software_only ?? options.simulate_hardware) && (
              <div className="bg-card flex flex-wrap items-center gap-3 rounded-md border border-dashed px-3 py-2 text-sm">
                <span className="min-w-0 flex-1">
                  The machine is still {status?.software_only ? "simulating" : "using the hardware"}
                  . Restart to change that.
                </span>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={restarting}
                  onClick={async () => {
                    setRestarting(true);
                    try {
                      await restartServer();
                      toast.success("Restarting -- the screen will come back on its own");
                    } catch (err) {
                      toast.error((err as Error).message);
                      setRestarting(false);
                    }
                  }}
                >
                  {restarting ? "Restarting..." : "Restart now"}
                </Button>
              </div>
            )}
          <SwitchRow
            label="Turbo mode"
            hint="Run the pumps at full speed for anything over 20 ml. Faster, and a little less exact. Small amounts stay slow either way."
            checked={options.turbo_mode}
            onChange={(v) => commit("turbo_mode", v)}
          />
          <SwitchRow
            label="Shotbot mode"
            hint="For a single-dispenser machine that pours shots rather than mixed drinks. Forced on when only one dispenser is found."
            checked={options.use_shotbot_ui}
            onChange={(v) => commit("use_shotbot_ui", v)}
          />
          <VolumeRow
            label="Max per ingredient in a drink"
            hint="Sanity check on an ordinary pour, so a mistyped recipe cannot empty a bottle. Batch pours ignore it."
            value={options.max_ingredient_ml}
            onCommit={(v) => commit("max_ingredient_ml", v)}
          />
          <VolumeRow
            label="Test dispense"
            hint="How much the Test button on the Dispensers page pours."
            value={options.test_dispense_ml}
            onCommit={(v) => commit("test_dispense_ml", v)}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Advanced</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <SwitchRow
            label="Show advanced tools"
            hint="Extra pages for setting a machine up or working out why one is misbehaving. Nothing here is needed to run a bar."
            checked={options.show_advanced_tools}
            onChange={(v) => commit("show_advanced_tools", v)}
          />
          {options.show_advanced_tools &&
            ADVANCED.map((section) => <SectionLink key={section.to} {...section} />)}
        </CardContent>
      </Card>

      <SaveStatus saving={saving} savedAt={savedAt} />
    </div>
  );
}
