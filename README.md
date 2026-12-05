# Portfolio Tracker

Local-first portfolio management app built with Python 3.12, Gradio, SQLAlchemy,
Pandas, NumPy, SciPy, Plotly, and SQLite.

## Quick Start

```bash
poetry install
poetry run portfolio-init-db
poetry run portfolio-app
```

The app runs at `http://127.0.0.1:7860`.

## Configuration

Database and Discord settings are read from `.env`.

```bash
DATABASE_PATH=/Users/joaoramo/Data/trading_experiment/portfolio_management.sqlite3
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/your-webhook-id/your-webhook-token
PRICE_DROP_THRESHOLD_PCT=0.5
DRIFT_TOLERANCE_PCT=5.0
```

If `.env` is missing, a default path from `config.py` is used.
`DISCORD_WEBHOOK_URL` is optional. When it is absent or invalid, the app emits a
configuration warning and continues with Discord notifications disabled.
Price-drop and allocation-drift thresholds are percentages and fall back to the
values shown above when omitted.

New alerts created by `portfolio-monitor` are posted to the configured Discord
webhook. Delivery failures and rate limits are reported as warnings without
stopping later monitoring cycles.

The parent database directory is created automatically.

## Commands

```bash
poetry run portfolio-init-db   # create/update schema and seed defaults
poetry run portfolio-seed-db   # seed default benchmarks and strategies
poetry run portfolio-app       # run UI app (initializes DB first)
poetry run portfolio-monitor   # continuously evaluate price and drift alerts
poetry run portfolio-monitor --once  # evaluate alerts once and exit
poetry run pytest              # run test suite
```

## UI Overview

Top-level tabs:

- Dashboard
- Rebalance
- Master Data
- Transactions Entry
- Performance
- Tax
- Alerts
- Import / Export
- Settings

Nested tabs:

- Master Data: Brokers, Accounts, Portfolios, Securities
- Transactions Entry: Transactions, Cash Transfer

## Main Workflows

The Dashboard reporting-currency filter converts all position values, totals, and
allocation charts to GBP, EUR, or USD. Account scope can be Live,
Paper/Sandbox/Test, or All Accounts, while the Portfolio filter can aggregate
all matching portfolios or drill into one. Every conversion is normalized
through USD using the latest available FX closes on or before today.

### 1) Master Data

- Create and manage brokers.
- Create and edit accounts (currency, tax wrapper, simulated flag, active flag).
- Create and edit portfolios (description, URL, active flag).
- Manage securities and ticker defaults.

### 2) Transactions

- Add manual transactions (`BUY`, `SELL`, `DIVIDEND`, `SPLIT`, `DEPOSIT`, `WITHDRAWAL`).
- Import CSV into the selected portfolio.
- Transfer cash between accounts (creates paired withdrawal/deposit entries).
- Filter tables by `All`, `Real`, or `Test`.

CSV aliases supported include `Symbol -> Ticker`, `Shares -> Quantity`, `Fee -> Fees`, `Amount -> Total Value`, and `Notes/Memo -> Description`.

### 3) Market Data Import

Use `Import / Export > Import Market Data` to merge prices and FX rates from the
Delta table paths configured in Settings:

- Price rows are stored in `price_history`.
- FX rows are stored in `fx_rate_history`.
- Existing symbol/date rows are updated and new rows are inserted.
- Import failures are stored in `import_error_logs`.

`Import / Export > Export Portfolio Data` creates downloadable CSV files for
positions, transactions, and portfolio KPIs. Exports support Live,
Paper/Sandbox/Test, All Accounts, and individual-portfolio filters. Position and
KPI exports support GBP, EUR, or USD reporting currency. KPI rows contain TWR,
MWR, drawdown, volatility, Sharpe and Sortino ratios plus benchmark-specific
return, Alpha, Beta, Tracking Error, and R-Squared columns.

The same tab also exports:

- A tabular correlation matrix per portfolio, with one row and column per held symbol.
- A daily portfolio-performance time series containing value, daily return, TWR,
  MWR, drawdown, growth index, and growth/return/relative-performance columns for
  every configured benchmark.

### 4) Analytics, Rebalance, Tax

