import { sentenceFrom } from "@/lib/errors";
import { hears, listensToReader, sourceOf, type Audience } from "@/lib/scans";
import type {
  PourReport,
  PublicDashboard,
  Trending,
  DebugInfo,
  DrinkStyle,
  IngredientComponent,
} from "./types";
import type {
  Drink,
  Ingredient,
  DispenserInfo,
  SystemOptions,
  HardwareStatus,
  NetworkStatus,
  NetworkApplyResult,
  EmailSettings,
  EmailSave,
  WifiNetwork,
  LiquidLevelState,
  DisplayOptions,
  Outcome,
  Session,
  Device,
  DeviceRole,
  PairingOffer,
  PourHistory,
  BacEstimate,
  UserBac,
  ProfileUpdate,
  UserAccount,
  VesselType,
  Vessel,
  VesselDraft,
  VesselList,
  ScanResult,
  Tag,
  TagReader,
  ShotList,
  Sound,
} from "./types";
// Everything a request body is made of, generated from the same models the
// server validates against -- so a body this file builds cannot be a shape the
// machine will refuse.
import type {
  ComponentDraft,
  Credentials,
  FirstAdmin,
  VesselClaim,
  DispenserLoad,
  IngredientDraft,
  IngredientPlacement,
  MenuPlacement,
  NetworkConfig,
  OptionsPatch,
  PourRequest,
  RecipeChanges,
  RecipeDraft,
  StyleDraft,
  UserDraft,
} from "./types";

const API_BASE = "";

/**
 * What went wrong, in a sentence worth showing someone.
 *
 * The machine explains its refusals -- over the limit, not loaded, no such
 * section -- and that sentence is far more use than the status code.
 *
 * Everything under /ws answers `{message}` now, so that is the first thing
 * looked for. The HTML branch below is what this used to do to every refusal,
 * kept for anything that answers before the app does: a proxy, a dev server, a
 * request that never reached Flask.
 *
 * A 422 is the one body that is not a sentence: it means the request was not
 * the shape the contract describes, and spectree answers with pydantic's own
 * account of which field was wrong. A client generated from that same contract
 * should not be able to provoke one, so this is for when something else does.
 */
async function explain(res: Response, fallback: string): Promise<string> {
  const body = await res.text().catch(() => "");

  if (res.status === 422) {
    try {
      const [first] = JSON.parse(body) as { loc?: (string | number)[]; msg?: string }[];
      if (first?.msg) {
        const field = (first.loc ?? []).join(".");
        return field ? `${field}: ${first.msg}` : first.msg;
      }
    } catch {
      // Not the body we expected either; fall through and show what came back.
    }
  }

  return sentenceFrom(body) || fallback;
}

// --- Auth ---
//
// One endpoint, three verbs. This used to post a form at the Jinja login page,
// which answered with a redirect on success and a re-rendered HTML page on
// failure -- neither readable -- so logging in meant posting, ignoring the
// answer, and then asking a second endpoint who we had turned out to be.

/** Nobody, as the server describes it. Anonymous and guest are the same thing. */
const NOBODY: Session = {
  authenticated: false,
  user: "",
  user_id: 0,
  role: "guest",
  photo: "",
  // Nobody is holding a glass, so there is no ceiling on a pour. Same figure
  // an unmeasured glass reports, and it means the same thing.
  glass_capacity_ml: 0,
  // What an unreachable machine reports. Not pending: a machine we cannot ask
  // is not a machine to offer an administrator password to.
  setup_pending: false,
  setup_taken: false,
  // An unreachable machine is not one to claim a standing with.
  device: "",
  device_name: "",
  control_paired: false,
  devices_required: false,
  // Nothing to prove and nothing that will ask: a PIN is opt-in, and almost
  // nobody sets one.
  has_pin: false,
  pin_verified: false,
};

/**
 * Take a machine that shipped without an administrator password.
 *
 * Two calls rather than one because two people can open a new machine on its
 * own access point at the same moment, and the thing at the end of that race
 * is an administrator. The claim says which browser is doing it.
 */
export async function claimSetup(): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/setup/claim`, { method: "POST" });
  if (!res.ok) throw new Error(await explain(res, `Could not start setting up: ${res.status}`));
}

export async function finishSetup(name: string, password: string): Promise<Session> {
  const res = await fetch(`${API_BASE}/ws/setup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, password } satisfies FirstAdmin),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not set it up: ${res.status}`));
  return res.json();
}

// --- Paired screens ---
//
// Which screen this is, as opposed to who is standing at it. The tablet on the
// counter runs logged out all night, so "logged out" was never something the
// machine could refuse -- pairing is how a screen stops being anonymous
// without being somebody. Off until a bar turns it on.

/** Every screen the bar has paired. Admin only. */
export async function listDevices(): Promise<Device[]> {
  const res = await fetch(`${API_BASE}/ws/devices`);
  if (!res.ok) throw new Error(await explain(res, `Could not read the screens: ${res.status}`));
  return ((await res.json()) as { devices: Device[] }).devices;
}

/**
 * A code to type into a screen standing in front of you.
 *
 * The name and the role are settled here rather than by the screen redeeming
 * it: a screen that could name its own role would name the one that pours.
 * Shown once -- the machine keeps only a hash.
 */
export async function makePairingCode(name: string, role: DeviceRole): Promise<PairingOffer> {
  const res = await fetch(`${API_BASE}/ws/devices/code`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, role }),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not make a code: ${res.status}`));
  return res.json();
}

/** Redeem a code on this screen. Open, because a screen being paired is not
 * yet anything -- which is the state this gets it out of. */
export async function pairThisDevice(code: string): Promise<Session> {
  const res = await fetch(`${API_BASE}/ws/devices/pair`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code }),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not pair this screen: ${res.status}`));
  return res.json();
}

/** Send a screen back to being anonymous. The row is what its cookie names. */
export async function revokeDevice(id: number): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/devices/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error(await explain(res, `Could not revoke it: ${res.status}`));
}

export async function login(name: string, password: string): Promise<Session> {
  const res = await fetch(`${API_BASE}/ws/session`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, password } satisfies Credentials),
  });
  if (res.status === 401) throw new Error("That name and password do not go together");
  if (!res.ok) throw new Error(await explain(res, `Could not log in: ${res.status}`));
  return res.json();
}

/**
 * Finish an account somebody made for you, and log in.
 *
 * Open, like the login above, and for the same reason: whoever cannot get in
 * yet is exactly who it is for. The machine will only do this to one account
 * in one state -- staff or admin, no password, no PIN -- and it stops being in
 * that state the moment this succeeds.
 */
export async function claimAccount(name: string, password: string, pin = ""): Promise<Session> {
  const res = await fetch(`${API_BASE}/ws/users/claim`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, password, ...(pin ? { pin } : {}) }),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not set it up: ${res.status}`));
  return res.json();
}

