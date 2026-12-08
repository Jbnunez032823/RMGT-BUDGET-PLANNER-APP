> **WEB EDITION:** Read [START_HERE.txt](START_HERE.txt) for hosting and [WEB_EDITION_NOTES.md](WEB_EDITION_NOTES.md) for current scope and tests. The original local guide below is retained for developer reference; its local launchers and demo passwords do not apply to cloud deployment.

# RMGT BUDGET PLANNER APP

**Multi-SBU Real-Time Budgeting, Forecasting, Workflow & Consolidation — academic project edition**

A working, locally hosted browser application built around the requirements in **Budgeting Apps Framework — RMGT Finals** (the professor's six-page reference document). The demo is populated with **illustrative, non-real company figures** so you can use the dashboard without importing anything first.

## 1. How to start the app

### Windows — easiest

1. Download and unzip **RMGT_BUDGET_PLANNER_APP.zip**.
2. Install **Python 3.10 or later** if it is not already installed. During installation, check **Add Python to PATH**.
3. Double-click **`START_RMGT_APP.bat`**.
4. The launcher installs the Python dependencies, starts the local server, and opens your browser after the service is ready.
5. If needed, manually open **http://127.0.0.1:8765**.
6. Keep the terminal window open while using the application; close it to stop the server.

### Mac / Linux or command-line option

```bash
cd RMGT_BUDGET_PLANNER_APP
python3 -m pip install -r requirements.txt
python3 run_app.py
```

Then open http://127.0.0.1:8765.

**No internet connection is needed after dependencies are installed** (the optional typography font may fall back to a system font).

## 2. Demo login accounts

| Username | Password | Role | Access |
|---|---|---|---|
| `admin` | `RMGT2026!` | Corporate FP&A / Admin | All business units, macro scenarios and final release |
| `gm_hotel` | `RMGT2026!` | SBU General Manager | Hotel plans, inputs, GM sign-off |
| `gm_rest` | `RMGT2026!` | SBU General Manager | Restaurant plans and sign-off |
| `gm_cafe` | `RMGT2026!` | SBU General Manager | Café plans and sign-off |
| `gm_laundry` | `RMGT2026!` | SBU General Manager | Laundry plans and sign-off |
| `gm_comm` | `RMGT2026!` | SBU General Manager | Commissary plans and sign-off |
| `gm_dorm` | `RMGT2026!` | SBU General Manager | Dormtel plans and sign-off |
| `head_cafe` | `RMGT2026!` | Department head | Café operational drivers; restricted ledger account access |

Passwords are salted and hashed in the database. For a new installation you can change the shared initial password with the `RMGT_DEMO_PASSWORD` environment variable **before the database is first created**. The shared demo credentials are not intended for public deployment.

## 3. What you can do

| Framework requirement | Implemented capability |
|---|---|
| Six SBU business types | Hotel, Restaurant, Café, Laundry, Commissary, Dormtel; add new SBUs via **Set up** |
| Unified P&L | Revenue, COS, direct payroll, direct/undistributed OpEx, fixed charges, depreciation, interest, tax |
| Core operating KPIs | Occupancy, ADR, RevPAR, available/occupied room nights, average check drivers, cover volume, monthly production/KG rates |
| Five-step workflow | **SET UP → REFRESH → BUILD → REVIEW → RELEASE**. Each stage has its own completion check |
| Governance assumptions | Budget year, current period, inflation, wage/utilities growth, discount, retirement, fees, income tax, EBITDA target |
| Refresh/staging | CSV import of prior-year actuals, prior-year budget, and HR headcounts; rejects duplicate mapping keys and unmapped GL codes |
| Departmental schedules | Monthly operational drivers, manpower plan (headcount/wage/benefits), manual GL budgets, and CapEx schedule |
| Financial math | Real-time driver-to-revenue/COS updates and EBITDA → EBIT → EBT → EAT reporting |
| Forecasting | Actual YTD + remaining 3-month/12-month run rate or YoY growth; writes a separate LE_FORECAST version |
| Macro scenarios | Admin applies wage and utilities adjustments to selected LE forecast business units |
| Consolidation | All SBU P&Ls, executive matrix, separate intercompany transfer elimination of seller revenue and buyer COS |
| Collaboration | WebSocket refresh events across authorized open browser sessions on the same server |
| Concurrency | Optimistic revision checks on budget/driver/manpower edits; released submissions are locked |
| Approvals | SBU GM sign-off → Corporate FP&A release after QC passes |
| Audit | Append-only application audit table containing user, timestamp, before/after values, linked SHA-256 hashes |
| Export | Excel `.xlsx` workbook (5 worksheets) and Excel-compatible `.csv` export |

## 4. Formula specifications

- **Hotel / Dormtel monthly revenue:** Capacity × Days in Month × Occupancy % × ADR
- **Restaurant / Café monthly revenue:** Seats × Daily Cover Turns × Days in Month × Average Check
- **Laundry monthly revenue:** KG Processed × Rate per KG
- **Commissary monthly revenue:** Units Produced × Price per Unit
- **Driver-linked variable cost of sales:** Monthly driver revenue × Variable COS %
- **Planned direct labor:** Headcount × Average Monthly Wage
- **Benefits & incentives:** Planned Direct Labor × Benefit %
- **Gross Profit:** Revenue − Cost of Sales
- **EBITDA:** Gross Profit − Payroll − Operating Expenses − Operating Fixed Charges
- **EBIT:** EBITDA − Depreciation & Amortization
- **EBT:** EBIT − Interest
- **EAT:** EBT − Income Tax. When no manual tax amount is posted, the budget plan's approved tax rate estimates the income tax provision on positive EBT.
- **EBITDA %:** EBITDA / Revenue × 100
- **RevPAR:** Rooms Revenue / Available Room Nights
- **Cost per occupied room:** (COS + Payroll + OpEx) / Occupied Room Nights
- **Group internal elimination:** Consolidated Revenue − Recorded Intercompany Transfers; Consolidated COS − Recorded Intercompany Transfers. The elimination is neutral to EBITDA when both sides are already posted.

**Financial assumptions:** Values including the discount and fee percentages are stored for governance. An approved tax rate affects tax estimates; wage and utility assumptions affect LE forecast scenarios when explicitly applied. Other assumptions do *not* silently change driver revenue formulas or override manually entered GL amounts.

## 5. Five-step classroom demonstration

The six sample 2027 budget plans start at **BUILD** with setup and historical refresh already prepared so you can experiment immediately.

1. Select **RMGT Coffee House** and **2027**.
2. In **03 · Build budget**, choose June. Adjust seating capacity, cover turns, or average check and click **Calculate & save month**. The linked monthly revenue and variable COS change automatically.
3. Update **Manpower Planning**, enter a new CapEx item, and confirm the CapEx schedule. Edit a manual operating expense GL amount if needed.
4. Open **Performance reports** and **Forecast laboratory**. Preview a 3-month forecast, apply it to LE_FORECAST, and view that version in reports.
5. Open **Group consolidation** to review internal-transfer eliminations. Export the Excel workbook.
6. To demonstrate approvals, move the café plan from **BUILD** to **REVIEW** as `admin`, log out, sign in as `gm_cafe` to provide the GM approval, and finally return as `admin` to **Release**. Released plans prevent further edits.
7. Alternatively, choose **2028**, create a new plan via **Set up** and demonstrate all five stages from the beginning. The refresh gate correctly requires 12 months of 2027 actual/budget/HR data.

**Demo sample data is intentionally fictional**, and release should be shown using a disposable demo copy. Deleting the database resets the entire demo.

## 6. Import file formats

### Historical financial lines

Save a CSV file with exactly these headers (additional columns may be ignored):

```csv
period_month,account_code,amount
1,4020,100000.00
1,5000,42000.00
2,4020,110000.00
2,5000,46200.00
```

Choose **ACTUAL** or **ORIGINAL_BUDGET** in **Refresh data**. Each unique month + GL code occurs at most once per file. All account codes must exist in the chart of accounts.

### HR headcount

```csv
period_month,headcount
1,18
2,19
3,18
```

Choose **HR**. Prior-year coverage must include each of the twelve periods to pass the refresh gate. See `examples/` for complete 12-month sample files for the demo café.

## 7. Data storage and safety

- All submitted edits and schedules are stored locally in **`rmgt_data.sqlite3`** (created on first launch).
- Each open browser session connected to this server receives WebSocket update notices; screens refresh when a permitted edit is saved.
- SBU managers cannot view another SBU's data. Department heads have restricted department account input rights.
- Edit version checks prevent silent stale writes. General Manager sign-off and corporate release are separate authorizations.
- To reset demo data: **stop the app**, then delete `rmgt_data.sqlite3` (and its `-wal`/`-shm` companion files, if present). The next launch recreates six fictional SBUs.
- Keep a backup copy of the database before using real school/project data.

## 8. Framework alignment and production limitations

This is a **working, self-hosted academic prototype**, not a deployed corporate multi-tenant SaaS. It implements the professor's planning domain, workflow, calculations, access checks and real-time update pattern, but simplifies the framework's proposed production stack:

- **Frontend:** Plain HTML/CSS/JavaScript instead of Next.js/React/AG-Grid Enterprise, to make it easy to start from a ZIP file. The tables are editable but do not have AG-Grid's multi-cell paste or pivot features.
- **Backend/database:** FastAPI with SQLite on one computer instead of a deployed PostgreSQL/Supabase cluster with database-enforced row-level security and ABAC. Access checks are enforced in the FastAPI endpoints. This should not be exposed to the public internet as-is.
- **Realtime:** Native WebSockets for a single application process rather than a distributed Socket.io/Supabase realtime bus.
- **Concurrency:** Optimistic revisions and release locking exist; temporary active-cell column locks are not implemented.
- **Data refresh:** CSV imports rather than a direct NetSuite integration.
- **Intercompany:** User-recorded matched transfer amounts (already posted in buyer COS/seller revenue) are eliminated in the corporate report; automated cross-ledger detection/matching is not implemented.
- **Export:** Genuine Excel `.xlsx` and CSV reports are generated, but exact company-specific USALI templates/pivot views would require further customization.
- **Security:** This is a demo: no public deployment setup, SSO/MFA, per-tenant database isolation, or independent immutable off-site audit ledger.

For production, the recommended next phase is migrating the database to PostgreSQL/Supabase, implementing true RLS/ABAC, using React/AG-Grid for high-volume worksheets, adding distributed realtime, and validating accounting rules against your professor's original Annual Business Plan spreadsheet. The six-page framework provides architecture and formulas but does not supply the complete real financial planning workbook, so the demo's account list and sample amounts are illustrative.

## 9. Project structure

```text
RMGT_BUDGET_PLANNER_APP/
  START_RMGT_APP.bat  # Windows launcher
  START_RMGT_APP.sh   # Mac/Linux launcher
  run_app.py          # Opens the browser once the local server is ready
  server.py           # API, database, formulas, roles, QC, export
  requirements.txt    # Python dependencies
  static/
    index.html        # Browser app shell + login screen
    styles.css        # Responsive styling
    app.js            # Working frontend interactions
  examples/
    prior_year_actuals.csv
    prior_year_budget.csv
    headcount.csv
  tests/
    test_app.py        # Automated API + math + access checks
  README.md
```

**RMGT BUDGET PLANNER APP — Academic / demonstration use.**
