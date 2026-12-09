import axios from "axios";
import { useState } from "react";

import { getErrorMessage } from "../../utils/apierror";
import { describePlace } from "../../utils/addresscodes";
import type { AddressCodeRequestType } from "../../types/addresscodes";

/**
 * Admins: the requests waiting for a code. Accepting gives the smallest code
 * never used (a retired code stays reserved).
 */
export default function AddressRequestsAdmin({
    requests,
    nextCode,
    onChanged,
}: {
    requests: AddressCodeRequestType[];
    /** The code the next accepted request gets */
    nextCode: string | null;
    onChanged: () => void;
}) {
    const [busy, setBusy] = useState<number | null>(null);
    const [error, setError] = useState("");

    if (requests.length === 0) return null;

    const act = async (request: AddressCodeRequestType, accept: boolean) => {
        let reason: string | null = null;
        if (!accept) {
            reason = window.prompt(
                `Refuser la demande pour « ${request.place_label} » ?\n\nMotif (facultatif, envoyé au demandeur) :`,
            );
            if (reason === null) return;
        }
        setBusy(request.request_id);
        setError("");
        try {
            if (accept) {
                await axios.post(
                    `/address-codes/requests/${request.request_id}/accept`,
                );
            } else {
                await axios.post(
                    `/address-codes/requests/${request.request_id}/refuse`,
                    { reason: reason?.trim() || null },
                );
            }
            onChanged();
        } catch (err) {
            setError(getErrorMessage(err));
        } finally {
            setBusy(null);
        }
    };

    return (
        <div
            className="snippet-container address-requests"
            aria-labelledby="address-requests-title"
        >
            <h2 id="address-requests-title">
                Demandes en attente ({requests.length})
            </h2>
            {nextCode && (
                <p className="address-hint">
                    Une demande acceptée reçoit le prochain code libre :{" "}
                    <strong>{nextCode}</strong>.
                </p>
            )}
            {error && <p role="alert">{error}</p>}
            <ul className="address-request-list">
                {requests.map((r) => (
                    <li key={r.request_id}>
                        <div className="address-request-text">
                            <strong>{describePlace(r)}</strong>
                            <span>
                                {r.holder ?? "?"}
                                {r.requested_by_name &&
                                    ` · demandé par ${r.requested_by_name}`}
                                {" · "}
                                {new Date(r.created_at).toLocaleDateString("fr-FR")}
                            </span>
                            {r.message && (
                                <span className="address-request-message">
                                    « {r.message} »
                                </span>
                            )}
                        </div>
                        <div className="address-request-actions">
                            <button
                                type="button"
                                className="button"
                                disabled={busy !== null}
                                onClick={() => void act(r, true)}
                            >
                                Accepter
                            </button>
                            <button
                                type="button"
                                className="button button-quiet"
                                disabled={busy !== null}
                                onClick={() => void act(r, false)}
                            >
                                Refuser
                            </button>
                        </div>
                    </li>
                ))}
            </ul>
        </div>
    );
}
