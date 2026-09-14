import type { BulkRow } from "./lib/ingredientTree";
import type {
  PourReport,
  Trending,
  DebugInfo,
  DrinkStyle,
  IngredientComponent,
  ShareMode,
} from "./types";
import type {
  Drink,
  Ingredient,
  DispenserInfo,
  SystemOptions,
  RecipeDraft,
  HardwareStatus,
  NetworkStatus,
  NetworkConfig,
  NetworkApplyResult,
  WifiNetwork,
  LiquidLevelState,
  DisplayOptions,
  Outcome,
} from "./types";

const API_BASE = "";

// --- Auth ---

export async function login(user: string, password: string): Promise<boolean> {
  await fetch(`${API_BASE}/admin/login`, {
    method: "POST",
    body: new URLSearchParams({ user, password }),
    redirect: "manual",
  });
  // The login form answers with a redirect on success and a re-rendered page on
  // failure, neither of which is worth parsing. Ask who we are instead.
  return checkAuth();
}

export async function logout(): Promise<void> {
  await fetch(`${API_BASE}/admin/logout`, { redirect: "manual" });
}

export async function checkAuth(): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/ws/session`);
    if (!res.ok) return false;
    const data = await res.json();
    return Boolean(data.authenticated);
  } catch {
    return false;
  }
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
  pourVolumes: { ingredient_id: number; ml: number }[],
  /** A batch is exempt from the everyday per-ingredient ceiling. */
  opts: { batch?: boolean } = {}
): Promise<string> {
  // Keyed by id: a name stops matching the moment an ingredient is renamed.
  const volumes: Record<string, number> = {};
  for (const v of pourVolumes) {
    volumes[String(v.ingredient_id)] = Math.round(v.ml);
  }
  const res = await fetch(`${API_BASE}/ws/drink/${drinkId}/pour`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(opts.batch ? { volumes, batch: true } : { volumes }),
  });
  if (!res.ok) {
    if (res.status === 503) throw new Error("Bartendro is busy");
    if (res.status === 400) {
      // The server says exactly what is wrong -- over a limit, not loaded --
      // and that is far more use than a generic refusal.
      const detail = await res.text().catch(() => "");
      throw new Error(detail.replace(/<[^>]*>/g, "").trim() || "Cannot make this drink right now");
    }
    if (res.status === 500) throw new Error("Bartendro hardware error");
    throw new Error(`Pour failed: ${res.status}`);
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
 */
async function act(path: string, init?: RequestInit): Promise<void> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (res.status === 401) throw new Error("Log in first");
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(detail.replace(/<[^>]*>/g, "").trim() || `Failed: ${res.status}`);
  }
  const body = (await res.json().catch(() => null)) as Outcome | null;
  if (body && body.ok === false) throw new Error(body.message || "That did not work");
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

export async function saveOptions(options: Partial<SystemOptions>): Promise<{ reload: boolean }> {
  const res = await fetch(`${API_BASE}/ws/options`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ options, logout: false }),
  });
  if (!res.ok) throw new Error(`Failed to save options: ${res.status}`);
  return res.json();
}

// --- Dispensers ---

export async function fetchDispensers(): Promise<DispenserInfo[]> {
  const res = await fetch(`${API_BASE}/ws/dispensers`);
  if (!res.ok) throw new Error(`Failed to fetch dispensers: ${res.status}`);
  return res.json();
}

/** Each row carries only what it means to change; the rest is left alone. */
export async function saveDispensers(
  config: { id: number; ingredient_id?: number; led_color?: string }[]
): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/dispensers/save`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config),
  });
  if (!res.ok) throw new Error(`Failed to save dispensers: ${res.status}`);
}

export const dispenserOn = (id: number) => act(`/ws/dispenser/${id}/on`);
export const dispenserReverse = (id: number) => act(`/ws/dispenser/${id}/on/reverse`);
export const dispenserOff = (id: number) => act(`/ws/dispenser/${id}/off`);
export const dispenserTest = (id: number) => act(`/ws/dispenser/${id}/test`);
export const cleanAll = () => act("/ws/clean");
export const resetSystem = () => act("/ws/reset");

/** Ping every pump that should be there. Rejects naming the one that did not. */
export const testChain = () => act("/ws/test");

// --- Ingredient ---

export async function fetchIngredients(): Promise<Ingredient[]> {
  const res = await fetch(`${API_BASE}/ws/ingredients`);
  if (!res.ok) throw new Error(`Failed to fetch ingredient: ${res.status}`);
  return res.json();
}

