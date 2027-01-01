# Deploying to Fly.io (Production Runbook)

This guide deploys **Trust Me** as a single always-on container serving the React SPA, FastAPI backend, in-process daily `ArenaScheduler`, and SQLite WAL database on a persistent Fly Volume.

## Architecture & Cost Snapshot

| Resource | Spec | Est. Gross / mo | Notes |
| :--- | :--- | ---: | :--- |
| Compute VM | `1 × shared-cpu-1x` (`512mb` RAM, `fra`) | ~$3.19 | Always-on (`auto_stop_machines = "off"`) so scheduled daily tournaments run reliably |
| Persistent Volume | `3gb` ext4 mounted at `/data` | ~$0.45 | Automatic daily snapshots retained for **5 days** (`snapshot_retention = 5`) |
| Shared IPv4 + IPv6 | Included | $0.00 | **Do not** allocate a dedicated IPv4 (`$2/mo`) |
| Outbound Bandwidth | First 100 GB free in EU | ~$0.00 | Hashed `/assets/*` cached `immutable` for 1 year; hero WebP ~59 KB total |
| **Total** | | **~$3.64–$4.25/mo** | Typically covered by Fly.io's $5/mo personal org invoice allowance (if eligible) |

> [!IMPORTANT]
> **Single-Machine Invariant (`--ha=false`)**: SQLite on a mounted volume and the in-process `ArenaScheduler` require **strictly 1 machine and 1 Uvicorn worker**. Fly.io defaults to spawning 2 machines for high availability unless you pass `--ha=false` on the initial deploy.

---

## 1. Prerequisites

1. Create a Fly.io account and complete payment verification (required by Fly.io to deploy apps).
2. Install `flyctl`:
   - **Windows (PowerShell)**:
     ```powershell
     pwsh -Command "iwr https://fly.io/install.ps1 -useb | iex"
     ```
   - **macOS / Linux**:
     ```bash
     curl -L https://fly.io/install.sh | sh
     ```
3. Authenticate:
   ```bash
   fly auth login
   ```

---

## 2. First-Time App Setup

