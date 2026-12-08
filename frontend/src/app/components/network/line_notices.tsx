import axios from "axios";
import { useState } from "react";
import { Link } from "react-router";

import LineNoticeForm from "./line_notice_form";
import LineStatusBadge from "./line_status_badge";
import { getErrorMessage } from "../../utils/apierror";
import { formatNoticeDate } from "../../utils/linestatus";
import type { LineNoticeType } from "../../types/trains";

/**
 * Notices in force or coming. `canManage` adds the buttons to change or
 * close them (the server checks the rights again); `showLine` names the line
 * of each one, for the pages that list several lines.
 */
export default function LineNotices({
    notices,
    canManage = false,
    showLine = false,
    onChanged,
}: {
    notices: LineNoticeType[];
    canManage?: boolean;
    showLine?: boolean;
    onChanged?: () => void;
}) {
    const [error, setError] = useState("");

    const close = async (n: LineNoticeType) => {
        setError("");
        try {
            await axios.post(
                `/lines/${n.line_code}/notices/${n.notice_id}/close`,
            );
            onChanged?.();
        } catch (err) {
            setError(getErrorMessage(err));
        }
    };

    if (notices.length === 0) return null;

    return (
        <div
            className="line-notices"
            role="region"
            aria-label="Avis sur les lignes"
        >
            {notices.map((n) => (
                <div
                    className="line-notice"
                    data-status={n.status}
                    key={n.notice_id}
                >
                    <div className="line-notice-head">
                        <LineStatusBadge status={n.status} />
                        {showLine && (
                            <Link to={`/line/${n.line_code}`}>
                                Ligne {n.line_code}
                                {n.line_name ? ` - ${n.line_name}` : ""}
                            </Link>
                        )}
                        {!n.active && <small>À venir</small>}
                    </div>
                    <p>{n.message}</p>
                    <small>
                        {n.active ? "Depuis le " : "À partir du "}
                        {formatNoticeDate(n.starts_at)}
                        {n.ends_at &&
                            ` jusqu'au ${formatNoticeDate(n.ends_at)}`}
                        {n.author_name && ` · ${n.author_name}`}
                    </small>
                    {canManage && onChanged && (
                        <div className="line-notice-actions">
                            <LineNoticeForm
                                code={n.line_code}
                                notice={n}
                                onChanged={onChanged}
                            />
                            <button
                                type="button"
                                className="button button-quiet button-danger"
                                onClick={() => close(n)}
                            >
                                Clore l&apos;avis
                            </button>
                        </div>
                    )}
                </div>
            ))}
            {error && (
                <p role="alert" className="train-form-error">
                    {error}
                </p>
            )}
        </div>
    );
}
