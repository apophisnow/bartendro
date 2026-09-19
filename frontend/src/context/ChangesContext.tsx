import { createContext, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { watchChanges } from "@/api";
import { useStatus } from "@/context/StatusContext";
import { currentRevision } from "@/lib/changes";

/**
 * How many times the machine has been written to.
 *
 * There is no store and no query cache: every page holds its own state and
 * fills it from a fetch on mount. Which is fine for the screen somebody is
 * standing at -- it re-reads after its own writes -- and no use at all for the
 * ones nobody is standing at. An operator who changed the background, a price,
 * a recipe or a bottle had to walk round the bar reloading tablets.
 *
 * So the machine counts writes and every screen watches the count. What
 * changed is deliberately not said; see bartendro/changes.py for why. A screen
 * reads its own data again, which is the one thing every screen already knows
 * how to do.
 *
 * Two ways in, on purpose. The stream arrives in the moment somebody writes.
 * The status poll every screen already makes carries the same number, and is
 * what a browser falls back to when the stream is not working -- a proxy that
 * buffers, a tab a phone put to sleep and did not wake cleanly. Preferring the
 * stream only while it says it is connected is the whole of the arbitration;
 * it is in lib/changes.ts, with the two ways of getting it wrong written down
 * as tests.
 */
const ChangesContext = createContext<{ revision: number } | null>(null);

export function ChangesProvider({ children }: { children: ReactNode }) {
  const { status } = useStatus();
  //: What the stream last said, and whether it is connected. Null until it
  //: has said anything, which is the state a browser that cannot hold one
  //: stays in for good.
  const [streamed, setStreamed] = useState<number | null>(null);
  const [live, setLive] = useState(false);

  useEffect(() => watchChanges(setStreamed, { onLive: setLive }), []);

  const revision = currentRevision({ revision: streamed, live }, status?.revision);

  return <ChangesContext.Provider value={{ revision }}>{children}</ChangesContext.Provider>;
}

export function useChanges() {
  const ctx = useContext(ChangesContext);
  if (!ctx) throw new Error("useChanges must be used within ChangesProvider");
  return ctx;
}
