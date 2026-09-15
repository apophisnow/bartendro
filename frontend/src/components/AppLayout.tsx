import { Outlet, useLocation } from "react-router-dom";
import MainNav from "./MainNav";
import AdminTabs from "./AdminTabs";
import SettingsBar from "./SettingsBar";
import { isSettingsRoute } from "@/lib/adminRoutes";
import { useAuth } from "@/context/AuthContext";
import { useGuestIdle } from "@/hooks/useGuestIdle";

export default function AppLayout() {
  const { pathname } = useLocation();
  const { isStaff } = useAuth();

  // Here rather than on a page, because the clock has to survive moving
  // between screens -- a guest reading the menu is exactly who it counts.
  useGuestIdle();

  // The tabs are for operating the machine, so they only appear once you are
  // both allowed to and actually in the admin area. A guest at the drinks
  // menu is authenticated and never sees them.
  const inAdmin = isStaff && pathname.startsWith("/admin/");
  // Settings itself is a tab now, so the tabs stay up on it. What a sub-page
  // still needs is the way back to the section it belongs to.
  const inSettingsSubPage = inAdmin && isSettingsRoute(pathname) && pathname !== "/admin/settings";

  return (
    <div className="min-h-screen bg-background">
      <MainNav />
      {inAdmin && <AdminTabs />}
      {inSettingsSubPage && <SettingsBar />}
      <Outlet />
    </div>
  );
}
