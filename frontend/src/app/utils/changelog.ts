import { useCallback, useSyncExternalStore } from "react";

/**
 * What changed for the players, release after release, shown on
 * /nouveautes. Written for players, in French and without technical
 * details: keep it up to date at each release, from its release notes,
 * newest first. A new entry lights the "Nouveautés" badge in the menu for
 * the players who haven't opened the page since.
 */

export interface ReleaseGroup {
    /** "Discord", "Carte"... */
    title: string;
    items: string[];
}

export interface Release {
    version: string;
    /** Day of the release, "YYYY-MM-DD". */
    date: string;
    /** One sentence on the release. */
    summary: string;
    groups: ReleaseGroup[];
}

export const RELEASES: Release[] = [
    {
        version: "2.1.0",
        date: "2026-12-13",
        summary:
            "Le réseau ferré s'ouvre aux visiteurs, vous pouvez suivre vos lignes, gares et factions, et le site devient agréable sur téléphone.",
        groups: [
            {
                title: "Site",
                items: [
                    "Les lignes, les gares et les factions se consultent sans compte : partagez-les avec qui vous voulez.",
                    "Suivez une ligne ou une gare pour être prévenu de ses perturbations, et une faction pour ses annonces publiques et ses événements. Vos suivis se retrouvent dans les Paramètres.",
                    "Les factions peuvent rendre une annonce publique : elle s'affiche sur la page de la faction, pour tous.",
                    "Une adresse de livraison peut accompagner une offre, à partir de vos codes d'adresse.",
                    "Sur téléphone, les tableaux s'affichent en cartes faciles à lire.",
                    "Votre photo de profil Discord apparaît sur le site si votre compte est lié. Vous pouvez la masquer dans les Paramètres.",
                    "Cette page Nouveautés, pour suivre les changements à chaque version.",
                ],
            },
            {
                title: "Réseau ferré",
                items: [
                    "Un train retiré peut être remis en service.",
                    "La lettre d'une ligne peut être changée, et ses trains sont renommés avec elle.",
                    "Les quais d'une gare peuvent être renommés.",
                    "Une ligne peut passer plusieurs fois par la même gare, par exemple pour une boucle.",
                ],
            },
            {
                title: "Discord",
                items: [
                    "La commande /aide présente les autres commandes, page par page et par thème.",
                ],
            },
            {
                title: "Équipe",
                items: [
                    "L'équipe s'organise en catégories (économie, réseau, communauté, Discord), chacune avec ses propres outils de modération.",
                ],
            },
        ],
    },
    {
        version: "2.0.0",
        date: "2026-12-13",
        summary:
            "Le site et le serveur Discord de Cube Crusader travaillent désormais ensemble.",
        groups: [
            {
                title: "Discord",
                items: [
                    "Un bot publie sur Discord ce qui se passe sur le site : annonces, perturbations des lignes, nouvelles offres publiques, événements, annonces et journal de votre faction.",
                    "Des commandes pour consulter le site sans quitter Discord : /carte, /ligne, /itineraire, /faction, /profil, /offres et /adresse.",
                    "Avec un compte lié, vous pouvez aussi publier une offre, accepter une offre, créer une alerte ou répondre aux demandes d'adhésion directement depuis Discord.",
                    "Connexion, liaison de compte et inscription avec Discord.",
                    "Les schematics postés dans le forum Discord apparaissent aussi sur le site.",
                    "Vos notifications peuvent arriver en message privé sur Discord, type par type, depuis les Paramètres.",
                    "Un lien du site collé sur Discord affiche un aperçu, avec une image de la carte pour les positions partagées.",
                ],
            },
            {
                title: "Site",
                items: [
                    "Les nouvelles factions doivent être approuvées par un admin avant de pouvoir commercer.",
                    "Nouveau registre des codes d'adresse, à demander depuis la carte.",
                    "Une voie par sens à chaque arrêt des lignes, et des gares qui peuvent appartenir à une faction.",
                    "Recherche de lieux sur la carte, aussi proposée dans la recherche générale.",
                    "Menus Communauté et Guides, pages Marché, Transactions, Notifications et Paramètres repensées, et un pied de page avec les mentions légales.",
                ],
            },
        ],
    },
    {
        version: "1.9.0",
        date: "2026-12-09",
        summary:
            "Partager une position de la carte, mesurer des distances et retrouver les anciennes versions des documents de faction.",
        groups: [
            {
                title: "Carte",
                items: [
                    "Bouton « Copier le lien » sur chaque élément de la carte : le lien ouvre la carte centrée au bon endroit, dans la bonne dimension.",
                    "Outil de mesure des distances, avec l'équivalent dans le Nether ou dans le monde normal.",
                ],
            },
            {
                title: "Documents de faction",
                items: [
                    "Chaque enregistrement est gardé : les membres peuvent comparer les versions d'un document.",
                    "Une ancienne version ou un document supprimé peut être restauré, sans rien perdre.",
                ],
            },
        ],
    },
    {
        version: "1.8.0",
        date: "2026-12-08",
        summary:
            "Un tableau de bord personnel, la recherche générale et de nombreux outils pour le marché, les factions et le réseau.",
        groups: [
            {
                title: "Accueil et navigation",
                items: [
                    "Tableau de bord sur l'accueil : vos offres, les offres acceptées récemment, les demandes d'adhésion, vos notifications et vos trains.",
                    "Annonces du serveur sur l'accueil.",
                    "Recherche générale dans l'en-tête (raccourci Ctrl+K) : factions, joueurs, gares, lignes, trains, schematics et documents.",
                    "Pages plus claires : faction en onglets, profil séparé des Paramètres, dates en français partout.",
                ],
            },
            {
                title: "Marché",
                items: [
                    "Alertes : suivez une recherche et soyez prévenu quand une offre correspondante est créée.",
                    "Export des transactions et de l'historique des offres, lisible dans Excel.",
                ],
            },
            {
                title: "Factions et joueurs",
                items: [
                    "Annonces réservées aux membres de la faction, et journal d'activité de la faction.",
                    "Emblème et couleur de faction, repris sur la carte.",
                    "Profil enrichi : pseudo Minecraft, courte présentation et réalisations.",
                ],
            },
            {
                title: "Réseau ferré et schematics",
                items: [
                    "État des lignes : perturbations, travaux et fermetures affichés sur les lignes et le plan.",
                    "Calcul d'itinéraire entre deux gares sur le plan du réseau.",
                    "Liste des matériaux de chaque schematic, à copier ou télécharger.",
                ],
            },
        ],
    },
    {
        version: "1.7.0",
        date: "2026-11-24",
        summary: "Le site passe en connexion sécurisée.",
        groups: [
            {
                title: "Site",
                items: [
                    "Le site est servi en HTTPS : le navigateur n'affiche plus d'avertissement de connexion non sécurisée.",
                ],
            },
        ],
    },
    {
        version: "1.6.0",
        date: "2026-11-23",
        summary: "Arrivée de la galerie de schematics et nouvelle navigation.",
        groups: [
            {
                title: "Schematics",
                items: [
                    "Galerie de schematics : partagez vos fichiers .nbt avec une image, des étiquettes et des versions successives.",
                    "Un admin des trains peut signaler une version conforme aux normes ferroviaires.",
                ],
            },
            {
                title: "Site",
                items: [
                    "Menus par thème avec des onglets sous l'en-tête.",
                    "Nouvel accueil avec un schéma du réseau et les chiffres du serveur.",
                ],
            },
        ],
    },
];

