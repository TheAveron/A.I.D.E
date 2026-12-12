import axios from "axios";
import { useState, type FormEvent } from "react";

import FormDialog from "../common/form_dialog";
import { getErrorMessage } from "../../utils/apierror";
import type { StationType } from "../../types/trains";

/** The form, in a dialog: mounted on opening, so it starts empty. */
function TransferForm({
    station,
    keepsRights,
    onDone,
}: {
    station: StationType;
    keepsRights: boolean;
    onDone: (username: string) => void;
}) {
    const [username, setUsername] = useState("");
    const [understood, setUnderstood] = useState(false);
    const [busy, setBusy] = useState(false);
    const [message, setMessage] = useState("");

    const submit = async (event: FormEvent) => {
        event.preventDefault();
        const name = username.trim();
        if (!name) return;
        setBusy(true);
        setMessage("");
        try {
            await axios.post(`/stations/${station.station_id}/transfer`, {
                username: name,
            });
            onDone(name);
        } catch (err) {
            setMessage(`❌ ${getErrorMessage(err)}`);
            setBusy(false);
        }
    };

    return (
        <form onSubmit={submit}>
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
            <p>
                Le nouveau propriétaire est prévenu et peut aussitôt modifier la
                gare et ses quais.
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

/** Give a station to another player (its owner, or a train admin). */
export default function StationTransfer({
    station,
    isTrainAdmin,
    onTransferred,
}: {
    station: StationType;
    /** Train admins keep their rights on the station after giving it. */
    isTrainAdmin: boolean;
    /** Called with the new owner's name once the station is theirs. */
    onTransferred: (username: string) => void;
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
                    keepsRights={isTrainAdmin}
                    onDone={(name) => {
                        close();
                        onTransferred(name);
                    }}
                />
            )}
        </FormDialog>
    );
}
