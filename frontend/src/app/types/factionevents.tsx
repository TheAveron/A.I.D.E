/** One line of a faction's activity feed (GET /factions/{id}/activity). */
export interface FactionEventType {
    event_id: number;
    kind: string;
    actor_user_id: number | null;
    actor_name: string | null;
    target_user_id: number | null;
    target_name: string | null;
    detail: string | null;
    restricted: boolean;
    created_at: string;
}