- Dashboard shows summary, positions, and allocation charts.
- Performance provides advanced portfolio analysis: TWR, MWR/XIRR, volatility,
  Sharpe and Sortino ratios, alpha, beta, drawdowns, benchmark tracking error,
  R-Squared, asset correlations, and historical stress tests.
- Rebalance tab compares current vs target asset-class allocation and suggests trades.
- Tax tab shows FIFO realized gains, tax-prep report, and CSV export.

### 5) Alerts

- Active price-drop and portfolio-drift alerts are shown newest first.
- Select one or more active alerts and acknowledge them to move them into history.
- Acknowledgment is persisted in SQLite and the tables refresh immediately.

## Account Scopes

A global account-scope toggle controls Dashboard, Performance, and Tax outputs:

- `Live Mode`: includes real accounts only.
- `Paper / Sandbox / Test Accounts`: includes simulated accounts only.
- `All Accounts`: combines live and simulated accounts.

This prevents simulated accounts from contaminating real portfolio summaries.

## Performance Analysis

The Performance tab includes portfolio drill-down and three sections:

- Returns & Risk: Plotly TWR/MWR and underwater charts plus risk metrics.
- Benchmarking: normalized portfolio/benchmark growth, tracking error, and R-Squared.
- Advanced Analytics: held-asset correlation heatmap and historical stress tests.

The annual risk-free rate and reporting currency are configurable in the tab.
No additional environment variables are required. Run `poetry install` after
pulling changes so Poetry installs the NumPy, SciPy, and Plotly dependencies.

## Settings

Theme selection is saved in:

- `~/.portfolio_management/settings.json`

Current themes: Base, Soft, Monochrome, Glass, Ocean.

## Architecture And Design Notes

Detailed architecture documentation is available at [doc/architecture.md](doc/architecture.md).

## Building Windows (Win64) Executables

A `Makefile` and PyInstaller specification (`packaging/portfolio_tracker.spec`)
are included to compile all four entrypoints into native Win64 PE32+ executables:

- `portfolio-app.exe`
- `portfolio-init-db.exe`
- `portfolio-monitor.exe`
- `portfolio-seed-db.exe`

```powershell
# 1. Install PyInstaller into .venv
make install-tools

# 2. Build shared-runtime Win64 binaries in dist/PortfolioTracker/
make

# 3. Verify Win64 PE32+ headers and run smoke tests
make verify
# Or verify PE32+ headers and bundle contents without executing binaries:
make verify-static

# Optional: build standalone single-file executables in dist/
make build-onefile

# 4. Authenticode-sign the .exe and unsigned _internal .pyd/.dll binaries
make sign-dry-run
make sign
make verify-signatures
# Or build + sign together:
make release
```

### Code Signing (`signtool.exe`)

`make sign` uses Windows SDK `signtool.exe` (install via `winget install --id Microsoft.WindowsSDK.10.0.26100`
or Visual Studio Installer → Windows 11 SDK, or set `SIGNTOOL_PATH`) and signs
all `.exe` binaries plus any currently unsigned `.pyd`/`.dll` files inside `_internal/`
(such as `arro3\core\_core.pyd`). Configure one of:

1. **Microsoft Trusted Signing (Azure Artifact Signing)**:
   Copy `packaging/trusted-signing-metadata.example.json`, fill in your account/profile,
   and set `TRUSTED_SIGNING_METADATA` (and `TRUSTED_SIGNING_DLIB` pointing to `Azure.CodeSigning.Dlib.dll`).
2. **PFX Certificate**:
   Set `SIGN_PFX_PATH` and (optionally) `SIGN_PFX_PASSWORD`.
3. **Windows Certificate Store / USB Token**:
   Set `SIGN_CERT_SHA1` (thumbprint) or `SIGN_CERT_SUBJECT`.

Optional override: `SIGN_TIMESTAMP_URL` (defaults to Microsoft ACS for Trusted Signing
or DigiCert for PFX/Store).

When running the compiled executables, place `.env` in the working directory or
alongside the `.exe` files. On Windows hosts enforcing Smart App Control / WDAC,
locally compiled unsigned `.exe` binaries (and unsigned native extensions such
as `arro3`) may be blocked with `WinError 4551` until code-signed with a publicly
trusted certificate or permitted by host policy.
