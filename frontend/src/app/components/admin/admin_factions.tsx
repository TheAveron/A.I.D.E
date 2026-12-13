import axios from "axios";
import { Fragment, useState } from "react";
import { Link } from "react-router";

import { FactionState as FactionStatePanel } from "./admin_state";
import FormDialog from "../common/form_dialog";
import ToolbarPanels from "../network/toolbar_panels";
import { useAdminFactions } from "../../hooks/admin/admin";
import { getErrorMessage } from "../../utils/apierror";
import FactionEmblem from "../factions/faction_emblem";
import type { AdminFactionType, FactionState } from "../../types/admin";
import { formatDate } from "../../utils/dates";

const NO_FACTION = "Sans Faction";
const DEFAULT_STATE: FactionState = "pending";

const STATES: [FactionState, string][] = [
    ["all", "Toutes"],
    ["pending", "En attente d'approbation"],
    ["approved", "Approuvées"],
    ["archived", "Archivées"],
];

/** Every faction: approve them, review the archived ones, delete a faction
 * (`canDelete`), remove an unsuitable emblem (`canRemoveEmblem`). */
export default function AdminFactions({
    canDelete,
    canRemoveEmblem,
}: {
    canDelete: boolean;
    canRemoveEmblem: boolean;
}) {
    const [state, setState] = useState<FactionState>(DEFAULT_STATE);
    const [search, setSearch] = useState("");
    const [message, setMessage] = useState("");
    const [detailsOf, setDetailsOf] = useState<number | null>(null);
    const { factions, loading, error, refresh } = useAdminFactions(
        state,
        search,
    );

    const run = async (action: () => Promise<unknown>, done: string) => {
        setMessage("");
        try {
            await action();
            setMessage(done);
            refresh();
        } catch (err) {
            setMessage(`❌ ${getErrorMessage(err)}`);
        }
    };

    // Withdrawing it freezes the faction (offers off the market, no currency,
    // map, Discord or trains); the note is shown to its members.
    const setApproved = (f: AdminFactionType, value: boolean, note = "") =>
        run(
            () =>
                axios.put(`/factions/update/${f.faction_id}`, {
                    is_approved: value,
                    ...(value ? {} : { approval_note: note.trim() || null }),
                }),
            `✅ ${f.name} ${value ? "approuvée" : "n'est plus approuvée"}`,
        );

    // Moderation: an unsuitable image goes (the faction may send another)
    const removeEmblem = (f: AdminFactionType) => {
        if (!window.confirm(`Retirer l'emblème de ${f.name} ?`)) return;
        return run(
            () => axios.delete(`/factions/emblem/${f.faction_id}`),
            `✅ Emblème de ${f.name} retiré`,
        );
    };

    const remove = (f: AdminFactionType) => {
        if (
            !window.confirm(
                `Supprimer (archiver) la faction ${f.name} ? Ses ${f.member_count} membres seront renvoyés sans faction.`,
            )
        ) {
            return;
        }
        return run(
            () => axios.delete(`/factions/delete/${f.faction_id}`),
            `✅ ${f.name} archivée`,
        );
    };

    return (
        <div className="snippet-container">
            <h2>Factions</h2>
            <ToolbarPanels
                activeFilters={state !== DEFAULT_STATE ? 1 : 0}
                search={
                    <input
                        type="text"
                        placeholder="Rechercher une faction..."
                        aria-label="Rechercher une faction"
                        maxLength={100}
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                    />
                }
                filters={
                    <select
                        aria-label="Filtrer par état"
                        value={state}
                        onChange={(e) =>
                            setState(e.target.value as FactionState)
                        }
                    >
                        {STATES.map(([value, label]) => (
                            <option key={value} value={value}>
                                {label}
                            </option>
                        ))}
                    </select>
                }
            />
            {message && <p role="status">{message}</p>}
            <div className="table-container">
                <table className="card-table">
                    <thead>
                        <tr>
                            <th>Faction</th>
                            <th>Membres</th>
                            <th>Adhésion</th>
                            <th>État</th>
                            <th>Actions</th>
                        </tr>
                    </thead>
                    <tbody>
                        {error ? (
                            <tr>
                                <td colSpan={5}>{error}</td>
                            </tr>
                        ) : loading ? (
                            <tr>
                                <td colSpan={5}>Chargement...</td>
                            </tr>
                        ) : factions.length === 0 ? (
                            <tr className="empty-state">
                                <td colSpan={5}>Aucune faction.</td>
                            </tr>
                        ) : (
                            factions.map((f) => (
                                <Fragment key={f.faction_id}>
                                    <tr>
                                        <td data-label="Faction">
                                            <Link
                                                to={`/faction/${f.faction_id}`}
                                                className="faction-name-with-emblem"
                                            >
                                                <FactionEmblem
                                                    name={f.name}
                                                    color={f.color}
                                                    emblemUrl={f.emblem_url}
                                                />
                                                {f.name}
                                            </Link>
                                        </td>
                                        <td data-label="Membres">
                                            {f.member_count}
                                        </td>
                                        <td data-label="Adhésion">
                                            {f.requires_approval
                                                ? "Sur demande"
                                                : "Libre"}
                                        </td>
                                        <td data-label="État">
                                            {f.deleted_at
                                                ? `Archivée le ${formatDate(f.deleted_at)}`
                                                : f.is_approved
                                                  ? "Approuvée"
                                                  : "En attente"}
                                        </td>
                                        <td className="card-actions">
                                            <button
                                                type="button"
                                                className="button button-quiet"
                                                aria-expanded={
                                                    detailsOf === f.faction_id
                                                }
                                                onClick={() =>
                                                    setDetailsOf(
                                                        detailsOf ===
                                                            f.faction_id
                                                            ? null
                                                            : f.faction_id,
                                                    )
                                                }
                                            >
                                                État
                                            </button>{" "}
                                            {/* Where members wait: never deleted */}
                                            {!f.deleted_at &&
                                                f.name !== NO_FACTION && (
                                                    <>
                                                        {f.is_approved ? (
                                                            <UnapproveDialog
                                                                faction={f}
                                                                onConfirm={(
                                                                    note,
                                                                ) =>
                                                                    setApproved(
                                                                        f,
                                                                        false,
                                                                        note,
                                                                    )
                                                                }
                                                            />
                                                        ) : (
                                                            <button
                                                                type="button"
                                                                className="button"
                                                                onClick={() =>
                                                                    setApproved(
                                                                        f,
                                                                        true,
                                                                    )
                                                                }
                                                            >
                                                                Approuver
                                                            </button>
                                                        )}{" "}
                                                        {canDelete && (
                                                            <button
                                                                type="button"
                                                                className="button button-quiet button-danger"
                                                                onClick={() =>
                                                                    remove(f)
                                                                }
                                                            >
                                                                Supprimer
                                                            </button>
                                                        )}
                                                        {canRemoveEmblem &&
                                                            f.emblem_url && (
                                                            <>
                                                                {" "}
                                                                <button
                                                                    type="button"
                                                                    className="button button-quiet button-danger"
                                                                    onClick={() =>
                                                                        removeEmblem(
                                                                            f,
                                                                        )
                                                                    }
                                                                >
                                                                    Retirer
                                                                    l'emblème
                                                                </button>
                                                            </>
                                                        )}
                                                    </>
                                                )}
                                        </td>
                                    </tr>
                                    {detailsOf === f.faction_id && (
                                        <tr>
                                            <td colSpan={5}>
                                                <FactionStatePanel
                                                    factionId={f.faction_id}
                                                />
                                            </td>
                                        </tr>
                                    )}
                                </Fragment>
                            ))
                        )}
                    </tbody>
                </table>
            </div>
        </div>
    );
}

