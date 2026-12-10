import { Link } from "react-router";

/**
 * Bottom of every page (hidden on full-screen maps, see
 * hooks/network/fullscreen_map.ts): the legal pages and how to reach the
 * publisher. Kept to one line on a wide screen.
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
            <p className="site-footer-note">
                Site non officiel de Minecraft, ni approuvé par Mojang ni
                Microsoft, ni associé à eux.
            </p>
        </footer>
    );
}

export default Footer;