export const LATEST_VERSION = RELEASES[0].version;

// The last release a player has seen, kept in this browser only
const STORAGE_KEY = "aide-nouveautes-vues";
const CHANGE_EVENT = "aide-nouveautes-vues";

function readSeen(): string | null {
    try {
        return localStorage.getItem(STORAGE_KEY);
    } catch {
        return null;
    }
}

function subscribe(onChange: () => void) {
    // Another tab (storage) or this one (the custom event)
    window.addEventListener("storage", onChange);
    window.addEventListener(CHANGE_EVENT, onChange);
    return () => {
        window.removeEventListener("storage", onChange);
        window.removeEventListener(CHANGE_EVENT, onChange);
    };
}

/**
 * Whether this browser hasn't seen the latest release yet, and how to mark
 * it as seen (done by the /nouveautes page).
 */
export function useUnseenRelease(): { unseen: boolean; markSeen: () => void } {
    // Rendered on the server as "seen": no badge flashing before hydration
    const seen = useSyncExternalStore(subscribe, readSeen, () => LATEST_VERSION);
    const markSeen = useCallback(() => {
        try {
            localStorage.setItem(STORAGE_KEY, LATEST_VERSION);
        } catch {
            return;
        }
        window.dispatchEvent(new Event(CHANGE_EVENT));
    }, []);
    return { unseen: seen !== LATEST_VERSION, markSeen };
}
