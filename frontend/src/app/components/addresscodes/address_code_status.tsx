import axios from "axios";
import { useId, useState, type FormEvent } from "react";
import { Link } from "react-router";

import FormDialog from "../common/form_dialog";
import {
    useAddressCodes,
    useMyAddressRequests,
} from "../../hooks/addresscodes/addresscodes";
import { getErrorMessage } from "../../utils/apierror";

/**
 * In the card of a territory or project on the map: its address code, or
 * (for whoever may ask) the state of the request, or a button to ask.
 */
export default function AddressCodeStatus({
    territoryId = null,
    markerId = null,
    canAsk,
}: {
    territoryId?: number | null;
    markerId?: number | null;
    /** The owner, or a member holding manage_territory for a faction's */
    canAsk: boolean;
}) {
    const { codes, refresh: refreshCodes } = useAddressCodes();
    const { requests, refresh: refreshRequests } = useMyAddressRequests(canAsk);

    const isThis = (e: { territory_id: number | null; marker_id: number | null }) =>
        territoryId !== null
            ? e.territory_id === territoryId
            : e.marker_id === markerId;

    const entry = codes.find(isThis);
    if (entry) {
        return (
            <p className="address-code-status">
                Code d&apos;adresse :{" "}
                <Link
                    to={`/codes-adresse?q=${entry.code}`}
                    className="address-code-badge"
                    title="Voir dans le registre"
                >
                    {entry.code}
                </Link>{" "}
                <span className="address-hint">
                    (adresses {entry.code}-…)
                </span>
            </p>
        );
    }
    if (!canAsk) return null;

    const latest = requests.find(isThis);
    if (latest?.status === "PENDING") {
        return (
            <p className="address-code-status address-hint">
                Demande de code d&apos;adresse en attente d&apos;un admin.
            </p>
        );
    }

    return (
        <div className="address-code-status">
            {latest?.status === "REFUSED" && (
                <p className="address-hint">
                    Dernière demande de code refusée
                    {latest.reason ? ` : ${latest.reason}` : "."}
                </p>
            )}
            <FormDialog
                label="Demander un code d'adresse"
                title="Demander un code d'adresse"
                buttonClassName="button button-quiet"
            >
                {(close) => (
                    <RequestForm
                        territoryId={territoryId}
                        markerId={markerId}
                        onSent={() => {
                            close();
                            refreshRequests();
                            refreshCodes();
                        }}
                    />
                )}
            </FormDialog>
        </div>
    );
}

function RequestForm({
    territoryId,
    markerId,
    onSent,
}: {
    territoryId: number | null;
    markerId: number | null;
    onSent: () => void;
}) {
    const id = useId();
    const [message, setMessage] = useState("");
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    const submit = async (e: FormEvent) => {
        e.preventDefault();
        setBusy(true);
        setError("");
        try {
            await axios.post("/address-codes/requests", {
                territory_id: territoryId,
                marker_id: markerId,
                message: message.trim() || null,
            });
            onSent();
        } catch (err) {
            setError(getErrorMessage(err));
        } finally {
            setBusy(false);
        }
    };

    return (
        <form onSubmit={submit} className="address-code-form">
            <p>
                Un admin attribuera le prochain code libre. Toutes les
                adresses de colis de ce lieu devront commencer par ce code
                (par exemple <code>06-mairie</code>).
            </p>
            <div className="modal-field">
                <label htmlFor={`${id}-message`}>Message (facultatif)</label>
                <textarea
                    id={`${id}-message`}
                    rows={3}
                    maxLength={300}
                    value={message}
                    onChange={(e) => setMessage(e.target.value)}
                />
            </div>
            {error && <p role="alert">{error}</p>}
            <button type="submit" className="button" disabled={busy}>
                Envoyer la demande
            </button>
        </form>
    );
}
