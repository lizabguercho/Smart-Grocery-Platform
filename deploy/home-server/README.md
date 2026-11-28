# Home server (the Windows PC that runs Ezri)

Runs the Smart Grocery Platform next to Ezri on the same always-on Windows PC: a PostgreSQL database, the
chat service and the web app, refreshed with new supermarket prices every morning. Used from your phone and
laptop over Tailscale, like Ezri.

```
Phone ───┐                                       Windows PC (desktop-3bmj078), Docker Desktop
Laptop ──┼── Tailscale ──→ https://<pc>.<tailnet>.ts.net        → Ezri          (127.0.0.1:8000)
         │                 https://<pc>.<tailnet>.ts.net:8443   → Ezri monitor  (127.0.0.1:8100)
         │                 https://<pc>.<tailnet>.ts.net:8444   → Smart Grocery (127.0.0.1:8200)
         │                                                          ├─ app: web app + chat service
         │                                                          ├─ db: PostgreSQL (never published)
         │                                                          └─ etl: daily price refresh
GitHub ── CI publishes ghcr.io/lizabguercho/smart-grocery-platform ──→ the PC installs it within 15 minutes
```

The two apps share nothing but Docker: separate compose projects (`jobsearch`, `grocery`), networks, volumes
and scheduled tasks. Memory ceilings in `.env` keep the grocery platform from slowing Ezri down.

Prerequisites, already done for Ezri (its `deploy/home-server/README.md`, steps 1–3): Docker Desktop
starting at sign-in, automatic sign-in, no sleep, Tailscale with HTTPS certificates.
Run every command below in **PowerShell**.

## 1. Get the files (2 min)

```powershell
git clone https://github.com/lizabguercho/Smart-Grocery-Platform.git C:\SmartGrocery\app
cd C:\SmartGrocery\app\deploy\home-server
```

## 2. Settings (3 min)

```powershell
Copy-Item .env.example .env
notepad .env
```
Fill `POSTGRES_PASSWORD` and `GROCERY_READER_PASSWORD` (two different random strings; `.env.example` shows a
one-liner that makes one) and `OPENAI_API_KEY`. Keep `PORT=8200`.

**The image must be readable by the PC.** CI publishes it to the repository owner's packages. Either the owner
makes the package public once (github.com → the owner's profile → *Packages* → `smart-grocery-platform` →
*Package settings* → *Change visibility* → Public), or the PC signs in:
`docker login ghcr.io -u <github user>` with a token that has `read:packages`.

## 3. Start (3 min, first download)

```powershell
docker compose up -d
```
`db` starts, `migrate` creates the schema and the read-only role the app uses, then `app` starts.

✅ Check: `curl.exe http://127.0.0.1:8200/health` returns `"status":"ok"`.

## 4. Load the prices

A quick test first (a few files per chain, a few minutes), then everything (about an hour):
```powershell
powershell -ExecutionPolicy Bypass -File .\refresh-data.ps1 -Sample
powershell -ExecutionPolicy Bypass -File .\refresh-data.ps1
```
History in `refresh.log`. A chain whose site doesn't answer is skipped and logged, and the others still load.

## 5. Publish it to your devices (1 min)

```powershell
tailscale serve --bg --https=8444 8200
tailscale serve status
```
Open `https://<pc-name>.<tailnet>.ts.net:8444` on any of your Tailscale devices. **Install it as an app**:
Chrome ⋮ → *Install app* (Android), Safari → Share → *Add to Home Screen* (iPhone).
Ezri keeps its own addresses (443 and 8443): this changes nothing for it.

## 6. Updates, daily prices, backups (1 min)

```powershell
powershell -ExecutionPolicy Bypass -File .\install-tasks.ps1
```
| Task | When | What |
|---|---|---|
| `SmartGrocery-Update` | sign-in + every 15 min | installs each image CI publishes; puts the previous one back if `/health` fails (`update.log`) |
| `SmartGrocery-Refresh` | 05:00 daily | downloads and loads the chains' overnight files, rebuilds the comparison (`refresh.log`) |
| `SmartGrocery-Backup` | 03:30 daily | `pg_dump` to `OneDrive\SmartGrocery-backups`, the 14 newest kept (`backup.log`) |

