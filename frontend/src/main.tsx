import { StrictMode, lazy, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider, Navigate } from "react-router-dom";
import "./index.css";
import { Toaster } from "@/components/ui/sonner";
import { AuthProvider } from "@/context/AuthContext";
import { ThemeProvider } from "@/context/ThemeContext";
import { StatusProvider } from "@/context/StatusContext";
import { ChangesProvider } from "@/context/ChangesContext";
import { DisplayOptionsProvider } from "@/context/DisplayOptionsContext";
import { useAppUpdate } from "@/hooks/useAppUpdate";
import AdminPageError from "@/components/AdminPageError";
import AppLayout from "@/components/AppLayout";
import ProtectedRoute from "@/components/ProtectedRoute";
import HomePage from "@/pages/HomePage";
import LoginPage from "@/pages/LoginPage";
import Waiting from "./components/Waiting";
import { HARDWARE, SETTINGS, SYSTEM } from "@/lib/adminRoutes";

// The admin pages are a small fraction of sessions and pull in the editor's
// combobox, select and dialog machinery. Keeping them out of the entry chunk
// means a customer walking up to the kiosk never downloads them.
const MenuPage = lazy(() => import("@/pages/admin/MenuPage"));
const BatchPage = lazy(() => import("@/pages/admin/BatchPage"));
const SectionMenu = lazy(() => import("@/components/SectionMenu"));
const PumpsPage = lazy(() => import("@/pages/admin/PumpsPage"));
const ExperiencePage = lazy(() => import("@/pages/admin/ExperiencePage"));
const OptimizePage = lazy(() => import("@/pages/admin/OptimizePage"));
const DispensersPage = lazy(() => import("@/pages/admin/DispensersPage"));
const IngredientsPage = lazy(() => import("@/pages/admin/IngredientsPage"));
const DrinksPage = lazy(() => import("@/pages/admin/DrinksPage"));
const NetworkPage = lazy(() => import("@/pages/admin/NetworkPage"));
const EmailPage = lazy(() => import("@/pages/admin/EmailPage"));
const LiquidLevelPage = lazy(() => import("@/pages/admin/LiquidLevelPage"));
const MaintenancePage = lazy(() => import("@/pages/admin/MaintenancePage"));
const BackupPage = lazy(() => import("@/pages/admin/BackupPage"));
const PeoplePage = lazy(() => import("@/pages/admin/PeoplePage"));
const GlassesPage = lazy(() => import("@/pages/admin/GlassesPage"));
const ScannerPage = lazy(() => import("@/pages/ScannerPage"));
const SoundsPage = lazy(() => import("./pages/admin/SoundsPage"));
const DevicesPage = lazy(() => import("@/pages/admin/DevicesPage"));
const TagsPage = lazy(() => import("@/pages/admin/TagsPage"));
const WristbandsPage = lazy(() => import("@/pages/admin/WristbandsPage"));
const PairPage = lazy(() => import("@/pages/PairPage"));
const ShotsPage = lazy(() => import("./pages/ShotsPage"));
const OrdersPage = lazy(() => import("@/pages/admin/OrdersPage"));
const ProfilePage = lazy(() => import("@/pages/ProfilePage"));
const MyDrinksPage = lazy(() => import("@/pages/MyDrinksPage"));
// Both boards are chunks of their own: the wall display is loaded by one
// browser in the building and the admin one by nobody during service.
const DashboardPage = lazy(() => import("@/pages/DashboardPage"));
const AdminDashboardPage = lazy(() => import("@/pages/admin/DashboardPage"));
const DebugPage = lazy(() => import("./pages/admin/DebugPage"));

