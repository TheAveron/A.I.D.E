import { useParams } from "react-router";

import PlayerProfile from "../../components/users/player_profile";
import { useUser } from "../../hooks/users/user";
import { useMe } from "../../hooks/users/me";
import { usePageTitle } from "../../utils/pagetitle";

function UserPage() {
    // /user/:userid - the page of the user in the URL (it used to always show
    // the logged-in user's own page, whoever's name was clicked).
    const { userid } = useParams();
    const { user, loading, error, refresh } = useUser(userid ?? null);
    usePageTitle(user?.username);
    const { user: me } = useMe();

    if (error || loading || !user) {
        return (
            <div className="information-container">
                <p role={error ? "alert" : undefined}>
                    {error ??
                        (loading ? "Chargement..." : "Utilisateur introuvable")}
                </p>
            </div>
        );
    }
    return (
        <PlayerProfile
            user={user}
            own={me?.user_id === user.user_id}
            onChanged={refresh}
        />
    );
}

export default UserPage;
