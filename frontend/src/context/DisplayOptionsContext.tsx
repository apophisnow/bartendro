import { createContext, useContext, useEffect, useState, useCallback } from "react";
import type { ReactNode } from "react";
import type { DisplayOptions } from "@/types";
import { fetchDisplayOptions } from "@/api";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";

/**
 * What the drinks screen is allowed to show.
 *
 * Until this existed nothing outside the admin pages read the options at all,
 * so switches like "show size option" were saved and then ignored.
 */
const DEFAULTS: DisplayOptions = {
  // What it calls itself. The shipped name, like every other default here: a
  // browser that cannot reach the machine shows the name on the box rather
  // than an empty heading. A machine that answers sends its own, and sends
  // this one when somebody has cleared the setting.
  machine_name: "Bender 9000",
  // Ounces, and dollars. Volumes are stored in millilitres whatever this
  // says; it decides how they are read, and nothing else.
  metric: false,
  currency_symbol: "$",
  drink_size: 150,
  taster_size: 30,
  shot_size: 30,
  standard_pour_ml: 44,
  // Default to showing the controls: if the machine cannot be reached, a
  // usable screen with too many options beats one with the controls missing.
  show_strength: true,
  show_double: true,
  show_size: true,
  show_taster: false,
  show_feeling_lucky: false,
  strength_steps: 2,
  use_shotbot_ui: false,
  must_login_to_dispense: false,
  // Which fields the welcome form puts up. Matching the machine's own
  // defaults: if it cannot be reached, somebody claiming a glass gets the
  // ordinary form rather than a stripped one.
  ask_for_photo: true,
  ask_for_email: false,
  ask_for_pin: true,
  ask_for_phone: false,
  // The two the blood-alcohol estimate needs. Off, matching the machine: a
  // screen that cannot reach it must not start asking people their weight.
  ask_for_weight: false,
  ask_for_sex: false,
  show_bac: true,
  // Matching the machine. A screen that cannot reach it assumes the bar does
  // cut people off, which fails towards refusing rather than towards serving.
  bac_cutoff: 0.15,
  // Off until a bar asks for it -- see options.py on why the cutoff ships set
  // and this does not.
  bac_warn: 0,
  // Nothing offered in place of a refusal until a bar asks for it.
  cutoff_pour: "no",
  cutoff_pour_choice: "",
  // Silence until the machine says otherwise. These fall back to the shipped
  // clips on any real machine; a browser that cannot reach the options at all
  // should be quiet rather than guessing.
  nfc_enabled: true,
  nfc_glasses: true,
  nfc_wristbands: false,
  // Forward, Reverse and Stop on each pump. Off, because a hand-run pump is
  // the one pour nobody counts.
  manual_pump_control: false,
  // A drink is held a little under the glass's stated size unless the bar has
  // measured its glasses rather than its shapes. See pour_ceiling on the
  // server -- the session already carries the answer, and this is only the
  // value the switch on the settings page draws against.
  exact_glass_sizes: false,
  sound_glass_claimed: "",
  sound_glass_unassigned: "",
  sound_glass_scanned: "",
  sound_bac_cutoff: "",
  sound_lucky_drink: "",
  sound_shot: "",
  // The two headings the menu draws for itself, in the places they have
  // always been: Popular above every section, Other below every one. A screen
  // that cannot reach the machine draws the menu it has always drawn.
  show_popular: true,
  popular_label: "Popular",
  popular_rank: -1,
  show_unfiled: true,
  unfiled_label: "Other",
  unfiled_rank: 1000,
  // Off to start with, unlike the two above: these are headings no machine has
  // ever drawn, and switching them on by default would rearrange every bar's
  // menu to answer a question nobody there had asked.
  show_virgin: false,
  virgin_label: "Virgin",
  virgin_rank: 900,
  // What a bar means by the word. Off is for somebody who is not asking about
  // the dose -- see options.py.
  virgin_allows_bitters: true,
  show_handcrafted: false,
  handcrafted_label: "Hand Crafted",
  handcrafted_rank: 901,
  // Matching the machine's own default. If it cannot be reached, a guest is
  // still forgotten after a minute rather than left logged in forever on a
  // tablet nobody is standing at.
  guest_idle_seconds: 60,
  // No picture until the machine says there is one, so a screen that cannot
  // reach it shows the plain background rather than a broken image.
  background_image: "",
  background_darken: 45,
  card_opacity: 100,
  primary_color: "",
  background_blur: 3,
  bill_murray: false,
  bill_murray_chance: 10,
  // Not an option: worked out from what is plumbed in. 0 means no tequila, so
  // the joke cannot fire against a machine we could not ask.
  tequila_ingredient_id: 0,
  // Matches the machine's own default. If it cannot be reached, a guest who
  // taps an unfamiliar glass gets the welcome form rather than a refusal --
  // and the claim itself is refused by the server if the bar has it off, so
  // guessing generously here cannot let anyone past the setting.
  guests_may_add_glasses: true,
  max_ingredient_ml: 120,
  max_dispense_ml: 1000,
};

const DisplayOptionsContext = createContext<{
  options: DisplayOptions;
  reload: () => void;
} | null>(null);

export function DisplayOptionsProvider({ children }: { children: ReactNode }) {
  const [options, setOptions] = useState<DisplayOptions>(DEFAULTS);

  const read = useCallback(() => fetchDisplayOptions().then((o) => ({ ...DEFAULTS, ...o })), []);

  const reload = useCallback(() => {
    read()
      .then(setOptions)
      .catch(() => {
        // Leave the defaults in place; the status indicator already tells the
        // operator the machine is unreachable.
      });
  }, [read]);

  useEffect(() => {
    read()
      .then(setOptions)
      .catch(() => undefined);
  }, [read]);

  // Every screen draws with these -- the background, the bar's colour, how
  // solid a card is, what the machine is called -- and none of them is the
  // screen the setting was changed on.
  useLiveRefresh(reload);

  return (
    <DisplayOptionsContext.Provider value={{ options, reload }}>
      {children}
    </DisplayOptionsContext.Provider>
  );
}

export function useDisplayOptions() {
  const ctx = useContext(DisplayOptionsContext);
  if (!ctx) throw new Error("useDisplayOptions must be used within DisplayOptionsProvider");
  return ctx;
}
