import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import AddressCodeForm from "../../components/addresscodes/address_code_form";
import AddressRequestsAdmin from "../../components/addresscodes/address_requests_admin";
import FormDialog from "../../components/common/form_dialog";
import PageHeader from "../../components/common/page_header";
import {
    useAddressCodes,
    usePendingAddressRequests,
} from "../../hooks/addresscodes/addresscodes";
import { useMe } from "../../hooks/users/me";
import {
    codeOfAddress,
    describePlace,
    matchesAddressSearch,
} from "../../utils/addresscodes";
import { useApiGet } from "../../utils/useapiget";
import type { AddressCodeType } from "../../types/addresscodes";
import { can } from "../../utils/permissions";

/**
 * The package address registry: each territory or project has a two-digit
 * code that starts all its addresses ("06-*"). Public; admins write it here.
 */
export default function AddressCodeRegistry() {
    const { user } = useMe();
    const isAdmin = can(user, "manage_address_codes");
    const [params, setParams] = useSearchParams();
    const search = params.get("q") ?? "";
    const [showRetired, setShowRetired] = useState(false);
    const { codes, loading, error, refresh } = useAddressCodes(showRetired);
    const pending = usePendingAddressRequests(isAdmin);
    const next = useApiGet<{ code: string }>(
        isAdmin ? "/address-codes/next" : null,
    );

    const reload = () => {
        refresh();
        pending.refresh();
        next.refresh();
    };

    const setSearch = (value: string) => {
        const nextParams = new URLSearchParams(params);
        if (value) nextParams.set("q", value);
        else nextParams.delete("q");
        setParams(nextParams, { replace: true });
    };

    const shown = codes.filter((c) => matchesAddressSearch(c, search));
    const wantedCode = codeOfAddress(search);

    return (
        <div className="information-container address-page">
            <PageHeader
                title="Codes d'adresse"
                description={
                    <>
                        Chaque territoire ou projet a un code à deux chiffres,
                        obligatoire au début de ses adresses de colis : les
                        adresses d&apos;un lieu de code 06 s&apos;écrivent{" "}
                        <code>06-…</code>.
                    </>
                }
                actions={
                    isAdmin && (
                        <FormDialog
                            label="Ajouter un code"
                            title="Ajouter un code"
                        >
                            {(close) => (
                                <AddressCodeForm
                                    entry={null}
                                    onSaved={() => {
                                        close();
                                        reload();
                                    }}
                                />
                            )}
                        </FormDialog>
                    )
                }
            />

            {isAdmin && (
                <AddressRequestsAdmin
                    requests={pending.requests}
                    nextCode={next.data?.code ?? null}
                    onChanged={reload}
                />
            )}

            <div className="snippet-container address-registry">
                <div className="address-toolbar">
                    <input
                        type="search"
                        aria-label="Rechercher un code, une adresse ou un nom"
                        placeholder="06, 06-mairie, Arla…"
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                    />
                    <label className="address-retired-toggle">
                        <input
                            type="checkbox"
                            checked={showRetired}
                            onChange={(e) => setShowRetired(e.target.checked)}
                        />
                        Codes retirés
                    </label>
                </div>

                {error && <p role="alert">{error}</p>}
                {loading && codes.length === 0 && <p>Chargement...</p>}
                {!loading && !error && shown.length === 0 && (
                    <p className="address-hint">
                        {wantedCode
                            ? `Le code ${wantedCode} n'est attribué à personne.`
                            : codes.length === 0
                              ? "Aucun code enregistré pour le moment."
                              : "Aucun code ne correspond à cette recherche."}
                    </p>
                )}

                {shown.length > 0 && (
                    <div className="address-table-wrap">
                        <table className="address-table card-table">
                            <thead>
                                <tr>
                                    <th scope="col">Code</th>
                                    <th scope="col">Titulaire</th>
                                    <th scope="col">Lieu</th>
                                    <th scope="col">Note</th>
                                    {isAdmin && (
                                        <th scope="col" aria-label="Actions" />
                                    )}
                                </tr>
                            </thead>
                            <tbody>
                                {shown.map((entry) => (
                                    <CodeRow
                                        key={entry.code_id}
                                        entry={entry}
                                        isAdmin={isAdmin}
                                        onChanged={reload}
                                    />
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </div>

            <p className="address-hint">
                Pour obtenir un code, ouvrez votre territoire ou votre projet
                sur la <Link to="/actual">carte</Link> et demandez-le depuis sa
                fiche.
            </p>
        </div>
    );
}

function CodeRow({
    entry,
    isAdmin,
    onChanged,
}: {
    entry: AddressCodeType;
    isAdmin: boolean;
    onChanged: () => void;
}) {
    const place = describePlace(entry);

    return (
        <tr className={entry.retired_at ? "address-retired" : undefined}>
            <td data-label="Code">
                <span className="address-code-badge">{entry.code}</span>
                {entry.retired_at && (
                    <span className="address-tag">Retiré</span>
                )}
            </td>
            <td data-label="Titulaire">
                {entry.owner_faction_id !== null ? (
                    <Link to={`/faction/${entry.owner_faction_id}`}>
                        {entry.holder}
                    </Link>
                ) : (
                    (entry.holder ?? "—")
                )}
            </td>
            <td data-label="Lieu">
                {place ?? "—"}
                {entry.place_lost && (
                    <span className="address-tag">Supprimé de la carte</span>
                )}
            </td>
            <td className="card-wide" data-label="Note">
                {entry.note ?? ""}
            </td>
            {isAdmin && (
                <td className="address-actions card-actions">
                    <FormDialog
                        label="Modifier"
                        title={`Code ${entry.code}`}
                        buttonClassName="button button-quiet"
                    >
                        {(close) => (
                            <AddressCodeForm
                                entry={entry}
                                onSaved={() => {
                                    close();
                                    onChanged();
                                }}
                            />
                        )}
                    </FormDialog>
                </td>
            )}
        </tr>
    );
}
