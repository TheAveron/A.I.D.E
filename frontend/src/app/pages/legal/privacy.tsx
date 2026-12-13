import { Link } from "react-router";

import MarkdownTable from "../../components/common/markdown_table";

/**
 * Privacy policy (GDPR). Describes what the code actually collects: keep it
 * in line with the backend when an account field, a cookie or a log changes.
 */
export default function Privacy() {
    return (
        <section className="text-section legal-page">
            <h1>Politique de confidentialité</h1>
            <p className="legal-updated">Dernière mise à jour : 13 décembre 2026</p>
            <p>
                A.I.D.E collecte le strict nécessaire pour faire fonctionner le
                site du serveur Cube Crusader. Rien n&apos;est vendu, rien
                n&apos;est utilisé pour de la publicité, et le site ne contient
                aucun outil de mesure d&apos;audience.
            </p>

            <h2>Responsable du traitement</h2>
            <p>
                <strong>Averon</strong>, éditeur du site, joignable sur Discord
                : <strong>@the_averon</strong> (voir les{" "}
                <Link to="/mentions-legales">mentions légales</Link>).
            </p>

            <h2>Données collectées</h2>
            <h3>Votre compte</h3>
            <ul>
                <li>
                    Votre nom d&apos;utilisateur et votre mot de passe, jamais
                    stocké en clair (seule son empreinte bcrypt est gardée). Aucune
                    adresse e-mail n&apos;est demandée.
                </li>
                <li>
                    Ce que vous choisissez d&apos;ajouter à votre profil : pseudo
                    Minecraft et présentation.
                </li>
                <li>
                    Votre faction, votre rôle, vos préférences (affichage,
                    notifications) et les dates de création et de modification
                    du compte.
                </li>
                <li>
                    Les lignes, gares et factions que vous suivez, pour vous
                    notifier de ce qui les concerne. Cette liste n&apos;est
                    visible que de vous (page Paramètres, où vous pouvez
                    arrêter un suivi).
                </li>
            </ul>

            <h3>Votre activité sur le site</h3>
            <p>
                Ce que vous créez ou faites sur le site : offres et
                transactions, documents et annonces de faction, trains, lignes,
                gares, schematics, marqueurs de carte, événements, demandes
                d&apos;adhésion et notifications. Une grande partie est visible
                des autres joueurs, car c&apos;est le but du site.
            </p>

            <h3>Discord, si vous liez votre compte</h3>
            <ul>
                <li>
                    Votre identifiant Discord, votre nom d&apos;utilisateur
                    Discord, la date de la liaison et celle de votre dernière
                    connexion par Discord.
                </li>
                <li>
                    Votre photo de profil Discord : sa référence est relevée à
                    chaque connexion par Discord et quand vous utilisez une
                    commande ou un bouton du bot. Le site télécharge
                    l&apos;image lui-même et l&apos;affiche sur votre page de
                    joueur et dans le menu du site ; les navigateurs des
                    visiteurs ne contactent jamais Discord pour l&apos;afficher.
                    Vous pouvez la refuser dans les{" "}
                    <Link to="/parametres">paramètres</Link> (« Ne pas utiliser
                    ma photo Discord ») : l&apos;image gardée par le site est
                    alors effacée.
                </li>
                <li>
                    Lors d&apos;une connexion, le site demande seulement à
                    Discord qui vous êtes et, pour créer un compte, si vous êtes
                    membre du serveur Cube Crusader. Il ne conserve ni votre
                    adresse e-mail Discord, ni le jeton d&apos;accès fourni par
                    Discord.
                </li>
            </ul>

            <h3>Le forum des schematics sur Discord</h3>
            <p>
                Le bot du site lit le forum des schematics du serveur Discord,
                et seulement ce salon. Un post qui contient un fichier .nbt est
                repris dans la galerie du site : son titre, son premier
                message, ses tags, sa première image et le fichier. Un
                nouveau fichier .nbt posté par son auteur devient une nouvelle
                version, avec le texte de son message. Les autres réponses
                restent sur Discord : le bot ne les envoie pas au site et
                rien n&apos;en est enregistré.
            </p>
            <ul>
                <li>
                    Si vous n&apos;avez pas de compte sur le site, il garde
                    seulement votre identifiant Discord et votre nom Discord,
                    pour afficher l&apos;auteur. Rien n&apos;est gardé tant que
                    vous ne publiez pas de fichier .nbt.
                </li>
                <li>
                    Quand vous créez un compte avec Discord ou que vous liez
                    Discord à votre compte, ce que vous avez publié lui est
                    rattaché, et ces deux informations sont effacées.
                </li>
            </ul>

            <h3>Journal d&apos;administration</h3>
            <p>
                Quand un membre de l&apos;équipe agit sur ce qui appartient à
                un joueur (modification, suppression...), l&apos;action est
                inscrite dans un journal : qui l&apos;a faite, sur quoi et
                quand.
            </p>

            <h3>Données techniques</h3>
            <ul>
                <li>
                    <strong>Adresse IP</strong> : utilisée uniquement pour
                    limiter les tentatives de connexion et les créations de
                    compte (protection contre les abus). Elle reste dans la
                    mémoire du serveur une heure au plus et n&apos;est jamais
                    enregistrée dans la base de données.
                </li>
                <li>
                    <strong>Journaux du serveur</strong> : le site note les
                    pages et requêtes reçues (adresse, statut, durée), sans
                    votre nom. Le logiciel du serveur web peut y ajouter
                    l&apos;adresse IP. Ces journaux servent seulement à
                    corriger les erreurs et sont effacés au fil de l&apos;eau.
                </li>
            </ul>

            <h2>Pourquoi</h2>
            <ul>
                <li>
                    Faire fonctionner le service que vous utilisez : votre
                    compte, l&apos;économie du serveur, le réseau ferré, la
                    carte (exécution du service, article 6.1.b du RGPD).
                </li>
                <li>
                    Protéger le site et ses joueurs contre les abus, et garder
                    une trace des actions de modération (intérêt légitime,
                    article 6.1.f du RGPD).
                </li>
                <li>
                    Reprendre dans la galerie ce qui est publié dans le forum
                    des schematics de Discord, qui lui est dédié (intérêt
                    légitime, article 6.1.f du RGPD).
                </li>
                <li>
                    Vous envoyer des notifications par message privé Discord,
                    seulement si vous l&apos;activez dans vos paramètres.
                </li>
            </ul>

            <h2>Qui y a accès</h2>
            <ul>
                <li>
                    <strong>Les autres joueurs</strong> voient votre profil
                    public (nom, pseudo Minecraft, présentation, faction, photo
                    de profil Discord si vous ne l&apos;avez pas refusée) et ce
                    que vous publiez. Votre mot de passe et vos préférences ne
                    sont jamais visibles.
                </li>
                <li>
                    <strong>L&apos;équipe du serveur</strong> (administrateurs)
                    voit ce que demande son rôle de modération.
                </li>
                <li>
                    <strong>Discord</strong>, si vous l&apos;utilisez pour vous
                    connecter, et pour les messages que le bot publie sur le
                    serveur Discord de Cube Crusader.
                </li>
                <li>
                    <strong>Google Fonts</strong> : les polices du site sont
                    chargées depuis les serveurs de Google, qui reçoivent donc
                    votre adresse IP.
                </li>
            </ul>
            <p>
                Discord et Google sont des sociétés américaines : les données
                qu&apos;elles reçoivent peuvent être traitées hors de
                l&apos;Union européenne, selon leurs propres politiques de
                confidentialité.
            </p>

            <h2>Durée de conservation</h2>
            <MarkdownTable>
                <thead>
                    <tr>
                        <th>Données</th>
                        <th>Conservation</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td>Compte, profil et activité</td>
                        <td>Tant que le compte existe</td>
                    </tr>
                    <tr>
                        <td>Liaison Discord</td>
                        <td>
                            Jusqu&apos;à ce que vous la retiriez (page
                            Paramètres) ou que le compte soit supprimé
                        </td>
                    </tr>
                    <tr>
                        <td>Photo de profil Discord</td>
                        <td>
                            Tant que Discord est lié et que vous ne l&apos;avez
                            pas refusée ; une nouvelle photo remplace
                            l&apos;ancienne
                        </td>
                    </tr>
                    <tr>
                        <td>
                            Identifiant et nom Discord d&apos;un auteur sans
                            compte (forum des schematics)
                        </td>
                        <td>
                            Tant qu&apos;un de ses schematics est sur le site,
                            ou jusqu&apos;à la création de son compte
                        </td>
                    </tr>
                    <tr>
                        <td>Adresse IP (limitation des abus)</td>
                        <td>Une heure au plus, en mémoire seulement</td>
                    </tr>
                    <tr>
                        <td>Journaux du serveur</td>
                        <td>Taille limitée, les plus anciennes lignes sont effacées</td>
                    </tr>
                    <tr>
                        <td>Journal d&apos;administration</td>
                        <td>Conservé pour la traçabilité de la modération</td>
                    </tr>
                    <tr>
                        <td>Sauvegardes de la base</td>
                        <td>Environ 5 semaines (7 quotidiennes, 4 hebdomadaires)</td>
                    </tr>
                </tbody>
            </MarkdownTable>

            <h2>Cookies et stockage local</h2>
            <p>
                Le site n&apos;utilise aucun cookie publicitaire ni de mesure
                d&apos;audience : aucun consentement n&apos;est donc demandé.
                Il n&apos;utilise que ce qui est nécessaire à son
                fonctionnement :
            </p>
            <ul>
                <li>
                    <strong>Deux cookies techniques</strong>, déposés seulement
                    pendant une connexion ou une inscription avec Discord, pour
                    la sécuriser : ils expirent au bout de 10 et 15 minutes.
                </li>
                <li>
                    <strong>Votre session</strong>, gardée dans
                    l&apos;onglet du navigateur : elle disparaît quand vous le
                    fermez et expire après deux heures.
                </li>
                <li>
                    <strong>Vos choix d&apos;affichage</strong> (thème clair ou
                    sombre, options de la carte, dernière version des
                    nouveautés que vous avez vue), enregistrés dans votre
                    navigateur et jamais envoyés au serveur.
                </li>
            </ul>

            <h2>Vos droits</h2>
            <p>
                Vous pouvez à tout moment demander à consulter, corriger,
                exporter ou supprimer vos données, ou vous opposer à leur
                utilisation. Une partie se fait directement sur le site :
                modifier votre profil, refuser l&apos;affichage de votre photo
                Discord ou délier Discord dans les{" "}
                <Link to="/parametres">paramètres</Link>. Pour le reste,
                notamment la suppression du compte, écrivez à Averon sur
                Discord (<strong>@the_averon</strong>). À la suppression,
                votre compte et ce qui y est rattaché sont effacés ; le journal
                d&apos;administration peut garder la trace des actions passées,
                et les sauvegardes s&apos;effacent d&apos;elles-mêmes dans les
                semaines qui suivent.
            </p>
            <p>
                Supprimer votre post du forum des schematics sur Discord masque
                le schematic sur le site ; pour l&apos;effacer complètement,
                écrivez à Averon.
            </p>
            <p>
                Si vous estimez que vos droits ne sont pas respectés, vous
                pouvez adresser une réclamation à la{" "}
                <a
                    href="https://www.cnil.fr/fr/plaintes"
                    target="_blank"
                    rel="noopener noreferrer"
                >
                    CNIL
                </a>
                .
            </p>
        </section>
    );
}
