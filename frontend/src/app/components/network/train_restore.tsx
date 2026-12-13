import axios from "axios";
import { useState } from "react";

import { getErrorMessage } from "../../utils/apierror";
import type { TrainType } from "../../types/trains";

/**
 * Put a retired train back in service. It takes back its old number when
 * still free, otherwise the first free number of its line.
 */
export default function TrainRestore({
    train,
    onChanged,
}: {
    train: TrainType;
    onChanged: () => void;
}) {
    const [saving, setSaving] = useState(false);
    const [message, setMessage] = useState("");

    const restore = async () => {
        setSaving(true);
        setMessage("");
        try {
            await axios.post(`/trains/${train.train_id}/restore`);
            onChanged();
        } catch (err) {
            setMessage(`❌ ${getErrorMessage(err)}`);
        } finally {
            setSaving(false);
        }
    };

    return (
        <div className="snippet-container">
            <h2>Remettre en service</h2>
            <p>
                Le train reprend son ancien numéro s&apos;il est encore libre,
                sinon le premier numéro libre de la ligne {train.line}.
            </p>
            <div>
                <button
                    type="button"
                    className="button"
                    disabled={saving}
                    onClick={restore}
                >
                    {saving ? "Remise en service..." : "Remettre en service"}
                </button>
            </div>
            {message && <p role="status">{message}</p>}
        </div>
    );
}
