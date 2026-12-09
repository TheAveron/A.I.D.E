export type EventDimension = "overworld" | "nether" | "end";

/** An event of the server (faction_id null) or of a faction. */
export interface ServerEventType {
    event_id: number;
    faction_id: number | null;
    faction_name: string | null;
    title: string;
    description: string | null;
    starts_at: string;
    ends_at: string;
    place: string | null;
    dimension: EventDimension | null;
    x: number | null;
    z: number | null;
    author_user_id: number | null;
    author_name: string | null;
    cancelled_at: string | null;
    created_at: string;
    /** Whether the visitor may change or cancel it. */
    can_manage: boolean;
}
