import { useParams } from "react-router";
import { useCurrency } from "../../hooks/currencies/factioncurrency";
import { NewCurrency } from "./newcurrency";
import { UpdateCurrencyTotal } from "./updatecurrency";
import { CurrencySettings } from "./currencysettings";
import { CurrencyFactions } from "./currency_factions";
import { FactionCurrencyRequests } from "./currency_requests";
import { useMe } from "../../hooks/users/me";
import { useRole } from "../../hooks/factions/role";
import CurrencyHistoryTable from "./currency_history_table";
import FormDialog from "../common/form_dialog";
import { can } from "../../utils/permissions";

export default function CurrencyInfo() {
    const { factionid } = useParams();
    const { currency, loading, error, refresh } = useCurrency(
        factionid ?? null,
    );

    const { user } = useMe();
    const { role } = useRole(user?.role_id ?? null);

    // This faction's own holders of manage_funds: they create a currency,
    // ask for one, answer proposals, or have the faction leave its currency.
    const ownFundsManager =
        !!role?.manage_funds &&
        role.faction_id === user?.faction_id &&
        user?.faction_id?.toString() === factionid;
    // A faction waiting for the staff's approval neither runs nor joins a
    // currency; money admins act for any faction (API: currencies._check_approved)
    const frozen =
        user?.faction_approved === false &&
        !can(user, "manage_currencies");
    const pendingHint = (
        <p className="pending-hint">
            Votre faction attend l'approbation de l'équipe : la monnaie se gère
            une fois la faction approuvée.
        </p>
    );
    // Changing the currency itself: issuer managers and money admins (the
    // server says which, since a faction may use a currency it doesn't issue)
    const canManage = !!currency?.can_manage && !frozen;
    // The declared total's history: any faction using it, and money admins
    const canSeeHistory = canManage || ownFundsManager;

    return (
        <>
            <div className="snippet-container faction-page currency-container">
                <div className="info-header">
                    <div className="info-title">Monnaie</div>
                </div>
                {!error ? (
                    !loading ? (
                        currency ? (
                            <div className="info-values">
                                <div className="info-row">
                                    <span className="info-label">Nom:</span>
                                    <span className="info-value-field">
                                        {currency.name}
                                    </span>
                                </div>
                                <div className="info-row">
                                    <span className="info-label">Symbole:</span>
                                    <span className="info-value-field">
                                        {currency.symbol ?? "Pas de symbole"}
                                    </span>
                                </div>
                                {currency.total_in_circulation !==
                                    undefined && (
                                    <div className="info-row">
                                        <span className="info-label">
                                            Quantité en circulation:
                                        </span>
                                        <span className="info-value-field">
                                            {currency.total_in_circulation}
                                        </span>
                                    </div>
                                )}
                                {canManage && (
                                    <div className="currency-manage">
                                        <FormDialog
                                            label="Gérer la monnaie"
                                            title="Gérer la monnaie"
                                            buttonClassName="button button-quiet"
                                        >
                                            {currency.total_in_circulation !==
                                                undefined && (
                                                <UpdateCurrencyTotal
                                                    key={
                                                        currency.total_in_circulation
                                                    }
                                                    currencyId={
                                                        currency.currency_id
                                                    }
                                                    currentTotal={
                                                        currency.total_in_circulation
                                                    }
                                                    onUpdated={refresh}
                                                />
                                            )}
                                            <CurrencySettings
                                                key={`${currency.name}/${currency.symbol}`}
                                                currencyId={
                                                    currency.currency_id
                                                }
                                                name={currency.name}
                                                symbol={currency.symbol}
                                                onChanged={refresh}
                                                onDeleted={refresh}
                                            />
                                        </FormDialog>
                                    </div>
                                )}
                                <div className="info-row">
                                    <span className="info-label">
                                        Factions utilisant la monnaie:
                                    </span>
                                </div>
                                <CurrencyFactions
                                    currency={currency}
                                    viewerFactionId={user?.faction_id ?? null}
                                    viewerHoldsFunds={ownFundsManager}
                                    onChanged={refresh}
                                />
                                {ownFundsManager && frozen && pendingHint}
                                {ownFundsManager && factionid && !frozen && (
                                    <FactionCurrencyRequests
                                        factionId={factionid}
                                        hasCurrency
                                        onChanged={refresh}
                                    />
                                )}
                            </div>
                        ) : ownFundsManager && frozen ? (
                            <>
                                <p>Pas de monnaie.</p>
                                {pendingHint}
                            </>
                        ) : ownFundsManager && factionid ? (
                            <>
                                <NewCurrency onCreated={refresh} />
                                <FactionCurrencyRequests
                                    factionId={factionid}
                                    hasCurrency={false}
                                    onChanged={refresh}
                                />
                            </>
                        ) : (
                            <p>Pas de monnaie.</p>
                        )
                    ) : (
                        <p>Chargement de la monnaie...</p>
                    )
                ) : (
                    <p>{error}</p>
                )}
            </div>
            {canSeeHistory && currency && (
                <CurrencyHistoryTable
                    key={`${currency.name}/${currency.total_in_circulation}`}
                    currencyId={currency.currency_id}
                />
            )}
        </>
    );
}