/**
 * Where this machine sends mail from.
 *
 * Its own endpoint rather than three more fields on /ws/options, for the same
 * reason the network page is: there is a password in here, and a password on
 * the settings model is a secret handed to the browser on every settings load.
 * What comes back says whether one is set and never what it is.
 */
export async function fetchEmailSettings(): Promise<EmailSettings> {
  const res = await fetch(`${API_BASE}/ws/email`);
  if (!res.ok) throw new Error(await explain(res, `Could not read it: ${res.status}`));
  return res.json();
}

/** Write it. A blank password is left out: blank means untouched, not cleared. */
export async function saveEmailSettings(body: Partial<EmailSave>): Promise<EmailSettings> {
  const res = await fetch(`${API_BASE}/ws/email`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not save it: ${res.status}`));
  return res.json();
}

/**
 * Send a message that proves the settings work.
 *
 * Answers an Outcome rather than throwing on a refusal from the mail server:
 * every way this fails is a sentence the operator has to read and act on.
 */
export async function sendTestEmail(to: string): Promise<Outcome> {
  const res = await fetch(`${API_BASE}/ws/email/test`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ to }),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not send it: ${res.status}`));
  return res.json();
}

/** Ask the machine to email you what it has poured you tonight. */
export async function emailMyEvening(): Promise<Outcome> {
  const res = await fetch(`${API_BASE}/ws/users/me/receipt`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: "{}",
  });
  if (res.status === 403) throw new Error("Your PIN first");
  if (!res.ok) throw new Error(await explain(res, `Could not send it: ${res.status}`));
  return res.json();
}

export async function logout(): Promise<void> {
  await fetch(`${API_BASE}/ws/session`, { method: "DELETE" });
}

/** Who this browser is. Never throws: a machine that cannot be reached is not
 * a reason to show a logged-in screen. */
export async function checkAuth(): Promise<Session> {
  try {
    const res = await fetch(`${API_BASE}/ws/session`);
    if (!res.ok) return NOBODY;
    return await res.json();
  } catch {
    return NOBODY;
  }
}

// --- Glasses ---
//
// A tag in the base of a glass is how a guest says who they are. Nothing here
// knows where a tag came from: a reader wired to the machine, a phone holding
// the glass against its back, and a typed-in string all post the same body.

/** Read a tag. Claimed glasses log this browser in as whoever holds them. */
export async function scanTag(nfc_uid: string): Promise<ScanResult> {
  const res = await fetch(`${API_BASE}/ws/scan`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nfc_uid }),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not read that: ${res.status}`));
  return res.json();
}

/**
 * Tags, as the reader plugged into the machine reads them.
 *
 * The reader is a keyboard on the Pi and the screen that cares is a browser
 * somewhere else, so scans arrive from the server rather than from this
 * device. Server-sent events: one-way traffic, and EventSource reconnects by
 * itself if the machine restarts mid-party.
 *
 * Only the taps `audience` acts on reach `onScan` -- see lib/scans. The
 * preference for hearing the reader is read at each tap rather than once, so
 * flipping the switch on a page takes effect without reconnecting.
 *
 * Returns the function that stops listening.
 */
export function watchScans(onScan: (nfcUid: string) => void, audience: Audience): () => void {
  const source = new EventSource(`${API_BASE}/ws/scans`);
  source.addEventListener("scan", (event) => {
    try {
      const frame = JSON.parse((event as MessageEvent).data) as {
        nfc_uid?: string;
        source?: string;
      };
      if (frame.nfc_uid && hears(audience, sourceOf(frame), listensToReader())) {
        onScan(frame.nfc_uid);
      }
    } catch {
      // A frame we cannot read is not a reason to tear the stream down; the
      // next tap will send another.
    }
  });
  return () => source.close();
}

/**
 * Everything the machine has been written to, as a count.
 *
 * Every screen reads what it shows once and then holds it, so a write made on
 * one screen was invisible on all the others -- see bartendro/changes.py. This
 * is how a screen hears that there is something to read again; what to read is
 * still its own business, exactly as on a first load.
 *
 * `since` is the count the screen's data goes with, so a change made between
 * the fetch and this connection is not missed. After that EventSource does the
 * remembering itself: it reconnects on its own and sends back the id of the
 * last frame it saw.
 *
 * Returns the function that stops listening.
 */
export function watchChanges(
  onChange: (revision: number) => void,
  { since, onLive }: { since?: number; onLive?: (live: boolean) => void } = {}
): () => void {
  const from = since === undefined ? "" : `?since=${since}`;
  const source = new EventSource(`${API_BASE}/ws/changes${from}`);
  const read = (event: Event) => {
    try {
      const { revision } = JSON.parse((event as MessageEvent).data) as { revision?: number };
      if (typeof revision === "number") onChange(revision);
    } catch {
      // A frame we cannot read is not a reason to tear the stream down.
    }
  };
  // "ready" carries the count as it stands, which is what a screen that
  // connected without saying `since` is waiting to hear.
  source.addEventListener("ready", read);
  source.addEventListener("change", read);
  // Whether this is working at all, which the caller needs in order to know
  // whether to trust it: a stream that never connected, or one a sleeping tab
  // lost, must hand the job back to the status poll rather than sit there
  // holding a number that stopped moving. EventSource retries on its own, and
  // says so here when it succeeds.
  if (onLive) {
    source.addEventListener("open", () => onLive(true));
    source.addEventListener("error", () => onLive(false));
  }
  return () => source.close();
}

/**
 * A tag read by this phone, for the staff pages listening.
 *
 * It goes through the same hub the machine's reader publishes into, marked as
 * staff's -- so the glassware page answers it and the counter's welcome never
 * does. Staff, or a phone paired as a scanner.
 */
export async function postScan(nfc_uid: string): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/scans`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nfc_uid }),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not send that tag: ${res.status}`));
}

/**
 * Prove a PIN. Two things want that, and they are the same act.
 *
 * With a tag it finishes a staff wristband login -- the band said who, and a
 * tag's number is readable by any phone that gets near it. Without one it is
 * somebody already logged in reaching for their own figures or their own
 * details, which is the only thing a guest's PIN guards: tapping a glass
 * never asks for one.
 */
export async function provePin(pin: string, nfc_uid = ""): Promise<ScanResult> {
  const res = await fetch(`${API_BASE}/ws/session/pin`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nfc_uid, pin }),
  });
  if (!res.ok) throw new Error(await explain(res, `That did not work: ${res.status}`));
  return res.json();
}

/** Every tag the bar still answers to. Staff only. */
export async function listTags(): Promise<Tag[]> {
  const res = await fetch(`${API_BASE}/ws/tags`);
  if (!res.ok) throw new Error(await explain(res, `Could not read the tags: ${res.status}`));
  return ((await res.json()) as { tags: Tag[] }).tags;
}

/**
 * What this machine is reading tags with, if anything.
 *
 * The usual failure is silent and the usual cause is a name: a reader is a
 * keyboard as far as the machine is concerned, and it is found among the input
 * devices by what it calls itself.
 */
export async function fetchTagReader(): Promise<TagReader> {
  const res = await fetch(`${API_BASE}/ws/tags/reader`);
  if (!res.ok) throw new Error(await explain(res, `Could not ask about the reader: ${res.status}`));
  return res.json();
}

/**
 * Put a wristband on somebody, on their behalf.
 *
 * A band identifies and never authorises -- it says who, and what follows from
 * that is the account's own business. Staff still do not claim one the way a
 * guest does, because a guest claims by typing a name and a name is not
 * evidence, so this is how a staff band comes to exist at all.
 *
 * `pin` sets one on a staff account that has none yet, which the machine
 * allows only to an administrator: a band on such an account identifies
 * somebody who cannot then prove it, so it would be a band that does nothing.
 */
export async function enrolBand(nfc_uid: string, user_id: number, pin = ""): Promise<Tag> {
  const res = await fetch(`${API_BASE}/ws/bands`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nfc_uid, user_id, ...(pin ? { pin } : {}) }),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not hand it over: ${res.status}`));
  return res.json();
}

