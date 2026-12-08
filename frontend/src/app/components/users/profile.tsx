import type { UserType } from "../../types/users";
import { Link } from "react-router";
import { useRole } from "../../hooks/factions/role";
import { useFaction } from "../../hooks/factions/faction";

function Profile({ value }: { value: UserType }) {
    const profile = value;

    const factionId = profile.faction_id?.toString() ?? null;
    const roleId = profile.role_id ?? null;

    const {
        faction,
        loading: factionLoading,
        error: factionError,
    } = useFaction(factionId);
    const { role, loading: roleLoading, error: roleError } = useRole(roleId);

    return (
        <div className="snippet-container user-container">
            {!factionError ? (
                !factionLoading ? (
                    <>
                        <div
                            className="info-header"
                            style={
                                profile.is_admin ||
                                profile.global_roles?.includes("train_admin") ||
                                profile.global_roles?.includes("money_admin")
                                    ? {
                                          justifyContent: "space-between",
                                      }
                                    : {}
                            }
                        >
                            <div className="info-title">{profile.username}</div>
                            {profile.is_admin && (
                                <div className="profile-role">
                                    Administrateur
                                </div>
                            )}
                            {profile.global_roles?.includes("train_admin") && (
                                <div className="profile-role">Admin trains</div>
                            )}
                            {profile.global_roles?.includes("money_admin") && (
                                <div className="profile-role">
                                    Admin monnaies
                                </div>
                            )}
                        </div>
                        <div className="info-values">
                            {faction ? (
                                <Link
                                    to={`/faction/${faction.faction_id}`}
                                    style={{ width: "100%" }}
                                >
                                    <div className="info-row">
                                        <span className="info-label">
                                            Faction:
                                        </span>
                                        <span className="info-value-field">
                                            {faction.name}
                                        </span>
                                    </div>
                                </Link>
                            ) : (
                                <div className="info-row">
                                    <span className="info-label">Faction:</span>
                                    <span className="info-value-field">
                                        Aucune
                                    </span>
                                </div>
                            )}
                            <div className="info-row">
                                <span className="info-label">Rôle:</span>
                                <span className="info-value-field">
                                    {!roleError
                                        ? !roleLoading
                                            ? role?.name
                                                ? role.name
                                                : "Aucun"
                                            : "Chargement..."
                                        : roleError}
                                </span>
                            </div>
                            {/* Only the account holder's own profile has the email (the server hides it from everyone else) */}
                            {profile.email !== undefined && (
                                <div className="info-row">
                                    <span className="info-label">Email:</span>
                                    <span className="info-value-field">
                                        {profile.email ?? "Non"}
                                    </span>
                                </div>
                            )}
                            {profile.mc_username && (
                                <div className="info-row">
                                    <span className="info-label">
                                        Pseudo Minecraft:
                                    </span>
                                    <span className="info-value-field">
                                        {profile.mc_username}
                                    </span>
                                </div>
                            )}
                            <div className="info-row">
                                <span className="info-label">Inscription:</span>
                                <span className="info-value-field">
                                    {new Date(
                                        profile.created_at,
                                    ).toLocaleDateString()}
                                </span>
                            </div>
                        </div>
                        {/* Plain text: line breaks kept, nothing interpreted */}
                        {profile.bio && (
                            <p className="profile-bio">{profile.bio}</p>
                        )}
                    </>
                ) : (
                    <p>Chargement...</p>
                )
            ) : (
                <p>{factionError}</p>
            )}
        </div>
    );
}

export default Profile;
