import axios from "axios";
import { useState, type FormEvent } from "react";

import FormDialog from "../common/form_dialog";
import { useFactions } from "../../hooks/factions/factions";
import { getErrorMessage } from "../../utils/apierror";
import type { StationType } from "../../types/trains";

/** The form, in a dialog: mounted on opening, so it starts empty. */
function TransferForm({
    station,
    isTrainAdmin,
    factionId,
    onDone,
}: {
    station: StationType;
    isTrainAdmin: boolean;
    factionId: number | null;
    onDone: (recipient: string) => void;
}) {
    const { factions } = useFactions();
    // Train admins give to any approved faction; others only to their own,
    // where they hold manage_trains (the server checks it again)
    const choices = (factions ?? []).filter(
        (f) =>
            f.is_approved &&
            !f.deleted_at &&
            f.faction_id !== station.owner_faction_id &&
            (isTrainAdmin || f.faction_id === factionId),
    );
    const [kind, setKind] = useState<"player" | "faction">("player");
    const [username, setUsername] = useState("");
    const [faction, setFaction] = useState("");
    const [understood, setUnderstood] = useState(false);
    const [busy, setBusy] = useState(false);
    const [message, setMessage] = useState("");

    const target = choices.find((f) => String(f.faction_id) === faction);
    // Who loses their rights: a player giving away their own station, or a
    // faction manager giving it outside the faction they manage
    const keepsRights =
        isTrainAdmin ||
        (kind === "faction" && target?.faction_id === factionId);

    const submit = async (event: FormEvent) => {
        event.preventDefault();
        const name = username.trim();
        if (kind === "player" ? !name : !target) return;
        setBusy(true);
        setMessage("");
        try {
            await axios.post(
                `/stations/${station.station_id}/transfer`,
                kind === "player"
                    ? { username: name }
                    : { faction_id: target?.faction_id },
            );
            onDone(kind === "player" ? name : (target?.name ?? ""));
        } catch (err) {
            setMessage(`❌ ${getErrorMessage(err)}`);
            setBusy(false);
        }
    };

    return (
        <form onSubmit={submit}>
            {choices.length > 0 && (
                <div className="modal-field">
                    <label htmlFor="transfer-station-kind">Destinataire</label>
                    <select
                        id="transfer-station-kind"
                        value={kind}
                        onChange={(e) =>
                            setKind(e.target.value as "player" | "faction")
                        }
                    >
                        <option value="player">Un joueur</option>
                        <option value="faction">Une faction</option>
                    </select>
                </div>
            )}
            {kind === "player" ? (
                <div className="modal-field">
                    <label htmlFor="transfer-station-user">
                        Pseudo du nouveau propriétaire
                    </label>
                    <input
                        id="transfer-station-user"
                        type="text"
                        maxLength={50}
                        autoComplete="off"
                        value={username}
                        onChange={(e) => setUsername(e.target.value)}
                        required
                    />
                </div>
            ) : (
                <div className="modal-field">
                    <label htmlFor="transfer-station-faction">Faction</label>
                    <select
                        id="transfer-station-faction"
                        value={faction}
                        onChange={(e) => setFaction(e.target.value)}
                        required
                    >
                        <option value="">Choisir...</option>
                        {choices.map((f) => (
                            <option key={f.faction_id} value={f.faction_id}>
                                {f.name}
                            </option>
                        ))}
                    </select>
                </div>
            )}
            <p>
                {kind === "player"
                    ? "Le nouveau propriétaire est prévenu et peut aussitôt modifier la gare et ses quais."
                    : "Les membres de la faction qui gèrent les trains sont prévenus et peuvent aussitôt modifier la gare et ses quais."}
            </p>
            {!keepsRights && (
                <label>
                    <input
                        type="checkbox"
                        checked={understood}
                        onChange={(e) => setUnderstood(e.target.checked)}
                        required
                    />{" "}
                    Je ne pourrai plus modifier ni supprimer {station.name}.
                </label>
            )}
            <button
                type="submit"
                className="button"
                disabled={busy || (!keepsRights && !understood)}
            >
                {busy ? "Transfert..." : "Transférer"}
            </button>
            {message && <p role="status">{message}</p>}
        </form>
    );
}

/** Give a station to a player or a faction (its owner, or a train admin). */
export default function StationTransfer({
    station,
    isTrainAdmin,
    factionId,
    onTransferred,
}: {
    station: StationType;
    /** Train admins keep their rights on the station after giving it. */
    isTrainAdmin: boolean;
    /** The approved faction where the user holds manage_trains, if any. */
    factionId: number | null;
    /** Called with the new owner's name once the station is theirs. */
    onTransferred: (recipient: string) => void;
}) {
    return (
        <FormDialog
            label="Transférer la gare"
            title={`Transférer ${station.name}`}
            buttonClassName="button button-quiet"
        >
            {(close) => (
                <TransferForm
                    station={station}
                    isTrainAdmin={isTrainAdmin}
                    factionId={factionId}
                    onDone={(recipient) => {
                        close();
                        onTransferred(recipient);
                    }}
                />
            )}
        </FormDialog>
    );
}