/** Stop answering to a tag, keeping what it did. The number is let go too. */
export async function retireTag(id: number): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/tags/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error(await explain(res, `Could not retire it: ${res.status}`));
}

/**
 * Put a name on the glass in your hand, becoming that person while you hold it.
 *
 * Keyed by the tag rather than a row id, because the tag is what we have: it
 * came off the glass a moment ago. A tag the machine has never seen becomes a
 * glass, unless the bar has turned that off.
 */
export async function claimGlass(claim: VesselClaim): Promise<ScanResult> {
  const res = await fetch(`${API_BASE}/ws/vessels/claim`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(claim),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not claim it: ${res.status}`));
  return res.json();
}

export async function releaseGlass(glassId: number): Promise<ScanResult> {
  const res = await fetch(`${API_BASE}/ws/vessels/${glassId}/claim`, { method: "DELETE" });
  if (!res.ok) throw new Error(await explain(res, `Could not put it down: ${res.status}`));
  return res.json();
}

/**
 * Your own photo, taken at the tablet or picked on a phone.
 *
 * Sent after the claim, not with it: the claim is what creates the guest, and
 * a picture needs a row to belong to. Only ever your own -- an address of the
 * form /ws/users/<id>/photo would let anybody replace anybody's, and a tablet
 * on a bar is not a device with one owner.
 */
export async function uploadMyPhoto(file: File, original?: File): Promise<{ url: string }> {
  const formData = new FormData();
  formData.append("file", file);
  if (original) formData.append("original", original);
  const res = await fetch(`${API_BASE}/ws/users/me/photo`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) throw new Error(await explain(res, `Could not save the photo: ${res.status}`));
  return res.json();
}

// --- glassware ---

/** The shapes the bar keeps, each carrying its own count of the shelf. */
export async function fetchGlassTypes(): Promise<VesselType[]> {
  const res = await fetch(`${API_BASE}/ws/vessel-types`);
  if (!res.ok) throw new Error(await explain(res, `Could not read the types: ${res.status}`));
  return ((await res.json()) as { types: VesselType[] }).types;
}

export async function createGlassType(draft: {
  name: string;
  /** Null for a shape nobody has measured. */
  capacity_ml: number | null;
  /** Where one of these reads low and empty. 0 on either is the house rule. */
  low_ml?: number;
  out_ml?: number;
}): Promise<VesselType> {
  const res = await fetch(`${API_BASE}/ws/vessel-types`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(draft),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not add it: ${res.status}`));
  return res.json();
}

export async function deleteGlassType(id: number): Promise<void> {
  await act(`/ws/vessel-types/${id}`, { method: "DELETE" });
}

/**
 * Move a glass on or off the shelf, by the tag rather than by a row id --
 * somebody clearing a table has a tray of glasses and one hand free.
 *
 * `enter` says the tag is a glass the bar has not seen. Without it the machine
 * refuses an unknown number rather than making one into stock: it cannot tell
 * what an unseen tag is stuck to, and a new glass, a wristband, a bottle and a
 * travelcard all arrive looking the same. `type_id` is the shape somebody said
 * it was, which is where its capacity comes from.
 */
export async function setGlassService(
  nfc_uid: string,
  service: string,
  entering?: { type_id: number }
): Promise<Vessel> {
  const res = await fetch(`${API_BASE}/ws/vessels/service`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(
      entering ? { nfc_uid, service, enter: true, type_id: entering.type_id } : { nfc_uid, service }
    ),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not move it: ${res.status}`));
  return res.json();
}

// --- the vessels on the pumps ---

/** Every vessel standing on a pump. The glassware page has the rest. */
/**
 * The bottles: on the pumps, or beside them.
 *
 * `shelf` is the ones that have come off a pump and still hold something. A
 * jug does not stop being two litres of orange juice because nobody is drawing
 * from it, and until there was somewhere to list it, taking one off meant
 * throwing it away.
 */
export async function listVessels(
  scope: "pump" | "shelf" | "all" | "glassware" = "pump"
): Promise<Vessel[]> {
  const res = await fetch(`${API_BASE}/ws/vessels?scope=${scope}`);
  if (!res.ok) throw new Error(await explain(res, `Could not read the bottles: ${res.status}`));
  return ((await res.json()) as VesselList).vessels;
}

/**
 * Tap a bottle in: onto a pump, or to say it is full again.
 *
 * `dispenser_id` of 0 fills it up where it already stands, which is the
 * everyday act -- the same jug comes back to the same pump all night. A tag
 * the machine has never seen becomes a vessel holding whatever that pump
 * holds, so stocking is one tap rather than a form.
 *
 * `ingredient_id` is for the pump that holds nothing yet, where there is
 * nothing to inherit and the machine would otherwise refuse the tap.
 *
 * `as_found` puts it back holding what it held, for the jug that came off the
 * pump half full and is going back on. Ignored for a tag never seen, which has
 * nothing to put back.
 */
export async function scanContainer(
  nfc_uid: string,
  dispenser_id = 0,
  ingredient_id = 0,
  as_found = false
): Promise<ScanResult> {
  const res = await fetch(`${API_BASE}/ws/vessels/scan`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nfc_uid, dispenser_id, ingredient_id, as_found }),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not stock it: ${res.status}`));
  return res.json();
}

