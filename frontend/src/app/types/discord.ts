export type DiscordFeed =
    | "server_announcements"
    | "line_notices"
    | "public_offers"
    | "schematics"
    | "network_board"
    | "events"
    | "site_status"
    | "staff_alerts";

export interface DiscordChannelType {
    channel_id: string;
    name: string;
    category: string | null;
    can_post: boolean;
    /** A forum takes one post per schematic; the other feeds go to text channels */
    kind: "text" | "forum";
}

export interface DiscordFeedType {
    feed: DiscordFeed;
    label: string;
    channel_id: string | null;
    channel_name: string | null;
    enabled: boolean;
    updated_at: string | null;
    updated_by: string | null;
}

export interface DiscordFailureType {
    outbox_id: number;
    feed: string;
    title: string;
    attempts: number;
    last_error: string | null;
    created_at: string;
}

export interface DiscordSettingsType {
    bot: {
        running: boolean;
        guild_name: string | null;
        last_seen_at: string | null;
        /** When the bot's key was generated: null, the bot cannot work */
        key_created_at: string | null;
    };
    feeds: DiscordFeedType[];
    factions: DiscordFactionChannelType[];
    channels: DiscordChannelType[];
    pending: number;
    failed: number;
    failures: DiscordFailureType[];
}

export interface DiscordFactionChannelType {
    faction_id: number;
    faction_name: string;
    channel_id: string | null;
    channel_name: string | null;
    enabled: boolean;
    /** Groups of the activity feed posted on the channel too. */
    journal_groups: string[];
    journal_choices: { group: string; label: string }[];
    updated_at: string | null;
    updated_by: string | null;
}
