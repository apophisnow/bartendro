import { StrictMode, lazy, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider, Navigate } from "react-router-dom";
import "./index.css";
import { Toaster } from "@/components/ui/sonner";
import { AuthProvider } from "@/context/AuthContext";
import { ThemeProvider } from "@/context/ThemeContext";
import { StatusProvider } from "@/context/StatusContext";
import { DisplayOptionsProvider } from "@/context/DisplayOptionsContext";
import AppLayout from "@/components/AppLayout";
import ProtectedRoute from "@/components/ProtectedRoute";
import HomePage from "@/pages/HomePage";
import LoginPage from "@/pages/LoginPage";

// The admin pages are a small fraction of sessions and pull in the editor's
// combobox, select and dialog machinery. Keeping them out of the entry chunk
// means a customer walking up to the kiosk never downloads them.
const MenuPage = lazy(() => import("@/pages/admin/MenuPage"));
const BatchPage = lazy(() => import("@/pages/admin/BatchPage"));
const SettingsPage = lazy(() => import("@/pages/admin/SettingsPage"));
const DispensersPage = lazy(() => import("@/pages/admin/DispensersPage"));
const IngredientsPage = lazy(() => import("@/pages/admin/IngredientsPage"));
const DrinksPage = lazy(() => import("@/pages/admin/DrinksPage"));
const NetworkPage = lazy(() => import("@/pages/admin/NetworkPage"));
const LiquidLevelPage = lazy(() => import("@/pages/admin/LiquidLevelPage"));
const BackupPage = lazy(() => import("@/pages/admin/BackupPage"));
const PeoplePage = lazy(() => import("@/pages/admin/PeoplePage"));
const GlassesPage = lazy(() => import("@/pages/admin/GlassesPage"));
const ScanPage = lazy(() => import("@/pages/admin/ScanPage"));
const SoundsPage = lazy(() => import("./pages/admin/SoundsPage"));
const NfcPage = lazy(() => import("./pages/admin/NfcPage"));
const DevicesPage = lazy(() => import("@/pages/admin/DevicesPage"));
const TagsPage = lazy(() => import("@/pages/admin/TagsPage"));
const ContainersPage = lazy(() => import("@/pages/admin/ContainersPage"));
const PairPage = lazy(() => import("@/pages/PairPage"));
const ShotsPage = lazy(() => import("./pages/ShotsPage"));
const OrdersPage = lazy(() => import("@/pages/admin/OrdersPage"));
const ProfilePage = lazy(() => import("@/pages/ProfilePage"));
// Both boards are chunks of their own: the wall display is loaded by one
// browser in the building and the admin one by nobody during service.
const DashboardPage = lazy(() => import("@/pages/DashboardPage"));
const AdminDashboardPage = lazy(() => import("@/pages/admin/DashboardPage"));
const ReportPage = lazy(() => import("./pages/admin/ReportPage"));
const DebugPage = lazy(() => import("./pages/admin/DebugPage"));

function PageFallback() {
  return (
    <div className="flex justify-center pt-12">
      <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
    </div>
  );
}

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
          <Suspense fallback={<PageFallback />}>
            <PairPage />
          </Suspense>
        ),
      },
      {
        // Public like the menu: the screen somebody walks up to is not logged
        // into anything, and pouring still obeys the bar's own login rule.
        path: "/shots",
        element: (
          <Suspense fallback={<PageFallback />}>
            <ShotsPage />
          </Suspense>
        ),
      },
      {
        // Public on purpose: it hangs on a wall where the party can see it,
        // and the endpoint behind it sends nothing a guest may not read.
        path: "/dashboard",
        element: (
          <Suspense fallback={<PageFallback />}>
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
              <Suspense fallback={<PageFallback />}>
                <ProfilePage />
              </Suspense>
            ),
          },
        ],
      },
      {
        element: <ProtectedRoute staffOnly />,
        children: [
          {
            path: "/admin/dispensers",
            element: (
              <Suspense fallback={<PageFallback />}>
                <DispensersPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/drinks",
            element: (
              <Suspense fallback={<PageFallback />}>
                <DrinksPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/ingredients",
            element: (
              <Suspense fallback={<PageFallback />}>
                <IngredientsPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/levels",
            element: (
              <Suspense fallback={<PageFallback />}>
                <LiquidLevelPage />
              </Suspense>
            ),
          },
          {
            // Substitution classes became categories on the ingredient itself.
            path: "/admin/substitutions",
            element: <Navigate to="/admin/ingredients" replace />,
          },
          {
            path: "/admin/reports",
            element: (
              <Suspense fallback={<PageFallback />}>
                <ReportPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/debug",
            element: (
              <Suspense fallback={<PageFallback />}>
                <DebugPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/glasses",
            element: (
              <Suspense fallback={<PageFallback />}>
                <GlassesPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/devices",
            element: (
              <Suspense fallback={<PageFallback />}>
                <DevicesPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/containers",
            element: (
              <Suspense fallback={<PageFallback />}>
                <ContainersPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/tags",
            element: (
              <Suspense fallback={<PageFallback />}>
                <TagsPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/nfc",
            element: (
              <Suspense fallback={<PageFallback />}>
                <NfcPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/sounds",
            element: (
              <Suspense fallback={<PageFallback />}>
                <SoundsPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/scan",
            element: (
              <Suspense fallback={<PageFallback />}>
                <ScanPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/dashboard",
            element: (
              <Suspense fallback={<PageFallback />}>
                <AdminDashboardPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/orders",
            element: (
              <Suspense fallback={<PageFallback />}>
                <OrdersPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/people",
            element: (
              <Suspense fallback={<PageFallback />}>
                <PeoplePage />
              </Suspense>
            ),
          },
          {
            path: "/admin/backup",
            element: (
              <Suspense fallback={<PageFallback />}>
                <BackupPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/network",
            element: (
              <Suspense fallback={<PageFallback />}>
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
              <Suspense fallback={<PageFallback />}>
                <BatchPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/menu",
            element: (
              <Suspense fallback={<PageFallback />}>
                <MenuPage />
              </Suspense>
            ),
          },
          {
            path: "/admin/settings",
            element: (
              <Suspense fallback={<PageFallback />}>
                <SettingsPage />
              </Suspense>
            ),
          },
        ],
      },
    ],
  },
]);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider>
      <StatusProvider>
        <DisplayOptionsProvider>
          <AuthProvider>
            <RouterProvider router={router} />
            <Toaster />
          </AuthProvider>
        </DisplayOptionsProvider>
      </StatusProvider>
    </ThemeProvider>
  </StrictMode>
);
