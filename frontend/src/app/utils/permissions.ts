import type { UserType } from "../types/users";

/**
 * What a member of the staff may do (backend/app/core/permissions.py). The
 * server sends the logged-in user's capabilities on /users/me: the pages show
 * the staff's tools by capability, never by role.
 */
export type Capability =
    | "manage_accounts"
    | "manage_roles"
    | "delete_factions"
    | "manage_bot_key"
    | "view_full_audit"
    | "approve_factions"
    | "moderate_market"
    | "manage_currencies"
    | "manage_network"
    | "manage_address_codes"
    | "review_schematics"
    | "manage_announcements"
    | "manage_map"
    | "moderate_schematics"
    | "moderate_profiles"
    | "manage_discord";

/** Whether `user` (from useMe) holds `capability`. */
export function can(
    user: Pick<UserType, "capabilities"> | null | undefined,
    capability: Capability,
): boolean {
    return !!user?.capabilities?.includes(capability);
}

/** Whether `user` holds any capability (the administration page). */
export function isStaff(
    user: Pick<UserType, "capabilities"> | null | undefined,
): boolean {
    return !!user?.capabilities?.length;
}

/** The server-wide roles an admin can hand out, in display order. */
export const GLOBAL_ROLES = [
    "admin",
    "money_admin",
    "train_admin",
    "community_admin",
    "discord_admin",
] as const;

/** The staff's category each role holds (core/permissions.CATEGORIES). */
export const CATEGORY_LABELS: Record<string, string> = {
    admin: "Comptes et rôles",
    money_admin: "Économie",
    train_admin: "Réseau",
    community_admin: "Communauté",
    discord_admin: "Discord",
};

/** What each server-wide role is called on screen. */
export const GLOBAL_ROLE_LABELS: Record<string, string> = {
    admin: "Administrateur",
    train_admin: "Admin réseau",
    money_admin: "Admin économie",
    community_admin: "Admin communauté",
    discord_admin: "Admin Discord",
};
