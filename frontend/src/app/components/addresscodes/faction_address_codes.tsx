import { Link } from "react-router";

import { useAddressCodes } from "../../hooks/addresscodes/addresscodes";

/** A row of the faction's "À propos": its package address codes, if any. */
export default function FactionAddressCodes({ factionId }: { factionId: number }) {
    const { codes } = useAddressCodes();
    const own = codes.filter((c) => c.owner_faction_id === factionId);
    if (own.length === 0) return null;

    return (
        <div className="info-row">
            <span className="info-label">
                {own.length > 1 ? "Codes d'adresse :" : "Code d'adresse :"}
            </span>
            <span className="info-value-field faction-address-codes">
                {own.map((c) => (
                    <Link
                        key={c.code_id}
                        to={`/codes-adresse?q=${c.code}`}
                        className="address-code-badge"
                        title={c.place_label ?? undefined}
                    >
                        {c.code}
                    </Link>
                ))}
            </span>
        </div>
    );
}
