/**
 * Selected sub-tab of Settings, kept in view state so other screens (the getting-started
 * checklist) can open Settings directly on a given tab.
 */

export type SettingsSubTab = "members" | "groups" | "audit" | "instance";

/** View-state key of the selected Settings sub-tab. */
export const SETTINGS_SUB_TAB_KEY = "settings.subTab";
