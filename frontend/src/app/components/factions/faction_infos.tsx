import { useMe } from "../../hooks/users/me";
import { useRole } from "../../hooks/factions/role";
import type { FactionType } from "../../types/factions";
import { ApprovalToggle } from "./approvaltoggle";
import FactionAddressCodes from "../addresscodes/faction_address_codes";

/**
 * What a faction is about: its description and how it takes new members.
 * Its name, emblem and actions are in the banner above (faction_banner).
 */
export default function FactionInfo({
    faction,
    onChanged,
}: {
    faction: FactionType;
    onChanged: () => void;
}) {
    const { user } = useMe();
    const { role } = useRole(user?.role_id ?? null);
    // Same rule as the API (PUT /factions/update): manage_roles in this faction
    const canEdit =
        !faction.deleted_at &&
        user?.faction_id === faction.faction_id &&
        (role?.manage_roles ?? false);

    return (
        <div className="snippet-container faction-page faction-container">
            <div className="info-header">
                <div className="info-title">À propos</div>
            </div>
            <p className="faction-description">
                {faction.description?.trim() || "Pas encore de description."}
            </p>
            <div className="info-values">
                {canEdit ? (
                    <ApprovalToggle
                        factionId={faction.faction_id}
                        requiresApproval={faction.requires_approval}
                        onChanged={onChanged}
                    />
                ) : (
                    <div className="info-row">
                        <span className="info-label">Adhésion :</span>
                        <span className="info-value-field">
                            {faction.requires_approval ? "Sur demande" : "Libre"}
                        </span>
                    </div>
                )}
                <div className="info-row">
                    <span className="info-label">Approuvée :</span>
                    <span className="info-value-field">
                        {faction.is_approved ? "Oui" : "Non"}
                    </span>
                </div>
                <FactionAddressCodes factionId={faction.faction_id} />
            </div>
        </div>
    );
}