Restoring a backup: see the top of `backup.ps1`.

## 7. Watch it: the Admin page

`https://<pc-name>.<tailnet>.ts.net:8444/#/admin` (the **Admin** tab):
- **Data refresh, live**: which step and batch it is on (e.g. *Step 2 of 7: shufersal / prices full, batch 12
  of 42*), % done, time left (from this step's speed and how long the next steps took last time), and two
  curves: rows processed by this run, and records in the price history after each batch (it only grows
  when a price changes or a product appears in a store). It refreshes every 5 s
  while a refresh runs.
- **Steps and batch log**: files, batches, rows and time per step; every batch with its rows, the files it
  covered and, if it failed, the error. The other batches still load when one fails.
- **What's in the database**: per chain, stores, products, current prices (one per product and store) and
  price changes recorded (all, and the last 7 days), with the comparable products. Updated once a minute.
- **Database**: size on disk, rows, uptime, connections, cache hit rate, longest running query, and every
  table's rows, size, inserts and updates.
- **Past refreshes**: click one to see it in detail.

It's read-only (the app's read-only database role, with PostgreSQL's built-in `pg_monitor` for statistics).
The full text log of each refresh is still in `refresh.log`, and the app's in `docker compose logs app`.

---

## Everyday use

| You want to… | Do |
|---|---|
| Use it | `https://<pc-name>.<tailnet>.ts.net:8444` |
| Load prices now | `powershell -ExecutionPolicy Bypass -File .\refresh-data.ps1` |
| Load names and sizes from Open Food Facts (about 2 min, re-run monthly) | `docker compose --profile tools run --rm --entrypoint python etl -m src.database_loader.open_food_facts` |
| Load product categories from `product_classification.csv` (next to `compose.yaml`) | `docker compose --profile tools run --rm -v "${PWD}\product_classification.csv:/tmp/product_classification.csv:ro" --entrypoint python etl -m src.database_loader.categories /tmp/product_classification.csv` |
| Train the category model (once, then only when labels change; each refresh reuses it). First `git pull` in `C:\SmartGrocery\app`: `update.ps1` updates the image, not `compose.yaml`, and without the `models` volume the model would vanish with the container. Then run `predict` to check it was kept | `docker compose --profile tools run --rm --entrypoint python etl -m src.database_loader.classify train --version 1.0.0` |
| Classify new comparable products now (the refresh does it after each load) | `docker compose --profile tools run --rm --entrypoint python etl -m src.database_loader.classify predict` |
| Follow a refresh | the **Admin** tab, or `Get-Content refresh.log -Wait -Tail 20` |
| Logs | `docker compose logs -f app` |
| Query the database | `docker compose exec db psql -U grocery -d grocery` |
| Restart / stop / start | `docker compose restart app` / `docker compose down` / `docker compose up -d` |
| Change a setting | edit `.env`, then `docker compose up -d` |
| Run a given version | `IMAGE_TAG=sha-abc1234` in `.env`, then `docker compose up -d` (back: `IMAGE_TAG=latest`) |

**From the Mac** (analysis, notebooks): the database isn't published, on purpose. Open a tunnel when you need
it, e.g. `ssh -L 5433:localhost:5433 <pc>` after adding `ports: ["127.0.0.1:5433:5432"]` to `db`, or run your
query through `docker compose exec db psql` on the PC.

## Troubleshooting

- **`migrate` exited with an error** → `docker compose logs migrate`. The app waits for it, so it stays down.
- **`/health` doesn't answer** → `docker compose logs --tail 100 app`. A wrong `GROCERY_READER_PASSWORD` shows as
  `PoolTimeout`: the password in `.env` must match the one the role was created with (changing it in `.env`
  and running `docker compose up -d` updates the role).
- **`docker compose pull` says denied** → the package is private: step 2.
- **The page opens but shows "No prices loaded yet"** → step 4.
