/**
 * Which admin pages belong to Settings rather than to the drink tabs.
 *
 * Kept out of the component file so the layout can ask the question without
 * importing a component, and so fast refresh keeps working.
 */
export const SETTINGS_ROUTES = [
  "/admin/settings",
  "/admin/people",
  "/admin/scan",
  "/admin/nfc",
  "/admin/tags",
  "/admin/containers",
  "/admin/devices",
  "/admin/sounds",
  "/admin/network",
  "/admin/levels",
  "/admin/backup",
  "/admin/reports",
  "/admin/debug",
];

export function isSettingsRoute(pathname: string) {
  return SETTINGS_ROUTES.includes(pathname);
}
