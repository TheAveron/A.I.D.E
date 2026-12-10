import { Link } from "react-router";

/** Legal notice (LCEN, article 6): who publishes and hosts the site. */
export default function LegalNotice() {
    return (
        <section className="text-section legal-page">
            <h1>Mentions légales</h1>
            <p className="legal-updated">Dernière mise à jour : 10 décembre 2026</p>

            <h2>Éditeur du site</h2>
            <p>
                A.I.D.E est le site communautaire du serveur Minecraft Cube
                Crusader. C&apos;est un site non professionnel et sans but
                lucratif, édité à titre personnel par <strong>Averon</strong>,
                qui en est aussi le directeur de la publication.
            </p>

            <h2>Hébergement</h2>
            <p>
                Le site est hébergé par son éditeur, <strong>Averon</strong>,
                sur un serveur personnel.
            </p>

            <h2 id="contact">Contact</h2>
            <p>
                Pour une question, un signalement ou une demande concernant vos
                données, écrivez à <strong>Averon</strong> sur Discord :{" "}
                <strong>@the_averon</strong>. Il est aussi présent sur le
                serveur Discord de Cube Crusader.
            </p>

            <h2>Contenus publiés par les joueurs</h2>
            <p>
                Les factions, documents, annonces, offres, schematics et autres
                contenus créés par les joueurs sont publiés sous la
                responsabilité de leurs auteurs. Pour signaler un contenu
                illicite ou qui vous concerne, contactez Averon : il sera
                examiné et retiré si nécessaire dans les meilleurs délais.
            </p>

            <h2>Propriété intellectuelle</h2>
            <p>
                Minecraft est une marque de Mojang Synergies AB. Ce site
                n&apos;est pas un produit officiel de Minecraft : il n&apos;est
                ni approuvé par Mojang ou Microsoft, ni associé à eux.
            </p>
            <p>
                Le code du site est libre, sous licence GNU GPL v3, et
                disponible sur{" "}
                <a
                    href="https://github.com/TheAveron/A.I.D.E"
                    target="_blank"
                    rel="noopener noreferrer"
                >
                    GitHub
                </a>
                . Les contenus publiés par les joueurs restent à leurs
                auteurs.
            </p>

            <h2>Données personnelles</h2>
            <p>
                Les données collectées, leur usage et vos droits sont décrits
                dans la{" "}
                <Link to="/confidentialite">politique de confidentialité</Link>.
            </p>
        </section>
    );
}
