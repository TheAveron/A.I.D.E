import PlayerProfile from "../../components/users/player_profile";
import { useMe } from "../../hooks/users/me";

/** The logged-in player's own page, as the others see it. */
function ProfileComponent() {
    const { user, loading, error } = useMe();

    if (error) {
        return (
            <div className="information-container">
                <p role="alert">{error}</p>
            </div>
        );
    }
    if (loading || !user) {
        return (
            <div className="information-container">
                <p>Chargement...</p>
            </div>
        );
    }
    return <PlayerProfile user={user} own />;
}

export default ProfileComponent;