const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      { path: "/", element: <HomePage /> },
      { path: "/login", element: <LoginPage /> },
      {
        // Open, like the login beside it: a screen being paired is not yet
        // anything, which is the state pairing gets it out of.
        path: "/pair",
        element: (
          <Suspense fallback={<Waiting />}>
            <PairPage />
          </Suspense>
        ),
      },
      {
        // Public: a phone paired as a scanner is logged into nothing. The page
        // says so to anything that is neither staff nor a scanner, and the
        // POST behind it refuses one.
        path: "/scanner",
        element: (
          <Suspense fallback={<Waiting />}>
            <ScannerPage />
          </Suspense>
        ),
      },
      {
        // Public like the menu: the screen somebody walks up to is not logged
        // into anything, and pouring still obeys the bar's own login rule.
        path: "/shots",
        element: (
          <Suspense fallback={<Waiting />}>
            <ShotsPage />
          </Suspense>
        ),
      },
      {
        // Public on purpose: it hangs on a wall where the party can see it,
        // and the endpoint behind it sends nothing a guest may not read.
        path: "/dashboard",
        element: (
          <Suspense fallback={<Waiting />}>
            <DashboardPage />
          </Suspense>
        ),
      },
      // Anything else goes to the drinks. A mistyped address on a machine in a
      // bar should put the menu up, not a stack trace.
      { path: "*", element: <Navigate to="/" replace /> },
      {
        // Your own account. A guest who tapped a glass has one.
        element: <ProtectedRoute />,
        children: [
          {
            path: "/me",
            element: (
              <Suspense fallback={<Waiting />}>
                <ProfilePage />
              </Suspense>
            ),
          },
          {
            // What you have had, which is a screen rather than a card at the
            // bottom of the settings: an evening is fifty rows on a good night.
            path: "/me/drinks",
            element: (
              <Suspense fallback={<Waiting />}>
                <MyDrinksPage />
              </Suspense>
            ),
          },
        ],
      },
      {
        element: <ProtectedRoute staffOnly />,
        children: [
          {
            path: "/admin/optimize",
            errorElement: <AdminPageError />,
            element: (
              <Suspense fallback={<Waiting />}>
                <OptimizePage />
              </Suspense>
            ),
          },
          {
            path: "/admin/dispensers",
            element: (
              <Suspense fallback={<Waiting />}>
                <DispensersPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/drinks",
            errorElement: <AdminPageError />,
            element: (
              <Suspense fallback={<Waiting />}>
                <DrinksPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/ingredients",
            element: (
              <Suspense fallback={<Waiting />}>
                <IngredientsPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/levels",
            element: (
              <Suspense fallback={<Waiting />}>
                <LiquidLevelPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/maintenance",
            element: (
              <Suspense fallback={<Waiting />}>
                <MaintenancePage />
              </Suspense>
            ),
          },
          {
            // Substitution classes became categories on the ingredient itself.
            path: "/admin/substitutions",
            element: <Navigate to="/admin/ingredients" replace />,
          },
          {
            // Pours answered what the dashboard answers, with fewer figures.
            path: "/admin/reports",
            element: <Navigate to="/admin/dashboard" replace />,
          },
          {
            path: "/admin/debug",
            element: (
              <Suspense fallback={<Waiting />}>
                <DebugPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/glasses",
            element: (
              <Suspense fallback={<Waiting />}>
                <GlassesPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/devices",
            element: (
              <Suspense fallback={<Waiting />}>
                <DevicesPage />
              </Suspense>
            ),
          },
          {
            // The vessels moved onto the page somebody is standing at with a
            // jug in their hand. There was a tab of their own with a list, a
            // form for a spare in a cupboard, and a second copy of the shapes
            // idea; none of the three earned it.
            path: "/admin/containers",
            element: <Navigate to="/admin/dispensers" replace />,
          },
          {
            path: "/admin/tags",
            element: (
              <Suspense fallback={<Waiting />}>
                <TagsPage />
              </Suspense>
            ),
          },
          {
            // What a tag may mean, and the tags themselves, were two screens
            // with nothing linking them. Both are Tags now.
            path: "/admin/nfc",
            element: <Navigate to="/admin/tags" replace />,
          },
          {
            path: "/admin/wristbands",
            element: (
              <Suspense fallback={<Waiting />}>
                <WristbandsPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/sounds",
            element: (
              <Suspense fallback={<Waiting />}>
                <SoundsPage />
              </Suspense>
            ),
          },
          {
            // What it was called while it was an admin tool.
            path: "/admin/scan",
            element: <Navigate to="/scanner" replace />,
          },
          {
            path: "/admin/dashboard",
            element: (
              <Suspense fallback={<Waiting />}>
                <AdminDashboardPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/orders",
            element: (
              <Suspense fallback={<Waiting />}>
                <OrdersPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/people",
            element: (
              <Suspense fallback={<Waiting />}>
                <PeoplePage />
              </Suspense>
            ),
          },
          {
            path: "/admin/backup",
            element: (
              <Suspense fallback={<Waiting />}>
                <BackupPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/email",
            element: (
              <Suspense fallback={<Waiting />}>
                <EmailPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/network",
            element: (
              <Suspense fallback={<Waiting />}>
                <NetworkPage />
              </Suspense>
            ),
          },
          {
            // Typed by hand by somebody trying to get in -- which is the whole
            // reason it exists. There was no /admin route at all, only the
            // sections beneath it, so it matched nothing and React Router
            // showed its own error page.
            path: "/admin",
            element: <Navigate to="/admin/dispensers" replace />,
          },
          {
            // The old combined options page split into Menu and Settings.
            path: "/admin/options",
            element: <Navigate to="/admin/menu" replace />,
          },
          {
            path: "/admin/batch",
            element: (
              <Suspense fallback={<Waiting />}>
                <BatchPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/menu",
            errorElement: <AdminPageError />,
            element: (
              <Suspense fallback={<Waiting />}>
                <MenuPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/experience",
            element: (
              <Suspense fallback={<Waiting />}>
                <ExperiencePage />
              </Suspense>
            ),
          },
          {
            path: "/admin/settings",
            element: (
              <Suspense fallback={<Waiting />}>
                <SectionMenu menu={SETTINGS} />
              </Suspense>
            ),
          },
          {
            path: "/admin/hardware",
            element: (
              <Suspense fallback={<Waiting />}>
                <SectionMenu menu={HARDWARE} />
              </Suspense>
            ),
          },
          {
            path: "/admin/system",
            element: (
              <Suspense fallback={<Waiting />}>
                <SectionMenu menu={SYSTEM} />
              </Suspense>
            ),
          },
          {
            path: "/admin/pumps",
            element: (
              <Suspense fallback={<Waiting />}>
                <PumpsPage />
              </Suspense>
            ),
          },
        ],
      },
    ],
  },
]);

/**
 * Reloads the page when the machine starts serving a different build.
 *
 * A component rather than a call inside the tree above, because a hook has to
 * live in one, and this one draws nothing.
 */
function AppUpdater() {
  useAppUpdate();
  return null;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider>
      <StatusProvider>
        {/* Inside the status provider, whose poll is the fallback delivery for
            the same count, and outside everything that holds fetched state --
            which is all of it, the display options included. */}
        <ChangesProvider>
          <DisplayOptionsProvider>
            <AuthProvider>
              {/* Inside the status provider, whose poll carries the build this
                  machine is serving, and outside the router, so one screen
                  watches for a deploy rather than every page doing it. */}
              <AppUpdater />
              <RouterProvider router={router} />
              <Toaster />
            </AuthProvider>
          </DisplayOptionsProvider>
        </ChangesProvider>
      </StatusProvider>
    </ThemeProvider>
  </StrictMode>
);
