import FormDialog from "../common/form_dialog";
import { useRoleCategories } from "../../hooks/admin/admin";
import type { AdminUserType } from "../../types/admin";

/**
 * The roles of one account, one line per category of the staff with what it
 * allows; the admin is flagged as full access. Each box is applied at once
 * (after a confirmation), like the server records it: one change at a time.
 */
export default function AdminRolesDialog({
    user,
    onToggle,
}: {
    user: AdminUserType;
    onToggle: (user: AdminUserType, role: string) => void;
}) {
    return (
        <FormDialog
            label="Rôles"
            buttonClassName="button button-quiet"
            title={`Rôles de l'équipe : ${user.username}`}
        >
            <RoleList user={user} onToggle={onToggle} />
        </FormDialog>
    );
}

function RoleList({
    user,
    onToggle,
}: {
    user: AdminUserType;
    onToggle: (user: AdminUserType, role: string) => void;
}) {
    const { categories, loading, error } = useRoleCategories();

    if (error) return <p role="alert">{error}</p>;
    if (loading) return <p>Chargement...</p>;

    return (
        <form className="admin-roles" onSubmit={(e) => e.preventDefault()}>
            {user.has_password === false && (
                <p className="admin-note">
                    Ce compte n&apos;a pas de mot de passe : il doit en choisir
                    un avant de recevoir un rôle.
                </p>
            )}
            <ul>
                {categories.map((c) => (
                    <li key={c.role} className={c.root ? "admin-role-root" : ""}>
                        <label>
                            <input
                                type="checkbox"
                                checked={user.global_roles.includes(c.role)}
                                onChange={() => onToggle(user, c.role)}
                            />
                            <span>
                                <strong>{c.label}</strong>{" "}
                                <code>{c.role}</code>
                                {c.root && (
                                    <span className="admin-role-badge">
                                        Accès complet
                                    </span>
                                )}
                            </span>
                        </label>
                        <p>{c.description}</p>
                    </li>
                ))}
            </ul>
            <p className="admin-note">
                Chaque rôle donné ou retiré est inscrit au journal et annoncé
                dans le salon Discord des alertes de l&apos;équipe.
            </p>
        </form>
    );
}
