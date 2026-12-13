import { useId } from "react";
import { Link } from "react-router";
import type { AddressCodeType } from "../../types/addresscodes";

const ADDRESS = /^(\d{2})(?:-(.*))?$/;

/**
 * "Livrer à": one of the receiver's address codes and, optionally, the rest
 * of the package address ("06" or "06-gare"). `value` is that address, ""
 * for none.
 */
export function DeliveryAddressField({
    codes,
    value,
    onChange,
    label = "Livrer à (facultatif)",
}: {
    codes: AddressCodeType[];
    value: string;
    onChange: (value: string) => void;
    label?: string;
}) {
    const id = useId();
    const found = ADDRESS.exec(value);
    const code = found?.[1] ?? "";
    const rest = found?.[2] ?? "";

    const emit = (nextCode: string, nextRest: string) => {
        const place = nextRest.replace(/^\s+/, "");
        onChange(nextCode ? (place ? `${nextCode}-${place}` : nextCode) : "");
    };

    if (codes.length === 0) {
        return (
            <div className="modal-field">
                <label className="field-head">{label}</label>
                <small>
                    Aucun code d'adresse pour l'instant :{" "}
                    <Link to="/codes-adresse">en demander un</Link>.
                </small>
            </div>
        );
    }

    return (
        <div className="modal-field">
            <label className="field-head" htmlFor={id}>
                {label}
            </label>
            <select
                id={id}
                value={code}
                onChange={(e) => emit(e.target.value, rest)}
            >
                <option value="">Pas d'adresse</option>
                {codes.map((c) => (
                    <option key={c.code_id} value={c.code}>
                        {c.code}
                        {c.place_label ? ` · ${c.place_label}` : ""}
                        {c.holder ? ` (${c.holder})` : ""}
                    </option>
                ))}
            </select>
            {code && (
                <input
                    type="text"
                    aria-label="Suite de l'adresse"
                    placeholder={`suite de l'adresse : ${code}-…`}
                    maxLength={37}
                    value={rest}
                    onChange={(e) => emit(code, e.target.value)}
                />
            )}
        </div>
    );
}
