import axios from "axios";

import PageHeader from "../common/page_header";
import FormDialog from "../common/form_dialog";
import { useMe } from "../../hooks/users/me";
import { useRole } from "../../hooks/factions/role";
import { getErrorMessage } from "../../utils/apierror";
import { can } from "../../utils/permissions";
import { isLeaderRole } from "../../utils/roles";
import type { FactionType } from "../../types/factions";
import { DeleteFactionButton } from "./deletefaction";
import { FactionEditor } from "./faction_editor";
import FactionEmblem from "./faction_emblem";
import FollowButton from "../follows/follow_button";

/**
 * The top of a faction's page: its emblem and name, how to join it, the
 * button to follow it (non-members), and the leader's actions (edit in a
 * dialog, delete).
 */
export default function FactionBanner({
    faction,
    onChanged,
}: {
    faction: FactionType;
    onChanged: () => void;
}) {
    const { user } = useMe();
    const { role } = useRole(user?.role_id ?? null);
    const archived = !!faction.deleted_at;
    const inFaction = user?.faction_id === faction.faction_id;
    // Same rule as the API (PUT /factions/update): manage_roles in this faction
    const canEdit = !archived && inFaction && (role?.manage_roles ?? false);
    // The leader of this very faction (being "Chef" elsewhere gives nothing)
    const isLeader =
        !archived &&
        inFaction &&
        isLeaderRole(role) &&
        role?.faction_id === faction.faction_id;

    // The community's moderators take an unsuitable emblem down (audited)
    const moderateEmblem =
        !archived && !canEdit && !!faction.emblem_url && can(user, "moderate_profiles");
    const removeEmblem = async () => {
        if (!window.confirm(`Retirer l'emblème de ${faction.name} ?`)) return;
        try {
            await axios.delete(`/factions/emblem/${faction.faction_id}`);
            onChanged();
        } catch (err) {
            window.alert(getErrorMessage(err));
        }
    };
    // Members already get every announcement and event of their faction
    const canFollow = !archived && !!user && !inFaction;

    const facts = archived
        ? ["Faction supprimée : seul son historique reste consultable"]
        : [
              faction.requires_approval
                  ? "Adhésion sur demande"
                  : "Adhésion libre",
              `fondée le ${new Date(faction.created_at).toLocaleDateString("fr-FR", { dateStyle: "long" })}`,
          ];
    if (!archived && !faction.is_approved) facts.push("en attente d'approbation");

    return (
        <PageHeader
            title={faction.name}
            description={facts.join(" · ")}
            icon={
                <FactionEmblem
                    name={faction.name}
                    color={faction.color}
                    emblemUrl={faction.emblem_url}
                    size="large"
                />
            }
            actions={
                canFollow || canEdit || isLeader || moderateEmblem ? (
                    <>
                        {canFollow && (
                            <FollowButton
                                target="faction"
                                targetKey={String(faction.faction_id)}
                            />
                        )}
                        {moderateEmblem && (
                            <button
                                type="button"
                                className="button button-quiet button-danger"
                                onClick={removeEmblem}
                            >
                                Retirer l&apos;emblème
                            </button>
                        )}
                        {canEdit && (
                            <FormDialog
                                label="Modifier"
                                title="Modifier la faction"
                            >
                                {(close) => (
                                    <FactionEditor
                                        factionId={faction.faction_id}
                                        name={faction.name}
                                        description={faction.description}
                                        color={faction.color}
                                        emblemUrl={faction.emblem_url}
                                        onEmblemChanged={onChanged}
                                        onDone={(changed) => {
                                            close();
                                            if (changed) onChanged();
                                        }}
                                    />
                                )}
                            </FormDialog>
                        )}
                        {isLeader && (
                            <DeleteFactionButton
                                factionId={faction.faction_id}
                                factionName={faction.name}
                            />
                        )}
                    </>
                ) : undefined
            }
        />
    );
}