export async function saveContainer(id: number, draft: Partial<VesselDraft>): Promise<Vessel> {
  const res = await fetch(`${API_BASE}/ws/vessels/${id}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(draft),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not save it: ${res.status}`));
  return res.json();
}

/** Say it is full, from the list rather than from a reader. Same row written. */
/**
 * Say what has gone into a vessel.
 *
 * No body is a bottle put on a pump: full, at whatever it was last priced at.
 * `volume_ml` and `cost` are the other act -- cartons poured into a jug -- and
 * are the only part the machine cannot work out for itself. `top_up` blends
 * with what is left rather than replacing it.
 */
export async function refillContainer(
  id: number,
  fill: { volume_ml?: number; cost?: number; top_up?: boolean; ingredient_id?: number } = {}
): Promise<Vessel> {
  const res = await fetch(`${API_BASE}/ws/vessels/${id}/refill`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(fill),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not fill it: ${res.status}`));
  return res.json();
}

/** Take a vessel out of use, keeping what it poured. The sticker is let go. */
export async function retireContainer(id: number): Promise<void> {
  await act(`/ws/vessels/${id}/retire`, { method: "POST" });
}

// --- the noises the machine makes ---

/** Every clip this machine could be told to play, shipped and uploaded. */
export async function fetchSounds(): Promise<Sound[]> {
  const res = await fetch(`${API_BASE}/ws/sounds`);
  if (!res.ok) throw new Error(await explain(res, `Could not read the sounds: ${res.status}`));
  return ((await res.json()) as { sounds: Sound[] }).sounds;
}

/** Add a clip of the bar's own. Assigns it to nothing; that is a separate act. */
export async function uploadSound(file: File): Promise<{ url: string }> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/ws/sounds`, { method: "POST", body: formData });
  if (!res.ok) throw new Error(await explain(res, `Could not save the sound: ${res.status}`));
  return res.json();
}

/** Throw one away. The server frees every moment it was assigned to. */
export async function deleteSound(url: string): Promise<void> {
  await act(`/ws/sounds?url=${encodeURIComponent(url)}`, { method: "DELETE" });
}

// --- what has been poured ---
//
// Two doors onto one query. "me" is its own address rather than a user id to
// pass, so a guest reading their own evening has nowhere to put somebody
// else's number.

/** Your own drinks, newest first. */
export async function fetchMyPours(limit?: number): Promise<PourHistory> {
  const q = limit ? `?limit=${limit}` : "";
  const res = await fetch(`${API_BASE}/ws/pours/me${q}`);
  if (!res.ok) throw new Error(await explain(res, `Could not read your drinks: ${res.status}`));
  return res.json();
}

/** Everything poured, newest first, optionally for one person. Staff only. */
export async function fetchPours(
  opts: { userId?: number; limit?: number } = {}
): Promise<PourHistory> {
  const params = new URLSearchParams();
  if (opts.userId) params.set("user_id", String(opts.userId));
  if (opts.limit) params.set("limit", String(opts.limit));
  const query = params.toString();
  const res = await fetch(`${API_BASE}/ws/pours${query ? `?${query}` : ""}`);
  if (!res.ok) throw new Error(await explain(res, `Could not read the orders: ${res.status}`));
  return res.json();
}

// --- how drunk, roughly ---
//
// Split the same way the pours are, and for a stronger reason: this is a guess
// about somebody's body, so "me" being its own address is what stops a guest
// asking for anybody else's by changing a number.

/** Your own estimate. Anybody logged in, guests included. */
export async function fetchMyBac(): Promise<BacEstimate> {
  const res = await fetch(`${API_BASE}/ws/bac/me`);
  if (!res.ok) throw new Error(await explain(res, `Could not work that out: ${res.status}`));
  return res.json();
}

/** Everyone the machine has poured for today, worst first. Admins only. */
export async function fetchBarBac(): Promise<UserBac[]> {
  const res = await fetch(`${API_BASE}/ws/bac`);
  if (!res.ok) throw new Error(await explain(res, `Could not read that: ${res.status}`));
  return (await res.json()).people;
}

// --- the picture behind the menu ---

export async function uploadBackground(file: File): Promise<{ url: string }> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/ws/background`, { method: "POST", body: formData });
  if (!res.ok) throw new Error(await explain(res, `Could not save that picture: ${res.status}`));
  return res.json();
}

/**
 * Hand the machine an address and let it fetch the picture itself, as the
 * drink and ingredient pictures do. The tablet at the bar is the one place
 * with nothing on it to upload, so this is how a background usually arrives.
 */
export async function backgroundFromUrl(url: string): Promise<{ url: string }> {
  const formData = new FormData();
  formData.append("url", url);
  const res = await fetch(`${API_BASE}/ws/background`, { method: "POST", body: formData });
  if (!res.ok) throw new Error(await explain(res, `Could not fetch that picture: ${res.status}`));
  return res.json();
}

export async function clearBackground(): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/background`, { method: "DELETE" });
  if (!res.ok) throw new Error(await explain(res, `Could not remove it: ${res.status}`));
}

// --- your own account ---
//
// Separate from the people endpoints above, which are an administrator editing
// somebody else. "me" cannot be got wrong, where /ws/users/<id> would have to
// decide per request whether the caller is allowed to be talking about that id.

/** The account this browser is logged in as. */
export async function fetchMe(): Promise<UserAccount> {
  const res = await fetch(`${API_BASE}/ws/users/me`);
  if (!res.ok) throw new Error(await explain(res, `Could not read your account: ${res.status}`));
  return res.json();
}

