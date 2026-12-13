export type TrainService = "O" | "E" | "F" | "L";

export interface TrainType {
    train_id: number;
    // "A-E07 Aurore": built by the server, never typed
    display_name: string;
    line: string;
    service: TrainService | null;
    number: number;
    common_name: string | null;
    // The name under the old convention ("MMP1-1")
    legacy_id: string | null;
    owner_user_id: number | null;
    owner_faction_id: number | null;
    owner_name: string | null;
    created_by_user_id: number | null;
    created_at: string;
    updated_at: string;
    retired_at: string | null;
}

export interface TrainHistoryType {
    history_id: number;
    action: "CREATED" | "UPDATED" | "RETIRED" | "RESTORED";
    old_name: string | null;
    new_name: string | null;
    actor_user_id: number | null;
    created_at: string;
}

export interface LineStationType {
    station_id: number;
    name: string;
    x: number;
    y: number | null;
    z: number;
    dimension: "overworld" | "nether" | "end";
}

export interface StopPlatformType {
    platform_id: number;
    name: string;
}

export interface LineStopType {
    position: number;
    station: LineStationType & { platforms: StopPlatformType[] };
    // Where to wait for a train going towards the last / the first stop
    platform_to_last: StopPlatformType | null;
    platform_to_first: StopPlatformType | null;
}

export interface LineType {
    line_id: number;
    code: string;
    name: string | null;
    color: string | null;
    description: string | null;
    owner_faction_id: number | null;
    stops: LineStopType[];
}

export interface TrainFilters {
    line?: string;
    service?: string;
    q?: string;
    includeRetired?: boolean;
    ownerUserId?: number | null;
    ownerFactionId?: number | null;
}

export interface PlatformType {
    platform_id: number;
    name: string;
    description: string | null;
}

export interface StationType extends LineStationType {
    description: string | null;
    /** The owning player; null when a faction owns the station */
    created_by_user_id: number | null;
    owner_faction_id: number | null;
    owner_name: string | null;
    created_at: string;
    updated_at: string;
    platforms: PlatformType[];
}

export const DIMENSIONS = {
    overworld: "Overworld",
    nether: "Nether",
    end: "End",
} as const;

export type LineStatus = "NORMAL" | "DISRUPTED" | "WORKS" | "CLOSED";

export interface LineNoticeType {
    notice_id: number;
    line_code: string;
    line_name: string | null;
    line_color: string | null;
    status: LineStatus;
    message: string;
    starts_at: string;
    ends_at: string | null;
    closed_at: string | null;
    author_name: string | null;
    created_at: string;
    // The notice applies now (false: it starts later)
    active: boolean;
}

export interface RouteStationType {
    station_id: number;
    name: string;
    dimension: "overworld" | "nether" | "end";
}

export interface RouteStepType {
    line_code: string;
    line_name: string | null;
    line_color: string | null;
    // O = omnibus, E = express
    service: "O" | "E";
    from_station: RouteStationType;
    to_station: RouteStationType;
    stops: number;
    distance: number;
    line_status: LineStatus | null;
    line_message: string | null;
}

export interface RouteType {
    from_station: RouteStationType;
    to_station: RouteStationType;
    found: boolean;
    transfers: number;
    stops: number;
    distance: number;
    steps: RouteStepType[];
}
