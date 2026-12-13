import type { HookFormBase, HookResult } from "./hooks";

export interface UserBase {
    username: string;
}

export interface UserType extends UserBase {
    user_id: number;
    is_admin: boolean;
    // Server-wide roles ("admin", "train_admin", "money_admin"...), only on
    // /users/me
    global_roles?: string[];
    // What those roles allow (utils/permissions.ts), only on /users/me
    capabilities?: string[];
    // Only present on your own profile (/users/me)
    email?: string | null;
    created_at: string;
    faction_id: number | null;
    role_id: number | null;
    // Declared by the player, never checked against the game
    mc_username?: string | null;
    bio?: string | null;
    // The Discord profile picture, served by the site; null without one (only
    // on /users/me and a player's own page)
    avatar_url?: string | null;
    // False for an account created with Discord, until a password is set
    // (only on /users/me)
    has_password?: boolean;
    // False while the user's faction waits for (or lost) the staff's
    // approval (only on /users/me)
    faction_approved?: boolean;
}

export interface UserLoginForm extends UserBase {
    password: string;
}

export interface UserRegisterForm extends UserLoginForm {
    cpassword: string;
}

// What /auth/register accepts: nothing more than the credentials (admins are
// created on the server, never through the API).
export type UserRegisterData = UserLoginForm;

export interface UserHook extends HookResult {
    user: UserType | null;
    refresh: () => void;
}

export interface UsersHook extends HookResult {
    users: UserType[] | null;
    refresh: () => void;
}

export type AuthLoginHook = HookFormBase<UserLoginForm>;

export type AuthRegisterHook = HookFormBase<UserRegisterForm>;
