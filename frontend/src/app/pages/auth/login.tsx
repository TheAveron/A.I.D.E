import { Link, useLocation } from "react-router";

import { useDiscordOffer } from "../../hooks/discord/discord";
import { useLogin } from "../../hooks/users/auth";
import { discordResult } from "../../utils/discordlogin";

import logo from "../../../assets/images/CC_logo.png";

import "../../../assets/css/pages/login.css";

function Login() {
    const { form, loading, message, onSubmit } = useLogin();
    const discordEnabled = useDiscordOffer().enabled;
    const discord = discordResult(useLocation().search);

    const {
        register,
        formState: { errors },
    } = form;

    return (
        <>
            <div className="content">
                <section id="login">
                    <form className="App" onSubmit={onSubmit}>
                        <div className="imgcontainer">
                            <img
                                src={logo}
                                style={{
                                    maxWidth: "20vw",
                                    maxHeight: "20vh",
                                    borderRadius: "100%",
                                }}
                                alt="Avatar"
                                className="avatar"
                            />
                        </div>
                        <div className="container">
                            {discord && !discord.ok && (
                                <p role="alert" style={{ color: "red" }}>
                                    {discord.text}
                                </p>
                            )}
                            {message && (
                                <p role="alert" style={{ color: "red" }}>
                                    {message}
                                </p>
                            )}
                            <label htmlFor="login-username">
                                <b>Nom d'utilisateur</b>
                            </label>
                            <input
                                id="login-username"
                                type="text"
                                autoComplete="username"
                                {...register("username", {
                                    required: true,
                                })}
                                placeholder="Entrer votre nom"
                            />
                            {errors.username && (
                                <span style={{ color: "red" }}>
                                    *Nom* obligatoire
                                </span>
                            )}
                            <label htmlFor="login-password">
                                <b>Mot de passe</b>
                            </label>
                            <input
                                id="login-password"
                                type="password"
                                autoComplete="current-password"
                                {...register("password", {
                                    required: true,
                                })}
                                placeholder="Entrez votre mot de passe"
                            />
                            {errors.password && (
                                <span style={{ color: "red" }}>
                                    *Mot de passe* obligatoire
                                </span>
                            )}

                            <div className="form-end">
                                <input
                                    type="submit"
                                    className="button"
                                    value={
                                        loading ? "Chargement ..." : "Se connecter"
                                    }
                                    disabled={loading}
                                />
                                <Link to="../register">Pas de compte ?</Link>
                            </div>
                            {discordEnabled && (
                                <div className="login-discord">
                                    <span>ou</span>
                                    {/* A whole page load: the backend sends
                                        the browser on to Discord */}
                                    <a
                                        className="button button-quiet"
                                        href="/auth/discord/login"
                                    >
                                        Se connecter avec Discord
                                    </a>
                                </div>
                            )}
                        </div>
                    </form>
                </section>
            </div>
        </>
    );
}

export default Login;
