# Agent_BRON: passive web security scanner

A web application for passive domain security analysis, vulnerability assessment, and compliance mapping.

> **About the name.** Despite "Agent" in the repo name, this is a fixed four-stage pipeline (recon → CVE lookup → threat-graph mapping → compliance scoring), not an LLM agent. No language model makes decisions anywhere in it.

## What it Does

This tool performs a passive scan on any target domain to look up:
1. **Vulnerabilities**: Queries the NVD API to find CVEs that affect the *detected version* of the domain's server software and libraries.
2. **Compliance Alignments**: Maps the vulnerabilities to standard security frameworks like NIST SP 800-53, CIS Controls, and OWASP Top 10.

### How CVEs are matched

Recon reads technologies and, where the site exposes one, their version (for example `Server: nginx/1.20.1`). The lookup in [`agent/cpe.py`](backend/agent/cpe.py) and [`agent/vuln_assessment.py`](backend/agent/vuln_assessment.py) then works like this:

| Recon found | NVD query | Kept CVEs | Shown as |
|---|---|---|---|
| product **and** version | `cpeName=cpe:2.3:a:<vendor>:<product>:<version>` (falls back to `virtualMatchString` if NVD rejects the CPE) | only those whose CPE match criteria, re-checked locally including version ranges, cover that version | **version match** |
| product only | `virtualMatchString=cpe:2.3:a:<vendor>:<product>` | top 10 by CVSS | **possible** |

Earlier versions used `keywordSearch` on the product name and kept the first five hits, which returned CVEs for unrelated versions.

### Safety defaults

* **TLS is verified.** If a site's certificate fails verification, the scan retries without verification so it can still fingerprint the site, and reports `tls_verification_failed` as a finding.
* **Internal targets are refused.** Loopback, private, link-local and cloud-metadata addresses (e.g. `169.254.169.254`) are blocked to prevent SSRF. Set `ALLOW_PRIVATE_TARGETS=1` to scan internal hosts you own. Redirects after the first request are not re-checked.
* **The server binds to `127.0.0.1` with Flask's debugger off.** Use `BRON_HOST` / `FLASK_DEBUG=1` to change that locally.

## Credits: what is and isn't this project's code

* [`bron-source/`](bron-source) is a vendored copy of **[BRON](https://github.com/ALFA-group/BRON)** by the ALFA group at MIT CSAIL (MIT licence, see [`bron-source/LICENSE`](bron-source/LICENSE)). It builds the graph that links ATT&CK, CAPEC, CWE, CVE, D3FEND and Engage data. This project queries that graph; it did not write it.
* [`backend/`](backend) (Flask API, recon and technology classifier, version-aware NVD lookup, Metasploit enrichment, BRON mapping, compliance scoring) and [`frontend/`](frontend) are this project's own code.

---

## File Structure

### Backend Files (`backend/`)
* **[app.py](backend/app.py)**: The main Flask server. It exposes the API endpoints (`/api/analyze` and `/api/health`) and serves the frontend webpage.
* **[agent/recon.py](backend/agent/recon.py)**: Resolves the domain IP address and fingerprints server technologies (like Nginx, Apache, PHP) by scanning response headers and HTML patterns.
* **[agent/cpe.py](backend/agent/cpe.py)**: Builds CPE names and checks whether a CVE's match criteria (including version ranges) cover a detected version.
* **[agent/vuln_assessment.py](backend/agent/vuln_assessment.py)**: Takes the detected technologies and queries the NVD API (concurrently, up to 5 at a time) for CVEs affecting their versions, then adds Metasploit exploit availability.
* **[agent/tech_classifier.py](backend/agent/tech_classifier.py)**: LightGBM classifier that backs up signature matching; trains itself on first run and saves `tech_model.joblib` (not committed).
* **[agent/bron_mapper.py](backend/agent/bron_mapper.py)**: Maps vulnerabilities (CVEs) to CWEs, CAPECs, and ATT&CK techniques by querying the BRON ArangoDB instance (or uses fallback mappings if offline).
* **[agent/compliance.py](backend/agent/compliance.py)**: Matches vulnerabilities and attack techniques against compliance standards (NIST SP 800-53, CIS Controls, and OWASP Top 10) to calculate compliance scores.

### Frontend Files (`frontend/`)
* **[index.html](frontend/index.html)**: The simple search page structure.
* **[app.js](frontend/app.js)**: Simple JavaScript code that calls the backend API and prints the results in the browser tables.
* **[styles.css](frontend/styles.css)**: Custom basic dark-mode layout.

---

## How to Run

These instructions use Windows PowerShell and assume commands are run from the project root (the folder containing `README.md`).

### 1. Configure the backend

Create the environment files only if they do not already exist. This avoids overwriting local credentials:
```powershell
if (-not (Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }
if (-not (Test-Path bron-source/.env)) { Copy-Item bron-source/.env.example bron-source/.env }
```

Open `backend/.env` and set your own `APP_USERNAME`, `APP_PASSWORD`, and `FLASK_SECRET_KEY`. These are for signing into the web app. Set `MSF_RPC_PASS` to the same strong, unique value in both `.env` files. Do not reuse your app password or commit either `.env` file. `NVD_API_KEY` is optional; without it, NVD lookups use the public unauthenticated rate limit.

### 2. Start Metasploit RPC (optional enrichment)

Docker Desktop must be running. From the project root, start the local RPC service:
```powershell
docker compose -f bron-source/docker-compose.yml up -d --force-recreate msfrpc
docker compose -f bron-source/docker-compose.yml ps
docker logs msfrpc
```
Wait for `MSGRPC starting` in the logs. The RPC port is published on `127.0.0.1` only and uses no TLS; do not change it to a public interface. If this service is unavailable, the rest of the app can still run without Metasploit exploit enrichment.

### 3. Install and launch the app

If the backend virtual environment does not exist yet, create it and install dependencies:
```powershell
py -3.12 -m venv backend/.venv
./backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
```
Start Flask from the project root:
```powershell
./backend/.venv/Scripts/python.exe ./backend/app.py
```
Open **[http://127.0.0.1:5050/](http://127.0.0.1:5050/)** and sign in with `APP_USERNAME` and `APP_PASSWORD` from `backend/.env`. Keep the terminal running while you use the app.

This is a local development server, not a public deployment. Other people cannot use your `127.0.0.1` link. The app currently has one configured login shared by anyone you give it to; public/team use requires secure hosting and production hardening, and individual accounts require multi-user authentication.

---

## Tests

```powershell
./backend/.venv/Scripts/python.exe -m pip install pytest
./backend/.venv/Scripts/python.exe -m pytest ./backend/tests -q
```

The tests in `backend/tests/` run offline: NVD and HTTP calls are mocked. They cover CPE building, version-range matching, the cpeName → virtualMatchString fallback, the SSRF guard and the TLS fallback. `agent/test_recon_ensemble.py` is a separate script that scans live sites.

## Troubleshooting

* `KeyError: 'MSF_RPC_PASS'` → check that both `.env` files exist, contain the same `MSF_RPC_PASS`, and restart Flask after editing `backend/.env`.
* `MsfRPC: Authentication failed` → password in `backend/.env` doesn't match `bron-source/.env`.
* First scan takes longer than usual because it compiles a cached index map of all Metasploit exploit modules for fast subsequent lookups.

---

## Login Screen

Sign-in is verified by Flask using `APP_USERNAME` and `APP_PASSWORD` from `backend/.env`; analysis APIs require the resulting session. The app still has no login rate limiting or production deployment hardening, so keep it on localhost and do not expose it directly to the internet.
