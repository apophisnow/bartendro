import { lazy, Suspense, useEffect } from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import MainNav from "./MainNav";
import Background from "./Background";
import AdminTabs from "./AdminTabs";
import SettingsBar from "./SettingsBar";
import WelcomeOverlay from "./WelcomeOverlay";
import { parentOf } from "@/lib/adminRoutes";
import { tapsHappenOn } from "@/lib/welcome";
import { useStatus } from "@/context/StatusContext";
import { useAuth } from "@/context/AuthContext";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { useGuestIdle } from "@/hooks/useGuestIdle";
import { useThemeVariables } from "@/hooks/useThemeVariables";

/**
 * Pages that render the top bar themselves, because they have controls that
 * belong in it.
 *
 * The bar takes a slot for exactly that, and the slot is filled by the page
 * -- which is below this one in the tree and so cannot hand anything upwards.
 * Rendering it here as well would give those pages two.
 */
const OWN_TOP_BAR = ["/", "/shots"];

// Shown once in a machine's life, so it has no business in the chunk a guest
// downloads to read the menu.
const SetupPage = lazy(() => import("@/pages/SetupPage"));

export default function AppLayout() {
  const { status, offline } = useStatus();
  const warning = !offline && status?.state === "error" && (
    <div role="alert" className="bg-destructive/10 px-4 py-2 text-center text-sm text-destructive">
      {status.message}
    </div>
  );
  const { pathname } = useLocation();
  const { isStaff, session } = useAuth();
  const { options: display } = useDisplayOptions();
  // The wrapper stops painting its own colour when there is a picture to show
  // through it. Cards and bars keep theirs, which is what keeps text legible
  // over a photograph -- along with the darkening the operator sets.
  const papered = Boolean(display.background_image);

  // Here rather than on a page, because the clock has to survive moving
  // between screens -- a guest reading the menu is exactly who it counts.
  useGuestIdle();

  // And here for the same reason: what the bar has said the machine should
  // look like belongs on the document, not on whichever screen is up.
  useThemeVariables();

  // What the browser tab says. index.html ships the default name, which is
  // what shows for the half-second before the machine answers; after that it
  // is whatever this bar called itself. Worth doing for the operator with a
  // tab open on each of two machines, which is the case the name exists for.
  useEffect(() => {
    document.title = display.machine_name;
  }, [display.machine_name]);

  // The tabs are for operating the machine, so they only appear once you are
  // both allowed to and actually in the admin area. A guest at the drinks
  // menu is authenticated and never sees them.
  const inAdmin = isStaff && pathname.startsWith("/admin/");
  // Settings itself is a tab now, so the tabs stay up on it. What a sub-page
  // still needs is the way back to the menu it was reached from.
  const parent = inAdmin ? parentOf(pathname) : null;

  // A machine nobody has claimed yet shows this and nothing else -- not the
  // menu, not the nav, not a way round it. There is no point offering drinks
  // from a machine whose settings anybody could walk into, and the state ends
  // the moment somebody sets a password.
  if (session.setup_pending) {
    return (
      <div className="min-h-screen bg-background">
        {warning}
        <Suspense fallback={null}>
          <SetupPage />
        </Suspense>
      </div>
    );
  }

  // A screen the bar paired as a display is a dashboard on a wall: it cannot
  // pour and is sent no tags, so the menu is a page of buttons that would all
  // refuse. Send it to the thing it is for. Only from the menu, so somebody who
  // has deliberately navigated elsewhere is not dragged back.
  if (session.device === "display" && pathname === "/") {
    return <Navigate to="/dashboard" replace />;
  }
  // And a scanner is a phone for reading tags into the staff pages. The menu
  // would be a page of drinks it is not allowed to pour.
  if (session.device === "scanner" && pathname === "/") {
    return <Navigate to="/scanner" replace />;
  }

  return (
    <div className={`min-h-screen ${papered ? "" : "bg-background"}`}>
      {/* Behind everything, and only there at all if the bar uploaded one. */}
      <Background />
      <div className="relative z-10">
        {!OWN_TOP_BAR.includes(pathname) && <MainNav />}
        {inAdmin && <AdminTabs />}
        {parent && <SettingsBar to={parent.to} title={parent.title} />}
        {warning}
        <Outlet />

        {/* Beside the idle clock above, because the two answer each other: that
            one logs a guest out wherever they were standing, and this is what
            asks the next person who they are. Mounted at the layout for the
            same reason -- it has to survive moving between the menu and the
            shots page, which are one machine and not a page and a detour off
            it. With "log in to dispense" on it is up from the start, because a
            menu you can browse but not pour from is a worse answer than being
            asked for a name. */}
        {tapsHappenOn(pathname) && (
          <WelcomeOverlay mustLogin={Boolean(display.must_login_to_dispense)} />
        )}
      </div>
    </div>
  );
}
