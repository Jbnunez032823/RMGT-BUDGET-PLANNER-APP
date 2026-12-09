# RMGT BUDGET PLANNER APP — Peso Town Expansion v4.0

This is a cumulative update to Blank Start v1.2 + Retro Pixel v3. It includes the original five games, a new town map, five new games, and workspace features. The application is not deployed by this package. Keep your existing repository and Render service.

## Safe rollout (free Render service)

1. Export every important budget/version/year before committing. On free Render, the existing SQLite file is temporary and may disappear on redeploy or sleep. CSV/XLSX are reports, not complete database backups. This release does not migrate an existing SQLite database or restore all data from reports.
2. Extract the ZIP. At the GitHub repository root, upload **server.py, pgstore.py, requirements.txt, PESO_TOWN_RELEASE.md**. At GitHub's **static** folder upload all files from the package's static folder (including app.js, styles.css and index.html). You can alternatively drag the entire `static` directory together with the four root files at the root in one commit, if GitHub preserves its folder structure. Check the paths before committing. Existing unrelated files can stay. Do not upload a database, password, `.env`, ZIP, or the package's parent folder.
3. To avoid an intermediate incompatible deployment, disable auto-deploy temporarily in Render settings before the first upload, then use Manual Deploy > Deploy latest commit after both uploads are committed. If the final upload is one commit, auto-deploy is fine. Keep Free compute and the same build/start commands. Do not use the old paid Blueprint.
4. Keep all current environment variables. For initial demo use the existing RMGT_DB_PATH. The new release starts with blank financial data if it creates a new DB. No changes to the eight bootstrap account names or password requirements. Rotate any passwords previously exposed.
5. After deploy succeeds, open https://rmgt-budget-planner-app.onrender.com in a fresh browser session. Sign in, verify Executive overview, Town map & quests, Financial health, Manage workspace, Peso Town Tycoon, and Budget Arcade. Check /api/health. It returns storage=sqlite or postgresql (does not expose a connection string).

## Persistent storage — separate, optional PostgreSQL rollout

A PostgreSQL adapter is included; its Python syntax is checked, but it has NOT been integration-tested against a real PostgreSQL or Supabase server in this environment. Do not use it for important data until tested. It uses a small connection pool and existing app-level authorization, not database-level RLS. The single-worker server remains required. Use a fresh dedicated database for testing. Do not connect to a database containing unrelated tables with conflicting names.

Create a Supabase project (review the current free-tier limits), then obtain a PostgreSQL connection URI from the project's connection settings. For Render, a session pooler URI may be necessary if direct IPv6 access is unavailable. Ensure SSL is enabled (sslmode=require). URL-encode special characters in the database password. Add the entire URI as the Render environment variable `DATABASE_URL` (keep secret, never commit it). The server will select PostgreSQL if the variable exists; it will fail rather than silently switch to temporary storage if the connection is not available. Keep the existing eight password variables. Do not change RMGT_DB_PATH yet; it is ignored when DATABASE_URL is active. Render will initialize blank tables if there are no existing business units. This is a new database, not automatic data migration.

Verify deployment, /api/health reports postgresql, login works, create a disposable test business and budget, restart and verify its data is still present, verify cross-user permissions and workflow. If startup fails, remove DATABASE_URL and redeploy to restore SQLite mode (the prior SQLite file may be gone on free Render). Before relying on permanent storage, verify that PostgreSQL backups are configured and accessible. Free Supabase projects can be subject to pausing/limits; no guarantee of uninterrupted or permanent service. Use academic demonstration data only.

## Implemented features and boundaries

- Real town map: access only permitted SBUs, creates no virtual ledger entries. Quest progression mirrors the actual five-stage workflow; the server still enforces all gates and locks.
- Health: transparent margin and cost ratios, prior-year comparison, YTD actual-versus-budget comparison when actuals exist, dashboard notice board, pending workflow notices. No synthetic financial-health score or automated push notifications.
- Preferences: day/night theme; optional GL cell autosave on change (after leaving the field), last acknowledged save time. All other schedules/assumptions/imports/approvals retain explicit saves. Autosave may be rejected by version or stage controls. Do not rely on the status for unsaved drafts.
- Admin can register and rename business units and create/edit/disable additional accounts. Eight original cloud accounts remain controlled by Render secrets. Disabling or changing additional accounts revokes their sessions. No self-registration or MFA.
- Games: original five plus Peso Town Tycoon (12 turns, six virtual businesses, level upgrades, pricing/marketing, economic shocks, monthly P&L), Hotel Hustle, Restaurant Empire, Cashier Chaos, Laundry Legends. All virtual finances are separate from real budgets. Tycoon saves in browser storage; XP and achievement personal bests are browser-local with shared score synchronization for signed-in users. Shared scores are browser-reported and can be manipulated; not suitable for grading or prizes. A daily 70-point challenge and optional synthesized sound effects are included in the new game hub.
- Academic prototype, not full enterprise implementation: plain JS/CSS, FastAPI, optional PostgreSQL (untested integration), no DB-level RLS, enterprise-grade locking, automatic NetSuite connection or exact official USALI templates. No public deployment performed by this update.

## Tests actually run

- `python -m unittest discover -s tests -p test_app.py -q` (5 original regression tests, disposable SQLite database)
- `python tests/test_town.py` (additional admin/access/rename/score isolation/disable test, SQLite)
- `python tests/cloud_smoke.py` (loopback HTTP, eight cloud accounts, live sync, restart, Excel)
- `node tests/game_logic.cjs` (new five games using simulated DOM state transitions and timers)
- `node --check static/app.js`, `node --check static/town.js`, `node --check static/town-games.js`, Python compilation.

Browser navigation was blocked by the current test environment's administrator policy. Visual layouts and real browser interaction have not been validated in this session. PostgreSQL integration and public Render deployment remain to be tested.