/** Withdraw a faction's approval, with an optional note for its members. */
function UnapproveDialog({
    faction,
    onConfirm,
}: {
    faction: AdminFactionType;
    onConfirm: (note: string) => Promise<unknown>;
}) {
    const [note, setNote] = useState("");
    const [busy, setBusy] = useState(false);
    return (
        <FormDialog
            label="Retirer l'approbation"
            title={`Retirer l'approbation de ${faction.name}`}
            buttonClassName="button button-quiet button-danger"
        >
            {(close) => (
                <form
                    onSubmit={async (e) => {
                        e.preventDefault();
                        setBusy(true);
                        await onConfirm(note);
                        setBusy(false);
                        setNote("");
                        close();
                    }}
                >
                    <p>
                        La faction est gelée : ses offres ouvertes quittent le
                        marché (sans être annulées), elle ne gère plus sa
                        monnaie, ni la carte, ni Discord, et ne reçoit plus de
                        trains ou de lignes. Rien n&apos;est supprimé : tout
                        revient si vous l&apos;approuvez de nouveau.
                    </p>
                    <div className="modal-field">
                        <label htmlFor={`unapprove-note-${faction.faction_id}`}>
                            Motif (facultatif, montré aux membres)
                        </label>
                        <textarea
                            id={`unapprove-note-${faction.faction_id}`}
                            maxLength={300}
                            rows={3}
                            value={note}
                            onChange={(e) => setNote(e.target.value)}
                        />
                    </div>
                    <button
                        type="submit"
                        className="button"
                        disabled={busy}
                    >
                        Retirer l&apos;approbation
                    </button>
                </form>
            )}
        </FormDialog>
    );
}
