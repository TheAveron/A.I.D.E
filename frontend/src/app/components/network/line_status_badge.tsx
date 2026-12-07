import type { LineStatus } from "../../types/trains";
import { STATUS_ICONS, STATUS_LABELS } from "../../utils/linestatus";

/** A line's state: colour, icon and text (never colour alone). */
export default function LineStatusBadge({ status }: { status: LineStatus }) {
    return (
        <span className="line-status" data-status={status}>
            <span aria-hidden="true">{STATUS_ICONS[status]}</span>
            {STATUS_LABELS[status]}
        </span>
    );
}
