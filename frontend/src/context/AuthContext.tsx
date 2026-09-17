import { createContext, useContext, useState, useEffect, useCallback } from "react";
import type { ReactNode } from "react";
import type { Role, Session } from "@/types";
import {
  login as apiLogin,
  logout as apiLogout,
  checkAuth as apiCheckAuth,
  claimAccount as apiClaim,
} from "@/api";

/**
 * Who this browser is, and what that lets them do.
 *
 * Three roles. An admin runs the bar -- recipes, hardware, settings, people. A
 * staff member works it -- pours, cleans, calibrates, reads reports. A guest is
 * authenticated without being authorised: the machine knows who poured that
 * drink and nothing else follows from it.
 *
 * Nobody logged in reads as a guest rather than as a blank, because an
 * anonymous browser may do exactly what a guest may do. Screens ask one
 * question instead of two.
 */
interface AuthContextType {
  session: Session;
  isAuthenticated: boolean;
  /** Runs the bar. Everything under Settings, and the people list. */
  isAdmin: boolean;
  /** Works the bar. True for admins too -- they can do anything staff can. */
  isStaff: boolean;
  role: Role;
  isLoading: boolean;
  login: (name: string, password: string) => Promise<Session>;
  /** Finish an account somebody made for you, which also logs you in. */
  claim: (name: string, password: string, pin?: string) => Promise<Session>;
  logout: () => Promise<void>;
  /** Re-read who we are. Swiping a glass logs you in without going through
   * `login`, so the screen has to be able to catch up. */
  refresh: () => Promise<void>;
}

const NOBODY: Session = {
  authenticated: false,
  user: "",
  user_id: 0,
  role: "guest",
  photo: "",
  // Nobody is holding a glass, so there is no ceiling on a pour. Same figure
  // an unmeasured glass reports, and it means the same thing.
  glass_capacity_ml: 0,
  // Assume the machine is set up until it says otherwise. The optimistic way
  // round: a moment of the menu before the setup screen appears is better than
  // a setup screen flashing up on a machine that has been running for a year.
  setup_pending: false,
  setup_taken: false,
  // Which screen this is, as opposed to who is standing at it. Unpaired until
  // the machine says otherwise, and meaningless while devices_required is off.
  device: "",
  device_name: "",
  control_paired: false,
  devices_required: false,
  // Nothing to prove and nothing that will ask: a PIN is opt-in, and almost
  // nobody sets one.
  has_pin: false,
  pin_verified: false,
};

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session>(NOBODY);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    apiCheckAuth().then((who) => {
      setSession(who);
      setIsLoading(false);
    });
  }, []);

  const login = useCallback(async (name: string, password: string) => {
    const who = await apiLogin(name, password);
    setSession(who);
    return who;
  }, []);

  const claim = useCallback(async (name: string, password: string, pin = "") => {
    const who = await apiClaim(name, password, pin);
    setSession(who);
    return who;
  }, []);

  const logout = useCallback(async () => {
    await apiLogout();
    setSession(NOBODY);
  }, []);

  const refresh = useCallback(async () => {
    setSession(await apiCheckAuth());
  }, []);

  return (
    <AuthContext.Provider
      value={{
        session,
        isAuthenticated: session.authenticated,
        isAdmin: session.role === "admin",
        isStaff: session.role === "admin" || session.role === "staff",
        role: session.role,
        isLoading,
        login,
        claim,
        logout,
        refresh,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
