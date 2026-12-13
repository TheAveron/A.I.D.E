export type ThemePreference = "dark" | "light" | "system";

/** What the map shows (only what is hidden: anything new shows). */
export interface MapDisplay {
    hidden_layers: ("territories" | "stations" | "markers" | "players")[];
    hidden_kinds: string[];
    /** Faction ids; null for the players' own territories. */
    hidden_factions: (number | null)[];
}

export interface PreferencesType {
    theme: ThemePreference;
    map_display: MapDisplay | null;
    /** "Ne pas utiliser ma photo Discord" */
    hide_discord_avatar: boolean;
}

/** One kind of notification, and where the account gets it. */
export interface NotificationSetting {
    kind: string;
    label: string;
    group: string;
    /** false: a security notice, always on the site, never on Discord. */
    optional: boolean;
    site: boolean;
    discord: boolean;
}

export interface NotificationSettings {
    /** Private messages of the bot need a linked Discord account. */
    discord_linked: boolean;
    settings: NotificationSetting[];
}
