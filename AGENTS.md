# AGENTS.md

"АИС ДШИ" (art-school information system). Two independent npm packages, **no root workspace/manifest** — run every command from inside `backend/` or `frontend/`. Dependencies are not installed in either package; run `npm install` first.

## Strict language rule
- **Always communicate with the user in Russian** — responses, questions, explanations and status updates.
- **All comments in newly written code must be in Russian.**

## Layout
- `backend/` — Express 5 + TypeScript API. Entry `src/index.ts`, run with `tsx` (no build step). Listens on `PORT` (default `5000`).
- `frontend/` — React 19 + Vite + React Router SPA. Entry `src/main.tsx`; all routes are declared in `src/App.tsx`. Dev server on `5173`.

## Commands
Backend:
- `npm run dev` — `tsx watch src/index.ts`
- No tests (`npm test` is a placeholder that exits 1). No lint/build scripts.

Frontend:
- `npm run dev`
- `npm run build` — `tsc -b && vite build`; this is the only typecheck.
- `npm run lint` — `oxlint` (not ESLint). Config is `frontend/.oxlintrc.json`.
- No test setup exists.

## Frontend conventions
- Tailwind **v4**, CSS-first: there is no `tailwind.config.js`. Theme tokens are defined in `src/styles/index.css` inside `@theme`. Use them instead of default palette colors: `bg-bg-page`, `bg-bg-card`, `bg-bg-input`, `border-border-main`, `text-text-muted`, `bg-btn-accent`, `hover:bg-btn-hover`, `text-btn-text`.
- `src/styles/App.css` is unused Vite boilerplate (`main.tsx` imports only `index.css`).
- `tsconfig.app.json` sets `verbatimModuleSyntax` and `erasableSyntaxOnly` — use `import type` for type-only imports; no `enum`, `namespace`, or constructor parameter properties. `noUnusedLocals`/`noUnusedParameters` are on, so `npm run build` fails on unused symbols.
- Routes are case-sensitive and inconsistently cased (`/auth`, `/set-new-password`, `/RecoveryPage`, `/Help`). Add new routes in `App.tsx`.
- Auth is currently mocked: module-level `isAuth` / `isDataUserCorrect` constants (both `false`) gate `/` and `/SetNewPassword`.
- Icons come from `lucide-react`. User-facing UI copy is in Russian — keep new text Russian.

## Backend
- CORS is hard-coded to `http://localhost:5173` in `src/index.ts`; update it if the frontend dev port changes.
- `POST /api/auth/login` is a stub with hardcoded users (`admin`/`123` → admin, `spiderman`/`123` → student). The frontend does **not** call it yet (the login button is a `<Link to="/">`); connecting them is unfinished work, not a bug to silently "fix".
- `dotenv` is loaded; `.env` is optional and not committed.

## Gotchas
- No CI, README, backend linter, or test suite. Don't invent commands that aren't in the package scripts.
- No `.gitignore` — `node_modules/` and `dist/` are not ignored, so avoid committing generated output.
