/** What can be followed: a line (by its code), a station or a faction (by id). */
export type FollowTarget = "line" | "station" | "faction";

export interface FollowType {
    target: FollowTarget;
    key: string;
    name: string;
    color: string | null;
    /** The page of what is followed */
    link: string;
    created_at: string;
}

export interface FollowState {
    following: boolean;
}