1. Pick a globally unique Fly app name and update `app = "..."` at the top of [fly.toml](../fly.toml) (for example `trust-me-arena-prod`).
   - Region defaults to `fra` (Frankfurt, Fly.io's permanent EU core hub; `mad`/`ams` were retired/consolidated). Change `primary_region` to `lhr` (London) only if preferred.
2. Create the Fly app without deploying yet:
   ```bash
   fly apps create <your-app-name>
   ```
3. Create the `3gb` persistent volume in your chosen region (matches `[mounts]` in `fly.toml`):
   ```bash
   fly volumes create arena_data --region fra --size 3 --snapshot-retention 5
   ```
4. Allocate a free **shared** IPv4 + dedicated IPv6 (avoid `fly ips allocate-v4` without `--shared`, which bills $2/mo):
   ```bash
   fly ips allocate-v4 --shared
   fly ips allocate-v6
   ```

---

## 3. Configure Production Secrets

Never commit secrets to `fly.toml` or Git. Inject them via `fly secrets set`:

```bash
fly secrets set \
  GEMINI_API_KEY="<your-gemini-api-key>" \
  ARENA_DEV_USERNAME="admin" \
  ARENA_DEV_PASSWORD="<strong-random-password-min-12-chars>"
```

- `ARENA_DEV_USERNAME` / `ARENA_DEV_PASSWORD` unlocks the **DEV** scheduler control modal in the UI (pause, resume, manual match trigger).
- To switch LLM providers later (for example to an OpenAI-compatible endpoint) without rebuilding:
  ```bash
  fly secrets set \
    LLM_PROVIDER="openai_compatible" \
    LLM_BASE_URL="https://api.openai.com/v1" \
    LLM_MODEL="gpt-4o-mini" \
    LLM_API_KEY="<your-provider-api-key>"
  ```

---

## 4. Deploy (Strictly Single Machine)

Run the first deployment with **`--ha=false`** so Fly.io creates exactly **1** machine:

```bash
fly deploy --ha=false
```

Confirm strictly 1 machine is running and attached to `arena_data`:

```bash
fly status
fly volumes list
```

---

## 5. Verify Production Health & Logs

1. Check the JSON health endpoint:
   ```bash
   curl -i https://<your-app-name>.fly.dev/api/health
   ```
   Verify:
   - HTTP `200` with `{"status":"ok"}` (check `GET /api/arena/info` to inspect `scoring_mode`, `llm_provider`/`llm_model`, and live `scheduler` status).
   - Security headers present: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`, `Content-Security-Policy`, and `Strict-Transport-Security: max-age=31536000; includeSubDomains`.
2. Confirm API docs are hidden in production (`ARENA_ENABLE_DOCS=false`) using `GET` (`-i`, not `-I` which sends `HEAD`):
   ```bash
   curl -i https://<your-app-name>.fly.dev/docs
   curl -i https://<your-app-name>.fly.dev/openapi.json
   ```
   Both must return HTTP `404`.
3. Tail structured tournament lifecycle & token-usage logs:
   ```bash
   fly logs
   ```
   Look for `event=tournament_start`, `event=tournament_complete` (with `duration_sec`, `winner`, `input_tokens`, `cached_tokens`, `output_tokens`), and `event=scheduler_auto_paused` if the daily cap or quota is hit.
4. Open `https://<your-app-name>.fly.dev` in your browser, log in with your developer account, and optionally trigger one live tournament from the **DEV** modal to verify end-to-end Gemini execution and persistence.

---

## 6. Custom Domain & Automatic TLS (Optional)

1. Register your domain with Fly:
   ```bash
   fly certs add arena.yourdomain.com
   ```
2. Add the `CNAME` (or `A`/`AAAA`) DNS record shown by `fly certs show arena.yourdomain.com`. Fly provisions and renews Let's Encrypt TLS certificates automatically.

---

## 7. Backups & Optional Continuous Off-Box Replication (Litestream + R2)

### Default (Zero Extra Setup): Fly.io Daily Volume Snapshots
`fly.toml` enables `snapshot_retention = 5` (5 days of automatic daily block-level snapshots). Inspect or restore snapshots anytime:

```bash
fly volumes snapshots list <volume-id>
# To restore into a new volume:
fly volumes create arena_data --region fra --size 3 --snapshot-id <snapshot-id>
```

### Optional Upgrade: Continuous 10-Second WAL Streaming via Litestream + Cloudflare R2
The container already bundles Litestream (`deploy/entrypoint.sh` + `deploy/litestream.yml`). It stays dormant until `LITESTREAM_REPLICA_URL` is set.

1. Create a private Cloudflare R2 bucket (10 GB/mo free tier, zero egress fees) and an R2 S3 API token with read/write access to that bucket.
2. Set the three Fly secrets (triggers automatic restart with continuous WAL replication + auto-restore on empty-volume boots):
   ```bash
   fly secrets set \
     LITESTREAM_REPLICA_URL="s3://<bucket>.<account-id>.r2.cloudflarestorage.com/arena.db" \
     LITESTREAM_ACCESS_KEY_ID="<r2-access-key-id>" \
     LITESTREAM_SECRET_ACCESS_KEY="<r2-secret-access-key>"
   ```
3. Confirm in `fly logs` that `[entrypoint] LITESTREAM_REPLICA_URL is set; restoring if missing and starting WAL replication for /data/arena.db` appears cleanly.

---

## 8. Portability: Running the Same Container Anywhere

Because the entire app is packaged in a standard multi-stage [Dockerfile](../Dockerfile), you can test locally or migrate to Railway, Hetzner, or any container host without code changes:

```bash
docker build -t agentic-society-arena .
docker run --rm -p 8000:8000 \
  -v arena_local_data:/data \
  -e ARENA_MODE=mock \
  -e ARENA_ENABLE_DOCS=false \
  -e ARENA_COOKIE_SECURE=false \
  agentic-society-arena
```
