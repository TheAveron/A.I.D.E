import { Link } from "react-router";

import PageHeader from "../common/page_header";
import UserAvatar from "../common/user_avatar";
import OfferList from "../offers/offerslist";
import TransactionsTable from "../transactions/transaction_table";
import Profile from "./profile";
import UserCreations from "./user_creations";
import type { UserType } from "../../types/users";

const STAFF_ROLES: [string, string][] = [
    ["admin", "Administrateur"],
    ["train_admin", "Admin trains"],
    ["money_admin", "Admin monnaies"],
    ["discord_admin", "Admin Discord"],
];

/**
 * A player's page, the same for everyone: who they are, what they built,
 * their offers and their trades. On their own page (`own`), a link to the
 * settings, where the profile is edited.
 */
export default function PlayerProfile({
    user,
    own,
}: {
    user: UserType;
    own: boolean;
}) {
    const staff = STAFF_ROLES.filter(
        ([role]) =>
            (role === "admin" && user.is_admin) ||
            user.global_roles?.includes(role),
    ).map(([, label]) => label);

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
