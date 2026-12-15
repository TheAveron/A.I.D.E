# A.I.D.E frontend — notes pour Claude

Chargé quand Claude travaille dans `frontend/`, en plus du `CLAUDE.md` de la racine (règles, carte, vérifications). Chemins CSS relatifs à `src/assets/css/`, les autres à `src/app/`, sauf mention.

## Pièges CSS

Règles globales sur des **balises** :
- `header` (fixe, `layout/header.css`) et `nav` (`flex: 1; space-between`) : ne pas les réutiliser sans neutraliser (`PageHeader` est une `<div>`, `.section-tabs` annule `nav`).
- `section` prend toute la hauteur d'écran (`components/sections.css`) ; `div` est en `flex-direction: column` (`base/layout.css`).
- `.snippet-container ul/li` transforme les listes en lignes bordées : surcharger par un sélecteur plus précis.
- `layout/grid.css` est chargé après les composants et gagne à spécificité égale.
- Les sélecteurs descendants d'un composant atteignent ce qu'on y place (ex. `<dialog>` dans `.page-header`) : cibler précisément.

## Conventions

- **Thèmes** : `data-theme` sur `<html>`, couleurs en variables CSS. En clair, `--primary`/`--secondary` sont pâles : texte coloré en `--success-fg` ou `color-mix`. Un `<img>` (SVG compris) ne voit pas les variables : lui donner un fond clair.
- Lint `react-refresh/only-export-components` : un fichier de page/composant n'exporte que des composants ; utilitaires dans `utils/`.
- Site et API sur la même origine, sans `/api` : une page a une adresse distincte des routes d'API (pages `/schematiques`, API `/schematics`).
- Navigation : `utils/navigation.ts` (`NAV_SECTIONS`) alimente menu, onglets et accueil.
- Composants communs : `components/common/page_header.tsx`, `form_dialog.tsx` (création dans un `<dialog>` derrière un bouton, jamais un formulaire ouvert en permanence), `markdown_table.tsx`.
- Requêtes authentifiées : `useApiGet` ; fichier ou image réservé aux connectés → axios en `blob` (`hooks/schematics/schematics.ts`).
- **CSP** (`backend/app/core/csp.py`) : site, Google Fonts, `data:`, `blob:` seulement ; pas de script ni `<style>` en ligne ajouté à la main. `CSP_MODE=report-only` pour diagnostiquer.
- Animations : seulement sous `prefers-reduced-motion: no-preference`, sur `opacity`/`transform`, rien en continu.
- **UX** : penser l'organisation de la page et le parcours ; ne pas entasser les éléments.
- Un changement du frontend ou de `public/` n'est visible côté backend qu'après `npm run build`.
- **Vérifier l'interface** : après un changement visible, lancer le sous-agent `ui-checker` (`.claude/agents/ui-checker.md`). Il prend des captures téléphone et bureau, thèmes sombre et clair, avec `scripts/dev/screenshots.mjs` (Playwright, installé une fois avec `npm install --no-save playwright` dans `frontend/`), et rend un rapport sans rien modifier.