/**
 * Change your own account. Anything left out is left alone.
 *
 * Not your name and not your role: both are an administrator's job. Changing a
 * password you already have needs the old one, because a glass is a bearer
 * token -- whoever picks it up is logged in as its owner.
 */
export async function saveProfile(update: ProfileUpdate): Promise<UserAccount> {
  const res = await fetch(`${API_BASE}/ws/users/me`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(update),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not save that: ${res.status}`));
  return res.json();
}

/** What somebody drinks out of: on no pump, holding nothing. */
export async function fetchGlasses(): Promise<Vessel[]> {
  return listVessels("glassware");
}

/**
 * Enter one or more vessels. `count` above 1 makes that many of the same.
 *
 * A list either way, because one call can enter a case of six -- and a
 * response shape that changed with the count is a response nothing could be
 * written against.
 */
export async function createVessels(draft: VesselDraft): Promise<Vessel[]> {
  const res = await fetch(`${API_BASE}/ws/vessels`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(draft),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not add it: ${res.status}`));
  return ((await res.json()) as VesselList).vessels;
}

/** The one vessel a caller that means one gets back. */
export async function createGlass(draft: VesselDraft): Promise<Vessel> {
  const [made] = await createVessels(draft);
  return made;
}

export async function saveGlass(id: number, draft: VesselDraft): Promise<Vessel> {
  const res = await fetch(`${API_BASE}/ws/vessels/${id}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(draft),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not save it: ${res.status}`));
  return res.json();
}

export async function deleteGlass(id: number): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/vessels/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error(await explain(res, `Could not remove it: ${res.status}`));
}

/** Everything back on the shelf. What closing time looks like. */
export async function releaseAllGlasses(): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/vessels/release`, { method: "POST" });
  if (!res.ok) throw new Error(await explain(res, `Could not clear them: ${res.status}`));
}

// --- People ---
//
// Administrators only: anyone who can edit this list can promote themselves,
// so editing it and being an admin are the same privilege.

export async function fetchUsers(): Promise<UserAccount[]> {
  const res = await fetch(`${API_BASE}/ws/users`);
  if (!res.ok) throw new Error(await explain(res, `Failed to fetch people: ${res.status}`));
  return res.json();
}

export async function createUser(draft: UserDraft): Promise<UserAccount> {
  const res = await fetch(`${API_BASE}/ws/users`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(draft),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not add them: ${res.status}`));
  return res.json();
}

/** Only what is sent changes. A blank password leaves the stored one alone. */
export async function saveUser(id: number, draft: UserDraft): Promise<UserAccount> {
  const res = await fetch(`${API_BASE}/ws/users/${id}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(draft),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not save them: ${res.status}`));
  return res.json();
}

export async function deleteUser(id: number): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/users/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error(await explain(res, `Could not remove them: ${res.status}`));
}

export async function fetchStatus(): Promise<HardwareStatus> {
  const res = await fetch(`${API_BASE}/ws/status`);
  if (!res.ok) throw new Error(`Status check failed: ${res.status}`);
  return res.json();
}

/** `all` includes recipes taken off the menu, and requires a login. */
export async function fetchDrinks(opts: { all?: boolean } = {}): Promise<Drink[]> {
  const res = await fetch(`${API_BASE}/ws/drinks${opts.all ? "?all=1" : ""}`);
  if (!res.ok) throw new Error(`Failed to fetch drinks: ${res.status}`);
  return res.json();
}

export async function pourDrink(
  drinkId: number,
  pourVolumes: { ingredient_id: number; requested_id?: number; ml: number }[],
  opts: {
    accepted_substitutions?: Record<string, number>;
    /** A batch is exempt from the everyday per-ingredient ceiling. */
    batch?: boolean;
    /** Full speed whatever the bar has set, for a pour nobody is measuring. */
    fast?: boolean;
  } = {}
): Promise<string> {
  // Keyed by id: a name stops matching the moment an ingredient is renamed.
  const volumes: PourRequest["volumes"] = {};
  for (const v of pourVolumes) {
    const key = String(v.requested_id ?? v.ingredient_id);
    volumes[key] = (volumes[key] ?? 0) + v.ml;
  }
  for (const key of Object.keys(volumes)) volumes[key] = Math.round(volumes[key]);
  const order: PourRequest = {
    volumes,
    ...(opts.accepted_substitutions ? { accepted_substitutions: opts.accepted_substitutions } : {}),
    ...(opts.batch ? { batch: true } : {}),
    ...(opts.fast ? { fast: true } : {}),
  };
  const res = await fetch(`${API_BASE}/ws/drink/${drinkId}/pour`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(order),
  });
  if (!res.ok) {
    if (res.status === 503) throw new Error(await explain(res, "Bartendro is busy"));
    if (res.status === 500) throw new Error("Bartendro hardware error");
    throw new Error(await explain(res, `Pour failed: ${res.status}`));
  }
  const text = await res.text();
  if (text.trim() === "login required") throw new Error("Login required");
  return text;
}

/**
 * Run an action that answers with `{ok, message}`.
 *
 * These used to answer with a bare string -- empty for success, the complaint
 * otherwise -- which callers could not tell apart from a proxy's error page,
 * and which made `/ws/reset` answering "ok" look like a failure whose message
 * was the word "ok". Rejects so callers can just await it.
 *
 * POST by default, because everything reached through here makes the machine
 * do something. They were GETs, which meant a link was enough to run a clean
 * cycle or pour a shot on somebody else's bar. Callers that mean DELETE say
 * so and are left alone.
 */
async function act(path: string, init?: RequestInit): Promise<void> {
  const res = await fetch(`${API_BASE}${path}`, { method: "POST", ...init });
  if (res.status === 401) throw new Error("Log in first");
  if (!res.ok) throw new Error(await explain(res, `Failed: ${res.status}`));
  const body = (await res.json().catch(() => null)) as Outcome | null;
  if (body && body.ok === false) throw new Error(body.message || "That did not work");
}

/** What a guest could have a shot of. Public, like the menu. */
export async function fetchShots(): Promise<ShotList> {
  const res = await fetch(`${API_BASE}/ws/shots`);
  if (!res.ok) throw new Error(await explain(res, `Could not read the shots: ${res.status}`));
  return res.json();
}

export async function pourShot(ingredientId: number): Promise<void> {
  await act(`/ws/shots/${ingredientId}`);
}

