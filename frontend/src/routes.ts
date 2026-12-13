import {
    type RouteConfig,
    route,
    index,
    prefix,
    layout,
} from "@react-router/dev/routes";

const aideRoutes = [
    index("./app/pages/home.tsx"),

    route("login", "./app/pages/auth/login.tsx"),
    route("register", "./app/pages/auth/register.tsx"),
    // Back from Discord (the backend's /auth/discord/callback sends here)
    route("connexion/discord", "./app/pages/auth/discord_login.tsx"),
    // Creating an account with Discord: picking a name
    route("inscription/discord", "./app/pages/auth/discord_signup.tsx"),

    layout("./app/utils/requireauth.tsx", [
        route("contribuer", "./app/pages/contribution.tsx"),
        route("profile", "./app/pages/users/profile.tsx"),
        route("parametres", "./app/pages/users/settings.tsx"),
        route("offers", "./app/pages/offers/offers.tsx"),
        route("transactions", "./app/pages/offers/transactions.tsx"),
        route("notifications", "./app/pages/users/notifications.tsx"),
        route("trains", "./app/pages/network/trains.tsx"),
        route("trains/new", "./app/pages/network/train_new.tsx"),
        route("train/:trainid", "./app/pages/network/train_page.tsx"),
        route("schematiques", "./app/pages/schematics/gallery.tsx"),
        route("schematiques/nouveau", "./app/pages/schematics/new.tsx"),
        route(
            "schematique/:schematicid",
            "./app/pages/schematics/detail.tsx",
        ),
        route("admin", "./app/pages/admin/admin.tsx"),

        route(
            "faction/:factionid/documents/new",
            "./app/pages/factions/document_editor.tsx",
            { id: "document-new" },
        ),
        route(
            "faction/:factionid/documents/:docname/edit",
            "./app/pages/factions/document_editor.tsx",
            { id: "document-edit" },
        ),
        route(
            "faction/:factionid/documents/:docname/historique",
            "./app/pages/factions/document_history.tsx",
        ),
        route("user/:userid", "./app/pages/users/user_page.tsx"),
    ]),

    // The archives: former servers, frozen (read only). Everything about the
    // current server, Age of Steam, lives outside of them.
    ...prefix("archives", [
        index("./app/pages/archives/archives.tsx"),

        ...prefix("documentation", [
            route("CubeCrusaders", "./app/pages/archives/docs/cc_docslist.tsx"),
            route("/:server/:page", "./app/pages/archives/docs/document.tsx"),
            route(
                "/:server/:folder/:page",
                "./app/pages/archives/docs/folder_document.tsx",
            ),
        ]),

        ...prefix("maps", [
            route(":page", "./app/pages/archives/maps/mappage.tsx"),
        ]),
    ]),

    // Lines, stations and factions are public (issue 201): a visitor reads
    // them, the actions and the members' parts ask for a login
    route("factions", "./app/pages/factions/factions.tsx"),
    route("faction/:factionid/:tab?", "./app/pages/factions/faction_page.tsx"),
    route("lines", "./app/pages/network/lines.tsx"),
    route("line/:code", "./app/pages/network/line_page.tsx"),
    route("stations", "./app/pages/network/stations.tsx"),
    route("station/:stationid", "./app/pages/network/station_page.tsx"),

    // The factions' documents are public, like the API that serves them
    route(
        "faction/:factionid/documents/:docname",
        "./app/pages/factions/faction_document.tsx",
    ),

    route("actual", "./app/pages/archives/maps/currentmap.tsx"),
    route("network", "./app/pages/network/network.tsx"),
    route("evenements", "./app/pages/events/events.tsx"),
    route("codes-adresse", "./app/pages/addresscodes/registry.tsx"),

    route("documentation", "./app/pages/documentation/documentation.tsx"),
    route("nouveautes", "./app/pages/news/news.tsx"),

    route("mentions-legales", "./app/pages/legal/legal_notice.tsx"),
    route("confidentialite", "./app/pages/legal/privacy.tsx"),
    ...prefix("documentation/AgeOfSteam", [
        index("./app/pages/documentation/aos_document.tsx", {
            id: "aos-doc-index",
        }),
        route(":page", "./app/pages/documentation/aos_document.tsx", {
            id: "aos-doc-page",
        }),
    ]),

    route("*", "./app/pages/404.tsx"),
];

export default [route("/", "./app/App.tsx", aideRoutes)] satisfies RouteConfig;
