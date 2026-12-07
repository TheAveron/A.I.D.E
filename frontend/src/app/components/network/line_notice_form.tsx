import axios from "axios";
import { useId, useState, type FormEvent } from "react";

import FormDialog from "../common/form_dialog";
import { getErrorMessage } from "../../utils/apierror";
import { STATUS_LABELS, toLocalInput } from "../../utils/linestatus";
import type { LineNoticeType, LineStatus } from "../../types/trains";

const STATUSES = Object.keys(STATUS_LABELS) as LineStatus[];

/** Publish a notice on a line, or change one (`notice`). */
export default function LineNoticeForm({
    code,
    notice,
    onChanged,
}: {
    code: string;
    notice?: LineNoticeType;
    onChanged: () => void;
}) {
    const id = useId();
    const [status, setStatus] = useState<LineStatus>(
        notice?.status ?? "DISRUPTED",
    );
    const [message, setMessage] = useState(notice?.message ?? "");
    const [startsAt, setStartsAt] = useState(
        toLocalInput(notice?.starts_at ?? null),
    );
    const [endsAt, setEndsAt] = useState(toLocalInput(notice?.ends_at ?? null));
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    const submit = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        const dialog = event.currentTarget.closest("dialog");
        setBusy(true);
        setError("");
        try {
            const body = {
                status,
                message: message.trim(),
                starts_at: startsAt ? new Date(startsAt).toISOString() : null,
                ends_at: endsAt ? new Date(endsAt).toISOString() : null,
            };
            if (notice) {
                await axios.put(
                    `/lines/${code}/notices/${notice.notice_id}`,
                    // Never send a null start: the server keeps it
                    { ...body, starts_at: body.starts_at ?? undefined },
                );
            } else {
                await axios.post(`/lines/${code}/notices`, body);
            }
            onChanged();
            dialog?.close();
        } catch (err) {
            setError(getErrorMessage(err));
        } finally {
            setBusy(false);
        }
    };

    const title = notice ? "Modifier l'avis" : "Publier un avis";

    return (
        <FormDialog label={title} title={title}>
            <form onSubmit={submit}>
                <div className="modal-field">
                    <label htmlFor={`${id}-status`}>État de la ligne</label>
                    <select
                        id={`${id}-status`}
                        value={status}
                        onChange={(e) =>
                            setStatus(e.target.value as LineStatus)
                        }
                    >
                        {STATUSES.map((s) => (
                            <option key={s} value={s}>
                                {STATUS_LABELS[s]}
                            </option>
                        ))}
                    </select>
                </div>
                <div className="modal-field">
                    <label htmlFor={`${id}-message`}>Message</label>
                    <textarea
                        id={`${id}-message`}
                        rows={3}
                        maxLength={1000}
                        value={message}
                        onChange={(e) => setMessage(e.target.value)}
                        required
                    />
                </div>
                <div className="modal-field">
                    <label htmlFor={`${id}-start`}>
                        Début (facultatif : maintenant)
                    </label>
                    <input
                        id={`${id}-start`}
                        type="datetime-local"
                        value={startsAt}
                        onChange={(e) => setStartsAt(e.target.value)}
                    />
                </div>
                <div className="modal-field">
                    <label htmlFor={`${id}-end`}>Fin (facultatif)</label>
                    <input
                        id={`${id}-end`}
                        type="datetime-local"
                        value={endsAt}
                        onChange={(e) => setEndsAt(e.target.value)}
                    />
                </div>
                {error && (
                    <p role="alert" className="train-form-error">
                        {error}
                    </p>
                )}
                <button type="submit" className="button" disabled={busy}>
                    {notice ? "Enregistrer" : "Publier"}
                </button>
            </form>
        </FormDialog>
    );
}
