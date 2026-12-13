import { Link, useLocation } from "react-router";

/**
 * For a visitor on a public page: what a login adds, with a link that brings
 * them back here once logged in.
 */
export default function LoginHint({ children }: { children: string }) {
    const location = useLocation();

    return (
        <p className="login-hint">
            <Link to="/login" state={{ from: location }}>
                Se connecter
            </Link>{" "}
            {children}
        </p>
    );
}
