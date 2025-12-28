```md
# GitHub Issues Importer (CSV → GitHub Issues)

This project demonstrates how to bulk-create GitHub issues from a CSV file using the PyGithub library.

It includes:

- A minimal repo structure with two static HTML pages (`web/`)
- A sample CSV file (`issues.csv`) containing 10 example issues
- A Python script (`tools/bulk_import_issues.py`) that reads the CSV and creates GitHub issues
- Rate limit handling (primary and secondary limits) with retry/backoff
- Optional creation of missing labels and milestones

## Repository Structure
```

github-issues-importer/
web/
index.html
page2.html
tools/
bulk_import_issues.py
issues.csv
requirements.txt
.gitignore
README.md

````

## What was built (step-by-step)

### 1) Project scaffolding
- Created a new local folder `github-issues-importer/`
- Added two simple HTML pages:
  - `web/index.html`
  - `web/page2.html`
- Added a `tools/` folder to store automation scripts
- Added an initial `README.md`

### 2) Git initialization and first push
- Initialized a git repository (`git init`)
- Committed the initial HTML pages and README
- Added a GitHub remote and pushed `main` to GitHub

### 3) Python environment and dependencies (virtual environment)
- Verified Python was available on macOS (`python3 --version`)
- Created and activated a virtual environment:
  - `python3 -m venv .venv`
  - `source .venv/bin/activate`
- Installed PyGithub in the virtual environment:
  - `pip install PyGithub`
- Exported installed dependencies into `requirements.txt`:
  - `pip freeze > requirements.txt`

Why `requirements.txt` exists:
- It captures the exact dependency versions used in your environment (including transitive dependencies).
- This makes the project reproducible for other machines and future runs.
- Packages like `certifi`, `urllib3`, `requests`, etc. are installed because PyGithub depends on them through HTTP and crypto libraries.

### 4) Git ignore rules
- Added `.gitignore` to prevent committing:
  - `.venv/` (virtual environment)
  - `__pycache__/`, `*.pyc` (Python cache artifacts)
  - `.DS_Store` (macOS artifacts)

### 5) Sample CSV generation
- Added `issues.csv` containing 10 example issues to import.
- CSV columns:
  - `title`: issue title
  - `body`: issue body (supports Markdown)
  - `labels`: comma or semicolon separated label names
  - `milestone`: milestone title (example: `v0.1`, `v0.2`)

### 6) Bulk importer script
- Implemented `tools/bulk_import_issues.py` using PyGithub.
- Key behaviors:
  - Reads the CSV row by row.
  - Maps CSV columns to GitHub issue fields (title/body/labels/milestone).
  - Supports `--dry-run` to preview without creating issues.
  - Optionally creates missing labels and milestones.

### 7) Running the import
- Exported a GitHub token into the environment (`GITHUB_TOKEN`)
- Verified behavior with `--dry-run`
- Ran the real import with:
  - `--create-missing-labels`
  - `--create-missing-milestones`
- Confirmed 10 issues were created in GitHub.

## Requirements

- macOS (or any OS with Python support)
- Python 3.9+ recommended
- A GitHub Personal Access Token (PAT) with permission to create issues in the target repository

Dependencies:
- PyGithub (installed via `pip install PyGithub`)
- Transitive dependencies are captured in `requirements.txt`

## Setup and Usage

### 1) Clone the repository
```bash
git clone https://github.com/elmarrouni-ahmed/github-issues-importer.git
cd github-issues-importer
````

### 2) Create and activate a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3) Install dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 4) Create a GitHub Personal Access Token (PAT)

Create a token in GitHub settings and ensure it has permission to create issues in the target repo:

- Fine-grained token: repository access to the target repo + Issues read/write permission
- Classic token: repo scope is commonly used (especially for private repos)

Security note:

- Never commit tokens to git.
- Do not paste tokens into issues, PRs, or chat logs.
- If a token is exposed, revoke it immediately and generate a new one.

### 5) Export the token locally

```bash
export GITHUB_TOKEN="YOUR_TOKEN_HERE"
```

### 6) Run a dry run (no issue creation)

```bash
python tools/bulk_import_issues.py \
  --repo elmarrouni-ahmed/github-issues-importer \
  --csv issues.csv \
  --dry-run
```

### 7) Run the real import

```bash
python tools/bulk_import_issues.py \
  --repo elmarrouni-ahmed/github-issues-importer \
  --csv issues.csv \
  --create-missing-labels \
  --create-missing-milestones
```

Expected output includes `CREATED:` lines with URLs to the new issues.

## CSV Format

Header must include:

- `title`
- `body`
- `labels`
- `milestone`

Example row:

```csv
"Add retry/backoff for rate limits","Implement retry logic...","security,bug","v0.2"
```

Label parsing rules:

- Both comma and semicolon separators are supported.
- Whitespace is trimmed.
- Duplicate labels are removed.

## Script Options

```bash
python tools/bulk_import_issues.py --help
```

Common options:

- `--repo OWNER/REPO` (required)
- `--csv PATH` (required)
- `--dry-run` (preview only)
- `--create-missing-labels` (auto-create labels from CSV if missing)
- `--create-missing-milestones` (auto-create milestones from CSV if missing)
- `--write-delay N` (seconds between issue creations; default: 1.0)
- `--col-title / --col-body / --col-labels / --col-milestone` (override column names)

## Rate Limit Handling

The importer retries when GitHub responds with rate limit conditions:

- If GitHub provides `Retry-After`, it sleeps and retries.
- If primary rate limit headers indicate remaining requests are 0, it sleeps until reset.
- Otherwise it applies exponential backoff.

This makes bulk imports more reliable, especially for larger CSV files.

## Troubleshooting

### 1) `NotOpenSSLWarning` about LibreSSL

You may see a warning about `urllib3` and LibreSSL on macOS when using Apple’s system Python.
This warning does not always block execution, but if you want a clean setup:

- Install Python via Homebrew and recreate the virtual environment.

### 2) Authentication errors

If you get 401/403 errors:

- Confirm `GITHUB_TOKEN` is set in the current terminal session
- Confirm your token has permission for the target repo and Issues write access
- If the token was exposed, revoke it and generate a new one

### 3) Issues not appearing in GitHub

If the script crashes before printing `CREATED:` URLs, no issues will be created.
Re-run with `--dry-run` to validate parsing, then run the real import again.
