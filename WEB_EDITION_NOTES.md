# RMGT BUDGET PLANNER APP — Web Edition v1.2 — Blank Start

December 8, 2026. Start with `START_HERE.txt`, not the legacy local README. This package requires a hosting account to obtain a public HTTPS URL. It is not a live public deployment yet. Users need only a browser. The server uses Python 3.12 (no installation on users' devices).

## Framework coverage

| Professor's November 25 framework | Implementation |
|---|---|
| Six SBU business types, revenue centers, cost and expense categories | Six named business-unit placeholders, unified account mapping and monthly P&L |
| Set Up → Refresh → Build → Review → Release | Sequential gates, actual/prior budget/HR CSV mapping, driver/manpower/CapEx schedules, variance notes, GM sign-off and corporate release lock |
| Revenue formulas and KPIs | Calendar days, occupancy/ADR, seats/turnover/check, laundry and commissary volume/rate; room ADR and RevPAR use rooms revenue only |
| Forecasting | Bottom-up drivers, last-three/last-twelve/YoY trend methods and wage/utilities macro adjustments |
| Consolidation | Group revenue, COS, gross profit, OpEx, EBITDA and margins; budget intercompany elimination based on recorded transfer amounts |
| Collaboration/security | Single-instance WebSocket notifications, optimistic edit versions, release locks, eight preconfigured accounts and API access checks, hash-linked audit history |
| Export | CSV and five-sheet XLSX workbook |

## Scope and limitations

Academic prototype, not an exact production implementation of the proposed technology stack. Plain JavaScript and CSS replace React/AG-Grid; FastAPI is used as recommended, but SQLite replaces PostgreSQL/Supabase. No database-level RLS, enterprise cell-lock leases, multiple independent tenants, automatic NetSuite connector, full batch-level commissary ledger, exact official USALI workbook layout, or independently immutable audit store. Transfers are recorded for original budget only; forecast/actual elimination is not implemented. Some setup assumptions are recorded for planning rather than automatically driving every line item. No self-registration or MFA. Cost-center restrictions apply to writes; department heads can view their assigned SBU. Use fictional classroom data only. All six initial 2027 plans start in SET_UP, with zero financial records and unconfirmed assumptions. Existing databases are not reset automatically; select a new path for a clean start. Existing laptop data is not imported automatically. Free Render hosting has temporary filesystem storage; a persistent database is not included. The legacy render.yaml describes paid hosting; do not deploy that Blueprint for a free service. No guarantee of public availability until a host is connected and deployed.

## Verification

- Five updated automated regression tests passed: empty workspace, six SBU revenue formulas, imports and permissions, full workflow and forecasting, reinitialization preserves new data.
- Cloud smoke test passed against a running Uvicorn server: HTTP page and API, all eight unique account logins, rejection of local default password, role isolation, cross-session WebSocket broadcast, XLSX download, data retained across restart, logout revokes session.
- JavaScript syntax check passed.
- This update was tested locally against a real HTTP/WebSocket server, not on the user’s live Render deployment. There are no Windows launchers in this package.

## Developer checks

`python -m unittest discover -s tests -v`
`python tests/cloud_smoke.py`
`node --check static/app.js`

Dependencies are pinned to versions used in verification. Sessions expire after 12 hours. Cloud accounts must have distinct generated secrets. Never put the passwords in the repository or share the corporate administrator account with all users.
