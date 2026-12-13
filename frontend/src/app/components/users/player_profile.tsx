import { Link } from "react-router";

import PageHeader from "../common/page_header";
import UserAvatar from "../common/user_avatar";
import OfferList from "../offers/offerslist";
import TransactionsTable from "../transactions/transaction_table";
import Profile from "./profile";
import UserCreations from "./user_creations";
import type { UserType } from "../../types/users";
import ClearProfileButton from "./profile_moderation";
import { useMe } from "../../hooks/users/me";
import {
    GLOBAL_ROLES,
    GLOBAL_ROLE_LABELS,
    can,
} from "../../utils/permissions";


/**
 * A player's page, the same for everyone: who they are, what they built,
 * their offers and their trades. On their own page (`own`), a link to the
 * settings, where the profile is edited.
 */
export default function PlayerProfile({
    user,
    own,
    onChanged,
}: {
    user: UserType;
    own: boolean;
    /** Called once a moderator cleared the profile. */
    onChanged?: () => void;
}) {
    const { user: me } = useMe();
    const moderate =
        !own && can(me, "moderate_profiles") && (!!user.mc_username || !!user.bio);
    const staff = GLOBAL_ROLES.filter(
        (role) =>
            (role === "admin" && user.is_admin) ||
            user.global_roles?.includes(role),
    ).map((role) => GLOBAL_ROLE_LABELS[role]);

    return (
        <div className="information-container player-page">
            <PageHeader
                section={{
                    id: "compte",
                    label: own ? "Mon profil" : "Joueur",
                }}
                title={user.username}
                icon={
                    user.avatar_url ? (
                        <UserAvatar url={user.avatar_url} size="large" />
                    ) : undefined
                }
                description={
                    staff.length > 0
                        ? `Équipe du serveur : ${staff.join(", ")}`
                        : undefined
                }
                actions={
                    own ? (
                        <Link className="button button-quiet" to="/parametres">
                            Paramètres
                        </Link>
                    ) : moderate ? (
                        <ClearProfileButton
                            userId={user.user_id}
                            username={user.username}
                            onCleared={() => onChanged?.()}
                        />
                    ) : undefined
                }
            />
            <Profile value={user} />
            <UserCreations userId={user.user_id} />
            <OfferList userId={user.user_id.toString()} canCreate={own} />
            <TransactionsTable
                userId={user.user_id.toString()}
                hideWhenEmpty={!own}
            />
        </div>
    );
}
