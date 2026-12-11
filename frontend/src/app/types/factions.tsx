import type { HookForm, HookResult } from "./hooks";

export interface FactionFormData {
    name: string;
    description: string | null;
    is_approved: boolean;
}

export interface FactionType extends FactionFormData {
    faction_id: number;
    created_at: string;
    // true: members are only taken through join requests
    requires_approval: boolean;
    // Set once the leader deleted the faction (it stays for past trades)
    deleted_at: string | null;
    /** "#rrggbb", also the default colour of its territories */
    color: string | null;
    /** The emblem image (public, changes with each new image), or null */
    emblem_url: string | null;
}

/** GET /factions/{id}/approval (members and admins) */
export interface FactionApprovalType {
    // "pending": never approved yet; "suspended": the staff withdrew it
    state: "approved" | "pending" | "suspended";
    /** Why the staff withdrew its approval, if it said */
    note: string | null;
    since: string | null;
}

export interface FactionHook extends HookResult {
    faction: FactionType | null;
    refresh: () => void;
}

export interface FactionsHook extends HookResult {
    factions: FactionType[] | null;
    refresh: () => void;
}

export type FactionFormHook = HookForm<FactionFormData>;
