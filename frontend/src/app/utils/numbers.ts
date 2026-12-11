/**
 * Amounts as French readers write them: "1,25", "12 500". Money stays a float
 * everywhere; only its display changes (up to 4 decimals, none if whole).
 */
const AMOUNT = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 4 });

export function formatAmount(value: number): string {
    return AMOUNT.format(value);
}
