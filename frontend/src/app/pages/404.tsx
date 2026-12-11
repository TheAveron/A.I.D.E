import logo from "../../assets/images/Error.png";

import { GoBackButton } from "../components/common/return";
import { usePageTitle } from "../utils/pagetitle";

function Error404() {
    usePageTitle("Page introuvable");
    return (
        <div className="content">
            <section id="error">
                <img
                    alt="Minecraft"
                    id="credits-logo"
                    src={logo}
                    style={{ width: "40vw" }}
                />
                <p>
                    Oops, il semblerait que la page que vous cherchiez n'existe
                    pas
                </p>
                <GoBackButton label="Accueil" to="/" />
            </section>
        </div>
    );
}

export default Error404;
