# n8n local workflows (without Docker)

Install Node.js LTS, then open PowerShell:

```powershell
node --version
npm --version
npm install --global n8n
$env:N8N_HOST = 'localhost'
$env:N8N_PORT = '5678'
$env:N8N_PROTOCOL = 'http'
$env:N8N_SECURE_COOKIE = 'false'
$env:GENERIC_TIMEZONE = 'Africa/Tunis'
$env:CRISISLENS_API_URL = 'http://127.0.0.1:8000'
n8n start
```

Open `http://localhost:5678`, create the local owner account, and import the JSON exports from this directory using **Workflows → Import from File**. For every **Send Email** node, create/select an SMTP credential in n8n (SMTP host, port, username, password, and TLS settings), set a sender and recipient directly in the node, save, and activate each workflow. The local test values are `crisislens@local.test` and `alerts@local.test`; change them to your real addresses when using a real SMTP provider. The JSON exports intentionally do not contain SMTP passwords or credential IDs. They avoid `$env` expressions because n8n blocks environment-variable access in node expressions by default.

1. `crisislens_report_workflow.json`: `POST /webhook/crisislens`; extracts multipart image/audio uploads, forwards their base64 plus text to `POST http://127.0.0.1:8000/report_json` with a 20-minute timeout for local multi-agent inference, then routes urgent alerts.
2. `crisislens_sla_workflow.json`: scheduled every 5 minutes; manual trigger `POST /webhook/crisislens-sla`.
3. `crisislens_surge_workflow.json`: scheduled every 10 minutes; manual trigger `POST /webhook/crisislens-surge`.

In a local non-Docker n8n process, `127.0.0.1:8000` points to the CrisisLens API on the same computer. The workflow exports use the IPv4 loopback explicitly to avoid Windows resolving `localhost` to IPv6 (`::1`) when Uvicorn is listening on IPv4. Ensure the API is running before activating/testing the workflows. SMTP credentials are configured inside n8n and should not be committed to the project. To use the Streamlit dashboard without n8n, disable **Envoyer les signalements via n8n** in its sidebar.

## Test email locally with Mailpit (no real mailboxes)

Mailpit captures messages in a local inbox instead of delivering them externally. Install and start it in one PowerShell window:

```powershell
winget install --id axllent.mailpit --exact
mailpit
```

Open the captured inbox at `http://localhost:8025`. Mailpit's default local SMTP endpoint is `127.0.0.1:1025`, without TLS or authentication. In n8n, create an SMTP credential with host `127.0.0.1`, port `1025`, SSL/TLS disabled, and no username/password; select it on each **Send Email** node.

The workflow exports already use harmless test addresses (`crisislens@local.test` as From and `alerts@local.test` as To). They do not need to exist: Mailpit captures the messages locally. To show the captured inbox in the React application, set `MAILPIT_ENABLED=1` in the backend's local `.env` and restart FastAPI. For the Streamlit fallback, set `$env:MAILPIT_ENABLED = '1'` in its PowerShell session before starting it. The default Mailpit URL is `http://localhost:8025`.