export async function fetchOptions(): Promise<SystemOptions> {
  const res = await fetch(`${API_BASE}/ws/options`);
  if (!res.ok) throw new Error(`Failed to fetch options: ${res.status}`);
  const data = await res.json();
  return data.options;
}

export async function saveOptions(options: OptionsPatch): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/options`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ options, logout: false }),
  });
  if (!res.ok) throw new Error(`Failed to save options: ${res.status}`);
}

// --- Dispensers ---

export async function fetchDispensers(): Promise<DispenserInfo[]> {
  const res = await fetch(`${API_BASE}/ws/dispensers`);
  if (!res.ok) throw new Error(`Failed to fetch dispensers: ${res.status}`);
  return res.json();
}

/**
 * Say what is on a pump.
 *
 * An ingredient and nothing else is the everyday answer and the one the
 * dropdown beside each pump sends. Size and fill are the same act saying more,
 * for a bar that wants its levels counted; a price is not among them, because
 * the rate is the catalogue's and is said on the ingredients page.
 *
 * Returns the vessel, so the card can be right before any refetch lands.
 */
export async function loadDispenser(id: number, what: DispenserLoad): Promise<Vessel> {
  const res = await fetch(`${API_BASE}/ws/dispenser/${id}/load`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(what),
  });
  if (!res.ok) throw new Error(await explain(res, "Could not load that pump"));
  return res.json();
}

/** Take whatever is on a pump off it. A tagged vessel goes to the shelf with
 *  what is in it; an untagged one has no identity off the pump and is gone. */
export const unloadDispenser = (id: number) => act(`/ws/dispenser/${id}/unload`);

export const dispenserOn = (id: number) => act(`/ws/dispenser/${id}/on`);
export const dispenserReverse = (id: number) => act(`/ws/dispenser/${id}/on/reverse`);
export const dispenserOff = (id: number) => act(`/ws/dispenser/${id}/off`);
export const dispenserTest = (id: number) => act(`/ws/dispenser/${id}/test`);
export const cleanAll = () => act("/ws/clean");
export const resetSystem = () => act("/ws/reset");

// --- Ingredient ---

export async function fetchIngredients(): Promise<Ingredient[]> {
  const res = await fetch(`${API_BASE}/ws/ingredients`);
  if (!res.ok) throw new Error(`Failed to fetch ingredient: ${res.status}`);
  return res.json();
}

export async function saveIngredient(ingredient: IngredientDraft): Promise<{ id: number }> {
  const res = await fetch(`${API_BASE}/ws/ingredients/save`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(ingredient),
  });
  if (!res.ok) throw new Error(`Failed to save ingredient: ${res.status}`);
  return res.json();
}

/**
 * Re-file and reorder several ingredients at once.
 *
 * One drag renumbers a whole sibling group, so sending the rows separately
 * would walk the tree through states where two siblings share a rank -- and
 * strand it in one of them if the page died midway.
 */
/**
 * A fresh bottle, at whatever it cost this time.
 *
 * Its own address rather than a field on the ordinary save, which writes
 * brand, description, abv and character whether or not they were sent -- so a
 * screen that only wants to say "this one cost 24 now" would have to send the
 * whole catalogue row back to avoid blanking it.
 *
 * What has already been poured keeps the price it was poured at.
 */
export async function loadBottle(
  ingredientId: number,
  bottle: { bottle_ml?: number; bottle_cost?: number }
): Promise<{ id: number }> {
  const res = await fetch(`${API_BASE}/ws/ingredients/${ingredientId}/bottle`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(bottle),
  });
  if (!res.ok) throw new Error(await explain(res, `Could not save that: ${res.status}`));
  return res.json();
}

export async function saveIngredientsBulk(rows: IngredientPlacement[]): Promise<void> {
  if (rows.length === 0) return;
  const res = await fetch(`${API_BASE}/ws/ingredients/bulk`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(rows),
  });
  if (!res.ok) throw new Error(await explain(res, `Failed to re-file ingredients: ${res.status}`));
}

// --- Recipes ---

export async function saveRecipe(recipe: RecipeDraft): Promise<Drink> {
  const res = await fetch(`${API_BASE}/ws/recipe/save`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(recipe),
  });
  if (!res.ok) throw new Error(`Failed to save recipe: ${res.status}`);
  return res.json();
}

export async function bulkUpdateRecipes(
  ids: number[],
  changes: RecipeChanges
): Promise<{ updated: number }> {
  const res = await fetch(`${API_BASE}/ws/recipes/bulk`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ids, changes }),
  });
  if (!res.ok) throw new Error(`Bulk update failed: ${res.status}`);
  return res.json();
}

export async function bulkDeleteRecipes(ids: number[]): Promise<{ deleted: number }> {
  const res = await fetch(`${API_BASE}/ws/recipes/bulk/delete`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ids }),
  });
  if (!res.ok) throw new Error(`Bulk delete failed: ${res.status}`);
  return res.json();
}

export async function deleteRecipe(id: number): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/recipe/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error(`Failed to delete recipe: ${res.status}`);
}

/**
 * Send a picture, and where asked the picture it was cut from.
 *
 * `original` travels only when there is a new one -- a freshly chosen file.
 * Cropping something already stored sends the crop alone, and the machine
 * leaves the original it already has where it is, which is what stops each
 * adjustment being taken from the last one.
 */
async function uploadImage(
  path: string,
  file: File,
  mode: "light" | "dark",
  original?: File
): Promise<{ url: string }> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("mode", mode);
  if (original) formData.append("original", original);
  const res = await fetch(`${API_BASE}${path}`, { method: "POST", body: formData });
  if (!res.ok) throw new Error(`Image upload failed: ${res.status}`);
  return res.json();
}

/**
 * The uncropped picture behind a stored one, or "" where there is none.
 *
 * Asked before opening the frame on something already saved, so adjusting a
 * crop widens it rather than narrowing what is left. Anything stored before
 * originals were kept answers with nothing, which is not an error.
 */
export async function originalImage(url: string): Promise<string> {
  const res = await fetch(`${API_BASE}/ws/image/original?url=${encodeURIComponent(url)}`);
  if (!res.ok) throw new Error(`Could not look up the original: ${res.status}`);
  const body: { url: string } = await res.json();
  return body.url;
}

/**
 * Hand the machine an address and let it fetch the picture itself, rather than
 * downloading it here and posting the bytes straight back. It is resized on
 * arrival exactly as an uploaded file is.
 */
async function imageFromUrl(
  path: string,
  url: string,
  mode: "light" | "dark"
): Promise<{ url: string }> {
  const formData = new FormData();
  formData.append("url", url);
  formData.append("mode", mode);
  const res = await fetch(`${API_BASE}${path}`, { method: "POST", body: formData });
  if (!res.ok) throw new Error(await explain(res, `Could not fetch that picture: ${res.status}`));
  return res.json();
}

async function deleteImage(path: string, mode: "light" | "dark"): Promise<void> {
  const res = await fetch(`${API_BASE}${path}?mode=${mode}`, { method: "DELETE" });
  if (!res.ok) throw new Error(`Could not remove picture: ${res.status}`);
}

export const uploadDrinkImage = (
  id: number,
  file: File,
  mode: "light" | "dark" = "light",
  original?: File
) => uploadImage(`/ws/drink/${id}/image`, file, mode, original);

export const removeDrinkImage = (id: number, mode: "light" | "dark") =>
  deleteImage(`/ws/drink/${id}/image`, mode);

export const uploadIngredientImage = (
  id: number,
  file: File,
  mode: "light" | "dark" = "light",
  original?: File
) => uploadImage(`/ws/ingredient/${id}/image`, file, mode, original);

export const drinkImageFromUrl = (id: number, url: string, mode: "light" | "dark" = "light") =>
  imageFromUrl(`/ws/drink/${id}/image`, url, mode);

export const ingredientImageFromUrl = (id: number, url: string, mode: "light" | "dark" = "light") =>
  imageFromUrl(`/ws/ingredient/${id}/image`, url, mode);

export const removeIngredientImage = (id: number, mode: "light" | "dark") =>
  deleteImage(`/ws/ingredient/${id}/image`, mode);

// --- Network ---
//
// Changing the wifi mode pulls the rug out from under whatever connection the
// request arrived on, so the server applies it on a background thread and
// answers immediately. Anything after that is best-effort: the caller has to
// assume the reply to `saveNetwork` may be the last thing it ever hears.

export async function fetchNetwork(): Promise<NetworkStatus> {
  const res = await fetch(`${API_BASE}/ws/network`);
  if (!res.ok) throw new Error(`Failed to read network settings: ${res.status}`);
  return res.json();
}

export async function scanNetworks(): Promise<WifiNetwork[]> {
  const res = await fetch(`${API_BASE}/ws/network/scan`);
  if (!res.ok) {
    if (res.status === 503) throw new Error("Could not scan for networks");
    throw new Error(`Scan failed: ${res.status}`);
  }
  const data = await res.json();
  return data.networks;
}

/** Poll after a switch to find out whether it took. */
export async function fetchNetworkResult(): Promise<NetworkApplyResult> {
  const res = await fetch(`${API_BASE}/ws/network/result`);
  if (!res.ok) throw new Error(`Failed to read network status: ${res.status}`);
  return res.json();
}

export async function saveNetwork(
  config: NetworkConfig
): Promise<{ applying: boolean; target: string; ap_ip: string }> {
  const res = await fetch(`${API_BASE}/ws/network`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config),
  });
  if (!res.ok) {
    if (res.status === 503) throw new Error("A network change is already in progress");
    throw new Error(await explain(res, `Failed to apply network settings: ${res.status}`));
  }
  return res.json();
}

// --- Cleaning ---
//
// Left and right run half the machine at a time, for a bar where only one sink
// is in reach. cleanAll above does the whole row.

export const cleanLeft = () => act("/ws/clean/left");
export const cleanRight = () => act("/ws/clean/right");

/** Re-read every liquid level sensor and update each dispenser's state. */
export async function checkLevels(): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/checklevels`, { method: "POST" });
  if (!res.ok) {
    if (res.status === 503) throw new Error(await explain(res, "Bartendro is busy"));
    if (res.status === 400) throw new Error("Cannot check levels right now");
    throw new Error(`Level check failed: ${res.status}`);
  }
}

