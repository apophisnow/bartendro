import { Outlet, useLocation } from "react-router-dom";
import MainNav from "./MainNav";
import AdminTabs from "./AdminTabs";
import SettingsBar from "./SettingsBar";
import { isSettingsRoute } from "@/lib/adminRoutes";
import { useAuth } from "@/context/AuthContext";

export default function AppLayout() {
  const { pathname } = useLocation();
  const { isAuthenticated } = useAuth();

  // The tabs are for operating the machine, so they only appear once you are
  // both signed in and actually in the admin area -- a guest at the drinks
  // menu never sees them. /admin/login is excluded: showing section tabs above
  // a login form invites clicks that just bounce back to it.
  const inAdmin = isAuthenticated && pathname.startsWith("/admin/");
  const inSettings = inAdmin && isSettingsRoute(pathname);

  return (
    <div className="min-h-screen bg-background">
      <MainNav />
      {inSettings ? <SettingsBar /> : inAdmin && <AdminTabs />}
      <Outlet />
    </div>
  );
}
