import { isRouteErrorResponse, Outlet, useRouteError } from "react-router";
import Header from "./components/layout/header";
import Footer from "./components/layout/footer";
import SectionTabs from "./components/layout/section_tabs";
import AuthProvider from "./utils/authprovider";
import { useDefaultTitle } from "./utils/pagetitle";
import ErrorPage from "./components/layout/error_page";
import Error404 from "./pages/404";

import "../assets/css/styles.css";

function App() {
    useDefaultTitle();
    return (
        <AuthProvider>
            <Header />
            <main id="main">
                <SectionTabs />
                <Outlet />
            </main>
            <Footer />
        </AuthProvider>
    );
}

/**
 * A page that crashed: the site stays around it (header, menus, footer) and
 * the visitor gets a message in French rather than React Router's own page.
 */
export function ErrorBoundary() {
    const error = useRouteError();
    const notFound = isRouteErrorResponse(error) && error.status === 404;
    if (!notFound) console.error(error);
    return (
        <AuthProvider>
            <Header />
            <main id="main">{notFound ? <Error404 /> : <ErrorPage />}</main>
            <Footer />
        </AuthProvider>
    );
}

export default App;
