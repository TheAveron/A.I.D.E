import { Link } from "react-router";

/**
 * Bottom of every page (hidden on full-screen maps, see
 * hooks/network/fullscreen_map.ts): the legal pages and how to reach the
 * publisher, and the release the site was built from. Kept to one line on a
 * wide screen.
 */
function Footer() {
    return (
        <footer className="site-footer">
            <div className="site-footer-inner">
                <p className="site-footer-brand">
                    A.I.D.E, site communautaire de Cube Crusader
                </p>
                <ul className="site-footer-links" aria-label="Informations légales">
                    <li>
                        <Link to="/mentions-legales">Mentions légales</Link>
                    </li>
                    <li>
                        <Link to="/confidentialite">Confidentialité</Link>
                    </li>
                    <li>
                        <Link to="/mentions-legales#contact">Contact</Link>
                    </li>
                </ul>
            </div>
            <div className="site-footer-bottom">
                <p className="site-footer-note">
                    Site non officiel de Minecraft, ni approuvé par Mojang ni
                    Microsoft, ni associé à eux.
                </p>
                <p className="site-footer-version">
                    <Link to="/nouveautes">Version {__APP_VERSION__}</Link>
                </p>
            </div>
        </footer>
    );
}

export default Footer;
