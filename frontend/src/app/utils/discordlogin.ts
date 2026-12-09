/**
 * What the site says after a trip to Discord (?discord=... on the login or
 * settings page, set by the backend's /auth/discord/callback).
 */
export const DISCORD_RESULTS: Record<string, { ok: boolean; text: string }> = {
    lie: { ok: true, text: "Votre compte Discord est lié." },
    refuse: {
        ok: false,
        text: "Autorisation annulée sur Discord : rien n'a changé.",
    },
    expire: {
        ok: false,
        text: "La demande a expiré ou ne venait pas de ce site. Recommencez.",
    },
    erreur: {
        ok: false,
        text: "Discord n'a pas répondu comme prévu. Réessayez dans un moment.",
    },
    "deja-lie": {
        ok: false,
        text: "Ce compte Discord est déjà lié à un autre compte du site.",
    },
    inconnu: {
        ok: false,
        text: "Aucun compte du site n'est lié à ce compte Discord. Connectez-vous avec votre mot de passe, puis liez Discord dans Paramètres.",
    },
    "non-membre": {
        ok: false,
        text: "Ce compte Discord n'est pas membre du serveur Discord de Cube Crusader : rejoignez-le pour créer un compte avec Discord.",
    },
    "autre-compte": {
        ok: false,
        text: "Ce n'est pas le compte Discord lié à votre compte : aucun mot de passe n'a été défini.",
    },
    "mot-de-passe": {
        ok: true,
        text: "Votre mot de passe est défini. Vous pouvez aussi vous connecter avec lui.",
    },
    equipe: {
        ok: false,
        text: "Les comptes de l'équipe se connectent avec leur mot de passe uniquement.",
    },
    indisponible: {
        ok: false,
        text: "La connexion avec Discord n'est pas disponible sur ce site.",
    },
    "trop-de-tentatives": {
        ok: false,
        text: "Trop de tentatives : réessayez dans quelques minutes.",
    },
};

/** The message for `?discord=` in `search`, or null. */
export function discordResult(search: string) {
    const value = new URLSearchParams(search).get("discord");
    return value ? (DISCORD_RESULTS[value] ?? null) : null;
}