// --- Liquid level calibration ---

export async function fetchLiquidLevels(): Promise<LiquidLevelState> {
  const res = await fetch(`${API_BASE}/ws/liquidlevel`);
  if (!res.ok) throw new Error(`Failed to read liquid levels: ${res.status}`);
  return res.json();
}

/**
 * Calibration works by example: fill or empty the bottle to the point you want
 * to mark, then record whatever the sensor currently reads as that threshold.
 * `which` picks which of the two marks to set; `dispenser` is 0-based, or
 * "all" to set every dispenser at once.
 */
export async function setLiquidLevel(
  which: "low" | "out",
  dispenser: number | "all"
): Promise<void> {
  const target = dispenser === "all" ? "all" : String(dispenser);
  const res = await fetch(`${API_BASE}/ws/liquidlevel/${which}/${target}/set`, {
    method: "POST",
  });
  if (!res.ok) throw new Error(`Could not set the ${which} mark: ${res.status}`);
}

export async function testLiquidLevel(dispenser: number): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/liquidlevel/test/${dispenser}`, {
    method: "POST",
  });
  if (!res.ok) throw new Error(`Sensor test failed: ${res.status}`);
}

// --- Substitution classes ---

// --- Backup and restore ---

/** The browser saves the file; nothing comes back to us. */
export function downloadDatabaseUrl(): string {
  return `${API_BASE}/ws/download/bartendro.db`;
}

/**
 * Restore is two steps on purpose: the upload is validated as a real Bartendro
 * database before anything replaces the live one, so a wrong file fails before
 * it can do damage.
 */
export async function uploadDatabase(file: File): Promise<string> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/ws/upload`, { method: "POST", body: formData });
  if (!res.ok) {
    if (res.status === 400) throw new Error("That file is not a Bartendro database");
    throw new Error(`Upload failed: ${res.status}`);
  }
  // The server used to JSON-encode a string that was itself JSON, so this had
  // to parse twice. It answers with an object now.
  const data = (await res.json()) as { file_name: string };
  return data.file_name;
}

