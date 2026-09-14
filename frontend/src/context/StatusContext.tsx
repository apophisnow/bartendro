import { createContext, useContext, useEffect, useState, useCallback } from "react";
import type { ReactNode } from "react";
import type { HardwareStatus } from "@/types";
import { fetchStatus } from "@/api";

const POLL_MS = 10000;

interface StatusContextType {
  status: HardwareStatus | null;
  /** True when the last poll could not reach the server at all. */
  offline: boolean;
  refresh: () => void;
}

const StatusContext = createContext<StatusContextType | null>(null);

export function StatusProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<HardwareStatus | null>(null);
  const [offline, setOffline] = useState(false);

  const [nonce, setNonce] = useState(0);
  const refresh = useCallback(() => setNonce((n) => n + 1), []);

  useEffect(() => {
    let alive = true;

    const poll = async () => {
      try {
        const next = await fetchStatus();
        if (!alive) return;
        setStatus(next);
        setOffline(false);
      } catch {
        // Losing the server is itself the thing worth reporting, so keep the
        // last known state and flag the connection rather than blanking out.
        if (alive) setOffline(true);
      }
    };

    void poll();
    const id = setInterval(poll, POLL_MS);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [nonce]);

  return (
    <StatusContext.Provider value={{ status, offline, refresh }}>{children}</StatusContext.Provider>
  );
}

export function useStatus() {
  const ctx = useContext(StatusContext);
  if (!ctx) throw new Error("useStatus must be used within StatusProvider");
  return ctx;
}