export async function saveIngredient(ingredient: Partial<Ingredient>): Promise<{ id: number }> {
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
export async function saveIngredientsBulk(rows: BulkRow[]): Promise<void> {
  if (rows.length === 0) return;
  const res = await fetch(`${API_BASE}/ws/ingredients/bulk`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(rows),
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(detail.trim() || `Failed to re-file ingredients: ${res.status}`);
  }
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
  changes: { style?: string; available?: boolean }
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

async function uploadImage(
  path: string,
  file: File,
  mode: "light" | "dark"
): Promise<{ url: string }> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("mode", mode);
  const res = await fetch(`${API_BASE}${path}`, { method: "POST", body: formData });
  if (!res.ok) throw new Error(`Image upload failed: ${res.status}`);
  return res.json();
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
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    // The server explains exactly what went wrong -- unreachable, too big,
    // not a picture -- and that is far more useful than the status code.
    throw new Error(
      detail.replace(/<[^>]*>/g, "").trim() || `Could not fetch that picture: ${res.status}`
    );
  }
  return res.json();
}

async function deleteImage(path: string, mode: "light" | "dark"): Promise<void> {
  const res = await fetch(`${API_BASE}${path}?mode=${mode}`, { method: "DELETE" });
  if (!res.ok) throw new Error(`Could not remove picture: ${res.status}`);
}

export const uploadDrinkImage = (id: number, file: File, mode: "light" | "dark" = "light") =>
  uploadImage(`/ws/drink/${id}/image`, file, mode);

export const removeDrinkImage = (id: number, mode: "light" | "dark") =>
  deleteImage(`/ws/drink/${id}/image`, mode);

export const uploadIngredientImage = (id: number, file: File, mode: "light" | "dark" = "light") =>
  uploadImage(`/ws/ingredient/${id}/image`, file, mode);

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
    const detail = await res.text().catch(() => "");
    if (res.status === 400)
      throw new Error(detail.replace(/<[^>]*>/g, "").trim() || "Invalid network settings");
    if (res.status === 503) throw new Error("A network change is already in progress");
    throw new Error(`Failed to apply network settings: ${res.status}`);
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
  const res = await fetch(`${API_BASE}/ws/checklevels`);
  if (!res.ok) {
    if (res.status === 503) throw new Error("Bartendro is busy");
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
  const res = await fetch(`${API_BASE}/ws/liquidlevel/${which}/${target}/set`);
  if (!res.ok) throw new Error(`Could not set the ${which} mark: ${res.status}`);
}

export async function testLiquidLevel(dispenser: number): Promise<void> {
  const res = await fetch(`${API_BASE}/ws/liquidlevel/test/${dispenser}`);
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
export async function saveStyles(
  styles: { id: number; name: string; sort_order: number }[]
): Promise<DrinkStyle[]> {
  const res = await fetch(`${API_BASE}/ws/styles/save`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(styles),
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(detail.trim() || `Failed to save menu sections: ${res.status}`);
  }
  return res.json();
}

export async function deleteStyle(id: number): Promise<{ unfiled: number }> {
  const res = await fetch(`${API_BASE}/ws/styles/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error(`Failed to remove the section: ${res.status}`);
  return res.json();
}

/** Where drinks sit: one drag renumbers everything it landed among. */
export async function arrangeRecipes(
  rows: { id: number; style_id: number; sort_order: number }[]
): Promise<void> {
  if (rows.length === 0) return;
  const res = await fetch(`${API_BASE}/ws/recipes/arrange`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(rows),
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(detail.trim() || `Failed to rearrange the menu: ${res.status}`);
  }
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
  components: {
    component_id: number;
    parts: number;
    share_group: number;
    share_mode: ShareMode;
  }[]
): Promise<IngredientComponent[]> {
  const res = await fetch(`${API_BASE}/ws/ingredients/${id}/components`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(components),
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(detail.trim() || `Failed to save the recipe: ${res.status}`);
  }
  return res.json();
}

/**
 * Push every stored colour back to the pumps.
 *
 * The lights live in the dispensers' own memory, so a power cycle forgets
 * them and swapping a board brings back whatever that one was told last.
 */
export async function relightDispensers(): Promise<{ lit: number }> {
  const res = await fetch(`${API_BASE}/ws/dispensers/leds`, { method: "POST" });
  if (!res.ok) throw new Error(`Failed to set the lights: ${res.status}`);
  return res.json();
}

/**
 * Hand out a colour to every pump that has not been given one.
 *
 * `replace` redoes the lot. Left off, anything chosen by hand is kept: the
 * usual reason to press this twice is that a pump was added, and the second
 * press should not reshuffle a bar somebody has learned.
 */
export async function assignDispenserColors(replace = false): Promise<{ assigned: number }> {
  const res = await fetch(`${API_BASE}/ws/dispensers/leds/assign`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ replace }),
  });
  if (!res.ok) throw new Error(`Failed to hand out colours: ${res.status}`);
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
