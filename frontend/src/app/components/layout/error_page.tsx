/**
 * What a page shows when it crashed, instead of React Router's own page (in
 * English, without the site around it). Reloading is the first thing to try;
 * the link home is a full load too, so nothing of the broken state remains.
 */
function ErrorPage() {
    return (
        <div className="content">
            <section id="error">
                <h1>Cette page a rencontré un problème</h1>
                <p>
                    Une erreur inattendue a empêché d'afficher cette page.
                    Réessayez ; si elle revient, signalez-la sur Discord.
                </p>
                <div className="error-actions">
                    <button
                        type="button"
                        className="button"
                        onClick={() => window.location.reload()}
                    >
                        Recharger la page
                    </button>
                    <a className="button button-quiet" href="/">
                        Accueil
                    </a>
                </div>
            </section>
        </div>
    );
}

export default ErrorPage;