export async function confirmDatabaseUpload(fileName: string): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/upload/confirm`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ file_name: fileName }),
  });
  if (!res.ok) throw new Error(`Restore failed: ${res.status}`);
  const data = (await res.json()) as Outcome;
  if (!data.ok) throw new Error(data.message || "Restore failed");
}

/** Presentation settings, readable without logging in. */
export async function fetchDisplayOptions(): Promise<DisplayOptions> {
  const res = await fetch(`${API_BASE}/ws/display-options`);
  if (!res.ok) throw new Error(`Failed to read display options: ${res.status}`);
  return res.json();
}

// --- Reports ---

/** A period, either rolling (`hours`) or fixed (`begin`/`end`, epoch seconds). */
export type ReportWindow = { hours: number } | { begin: number; end: number };

function windowQuery(period: ReportWindow): string {
  return "hours" in period ? `?hours=${period.hours}` : `?begin=${period.begin}&end=${period.end}`;
}

export async function fetchPourReport(period: ReportWindow): Promise<PourReport> {
  const res = await fetch(`${API_BASE}/ws/reports/pours${windowQuery(period)}`);
  if (!res.ok) throw new Error(`Failed to fetch the report: ${res.status}`);
  return res.json();
}

/**
 * What may go on a screen the whole room can see.
 *
 * Its own endpoint rather than the report with fields dropped, because the
 * board hangs where guests can read it: no names, no ingredient volumes, no
 * money. See ws/report.py for the rule.
 */
export async function fetchPublicDashboard(period: ReportWindow): Promise<PublicDashboard> {
  const res = await fetch(`${API_BASE}/ws/dashboard${windowQuery(period)}`);
  if (!res.ok) throw new Error(`Could not read the dashboard: ${res.status}`);
  return res.json();
}

export async function fetchTrending(period: ReportWindow): Promise<Trending> {
  const res = await fetch(`${API_BASE}/ws/trending${windowQuery(period)}`);
  if (!res.ok) throw new Error(`Failed to fetch what is trending: ${res.status}`);
  return res.json();
}

export async function fetchDebugInfo(): Promise<DebugInfo> {
  const res = await fetch(`${API_BASE}/ws/debug`);
  if (!res.ok) throw new Error(`Failed to fetch debug information: ${res.status}`);
  return res.json();
}

// --- Menu sections ---

export async function fetchStyles(): Promise<DrinkStyle[]> {
  const res = await fetch(`${API_BASE}/ws/styles`);
  if (!res.ok) throw new Error(`Failed to fetch menu sections: ${res.status}`);
  return res.json();
}

/** The whole list travels: reordering one section renumbers its neighbours. */
export async function saveStyles(styles: StyleDraft[]): Promise<DrinkStyle[]> {
  const res = await fetch(`${API_BASE}/ws/styles/save`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(styles),
  });
  if (!res.ok) throw new Error(await explain(res, `Failed to save menu sections: ${res.status}`));
  return res.json();
}

export async function deleteStyle(id: number): Promise<{ unfiled: number }> {
  const res = await fetch(`${API_BASE}/ws/styles/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error(`Failed to remove the section: ${res.status}`);
  return res.json();
}

/** Where drinks sit: one drag renumbers everything it landed among. */
export async function arrangeRecipes(rows: MenuPlacement[]): Promise<void> {
  if (rows.length === 0) return;
  const res = await fetch(`${API_BASE}/ws/recipes/arrange`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(rows),
  });
  if (!res.ok) throw new Error(await explain(res, `Failed to rearrange the menu: ${res.status}`));
}

/**
 * Replace what an ingredient is made of.
 *
 * Wholesale, because the shares only mean anything together -- sending half of
 * them would leave a recipe nobody wrote. An empty list makes it an ordinary
 * ingredient again.
 */
export async function saveIngredientComponents(
  id: number,
  components: ComponentDraft[]
): Promise<IngredientComponent[]> {
  const res = await fetch(`${API_BASE}/ws/ingredients/${id}/components`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(components),
  });
  if (!res.ok) throw new Error(await explain(res, `Failed to save the recipe: ${res.status}`));
  return res.json();
}

/**
 * Put every pump's light back to what it should be showing.
 *
 * The patterns live in the dispensers' own memory, so a power cycle forgets
 * them and swapping a board brings back whatever that one was told last. The
 * count is pumps that ended up saying something -- in practice the ones
 * flashing because they are empty or faulted.
 */
export async function relightDispensers(): Promise<{ lit: number }> {
  const res = await fetch(`${API_BASE}/ws/dispensers/leds`, { method: "POST" });
  if (!res.ok) throw new Error(`Failed to set the lights: ${res.status}`);
  return res.json();
}

/**
 * Light one pump and darken the rest, so somebody can find it.
 *
 * The machine puts the others back on its own after the seconds it answers
 * with -- a screen locked or a tab closed mid-hunt must not be able to leave a
 * working bar looking broken.
 */
export async function pointAtDispenser(
  id: number
): Promise<{ dispenser_id: number; seconds: number }> {
  const res = await fetch(`${API_BASE}/ws/dispensers/${id}/point`, { method: "POST" });
  if (!res.ok) throw new Error(await explain(res, `Could not light it: ${res.status}`));
  return res.json();
}

/**
 * Start the server again.
 *
 * Some things are settled once, when the process comes up -- whether there is
 * hardware, and how many dispensers answered -- so a setting that changes
 * those does nothing until it is read again.
 */
export async function restartServer(): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/restart`, { method: "POST" });
  if (!res.ok) throw new Error(`Failed to restart: ${res.status}`);
}

export async function fetchAdvisor(): Promise<import("./types").AdvisorData> {
  const res = await fetch(API_BASE + "/ws/advisor");
  if (!res.ok) throw new Error("Unable to load inventory");
  return res.json();
}

export async function setPantry(name: string, stocked: boolean | null) {
  const res = await fetch(API_BASE + "/ws/advisor/pantry", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, stocked }),
  });
  if (!res.ok) throw new Error("Could not update pantry");
}

const seen = new Map<number, number>();
export function recordInterest(id: number) {
  const day = Math.floor(Date.now() / 86400000);
  if (seen.get(id) === day) return;
  seen.set(id, day);
  void fetch(API_BASE + "/ws/advisor/interest/" + id, { method: "POST" })
    .then((res) => {
      if (!res.ok) seen.delete(id);
    })
    .catch(() => seen.delete(id));
}

export async function mergeProducts(source: number, target: number) {
  const res = await fetch(API_BASE + "/ws/ingredients/merge", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source, target }),
  });
  if (!res.ok) throw new Error(await explain(res, "Could not merge ingredients"));
}

export async function recoverPump(port: number): Promise<Outcome> {
  const res = await fetch(API_BASE + "/ws/dispenser/" + port + "/recover", { method: "POST" });
  if (!res.ok) throw new Error(await explain(res, "Could not check this pump"));
  return res.json();
}
