# Deploying to the L480

How jongstocken runs on Cole's home server (`ssh homelab`, Ubuntu, Docker). It is reachable only at **https://jongstocken.com**, through the server's existing Cloudflare Tunnel, behind Cloudflare Access for the three players.

```
phone ──https──▶ Cloudflare Access (login, 3 emails) ──▶ Tunnel ──▶ cloudflared (systemd on the L480)
                                                                      │
                                                    http://127.0.0.1:8000 ──▶ api ──▶ db (no host port)
                                                                              worker ─┘
```

- **Access** decides who gets in and signs a token (JWT) for every request. The api checks that token (`CF_ACCESS_TEAM_DOMAIN`, `CF_ACCESS_AUD`) and takes the player's email from it, so a request that didn't come through Access can't play, even with a forged email header. In prod the api and worker refuse to start without these settings.
- **Ports:** the api binds to 127.0.0.1:8000 only. The db publishes no port (the server's own Postgres already uses 5432). `docker-compose.prod.yml` sets this; the server's `.env` makes Compose use it automatically.
- **cloudflared** is the server's existing systemd service, using `/etc/cloudflared/config.yml` (it already serves coledigregorio.com). Don't edit `~/.cloudflared/config.yml`; the service doesn't read it.

Do the steps in order. **Access comes before DNS**, so the site is never reachable without a login, even for a minute.

## 1. Buy the domain (Cloudflare Registrar)

Buying through Cloudflare puts the domain straight onto Cloudflare DNS, which the tunnel and Access need. Use the same Cloudflare account that owns coledigregorio.com.

1. https://dash.cloudflare.com → **Domain Registration → Register Domains**.
2. Search `jongstocken.com` → **Purchase**. Cloudflare sells at cost (about $10–11 a year for .com). Fill in the registrant contact (WHOIS privacy is on by default) and pay.
3. Leave **Auto-renew** on.
4. After a few minutes, `jongstocken.com` appears under **Websites**, status Active. Don't add any DNS records yet.

## 2. Cloudflare Access

As set up on 2026-12-03 (through the `cf` CLI): team `jongstocken`, app `jongstocken` (AUD tag in the server `.env`, 1-month sessions), reusable policy `jongstocken players`, One-time PIN login only. To add a player: Zero Trust → Access → Policies → `jongstocken players` → add the email, and set their `PLAYER_EMAIL_*` in the server `.env`, then `docker compose up -d`.


1. Go to https://one.dash.cloudflare.com (Zero Trust). If you've never opened it, pick a **team name** (e.g. `jongstocken`) and the **Free** plan (up to 50 users; it may ask for a card but charges nothing). Your team domain is `<team>.cloudflareaccess.com` (**Settings → Custom Pages**, or **Settings → General**).
2. **Settings → Authentication → Login methods**: make sure **One-time PIN** is there (Access emails a code). "Cloudflare dashboard SSO" alone isn't enough: it only admits members of your Cloudflare account. Then in the app (below), allow only One-time PIN.
3. **Access → Applications → Add an application → Self-hosted**, destination type **Public DNS** (not Private destinations, which would need the WARP app on every phone):
   - Application name: `jongstocken`
   - Session duration: `1 month` (the longest Access allows; a code about once a month per device)
   - Public hostname: domain `jongstocken.com`, no subdomain and no path. This covers every page, `/docs` included.
4. **Add a policy**: name `players`, action **Allow**, rule **Include → Emails**: Cole's, Jon's and Aditya's emails (the same ones as `PLAYER_EMAIL_*` in the server's `.env`). Save the application.
5. Open the application again and copy its **Application Audience (AUD) Tag** (on its Overview / Basic information). You'll need it, plus the team domain, in step 3.

## 3. The server

### Get the code (read-only deploy key, once)

The repo is private, so the server gets its own key that can only read this repo:

```bash
ssh homelab
ssh-keygen -t ed25519 -N "" -C "homelab jongstocken deploy" -f ~/.ssh/jongstocken_deploy
cat ~/.ssh/jongstocken_deploy.pub
```

On GitHub: repo **Settings → Deploy keys → Add deploy key**, paste the key, leave **Allow write access** off. (Or from your Mac: `gh repo deploy-key add key.pub --title homelab`.)

```bash
cat >> ~/.ssh/config <<'EOF'
Host github-jongstocken
  HostName github.com
  User git
  IdentityFile ~/.ssh/jongstocken_deploy
  IdentitiesOnly yes
EOF
cd ~/docker
git clone github-jongstocken:ColeDiGregorio/jongstocken.git
cd jongstocken
```

### Server .env

```bash
cp .env.example .env
chmod 600 .env
openssl rand -hex 24      # use as POSTGRES_PASSWORD
nano .env
```

Set these (everything else can keep its example value):

| Variable | Value |
| --- | --- |
| `POSTGRES_PASSWORD` | the random value above |
| `TIINGO_API_KEY` | Cole's key |
| `PRICE_PROVIDER` | `tiingo` |
| `ENV` | `prod` |
| `DEV_USER_EMAIL` | empty (ignored in prod) |
| `PLAYER_EMAIL_COLE` / `_JON` / `_ADITYA` | the three real emails, the same as the Access policy |
| `CF_ACCESS_TEAM_DOMAIN` | `<team>.cloudflareaccess.com` |
| `CF_ACCESS_AUD` | the AUD tag from step 2 |
| `COMPOSE_FILE` | `docker-compose.yml:docker-compose.prod.yml` |
| `CF_ACCESS_UPLOAD_AUD`, `KALSHI_UPLOAD_CLIENT_JON` | set in step 8, empty for now |
| `BACKUP_RCLONE_REMOTE` | set in step 6, empty for now |
| `FINNHUB_API_KEY` | Cole's Finnhub key (optional: without it the site runs and only the Research tabs say they're off) |

To add or change the Finnhub key on a running server: `nano .env`, set `FINNHUB_API_KEY=...`, then `docker compose up -d --build`. Check with `docker compose logs api | grep -i finnhub`: no "FINNHUB_API_KEY is not set" warning means it's on.

### Start it

```bash
docker compose up -d --build
docker compose ps                         # db + api healthy, worker up
docker compose logs api | head -20        # no "refusing to start"
curl -s http://127.0.0.1:8000/health      # {"status":"ok","database":"ok"}
```

If the api keeps restarting, `docker compose logs api` names each missing setting.

## 4. Point the tunnel at the api

```bash
sudo cp /etc/cloudflared/config.yml /etc/cloudflared/config.yml.bak
sudo nano /etc/cloudflared/config.yml
```

Add the jongstocken rule **above** the final `http_status:404` line:

```yaml
ingress:
  - hostname: coledigregorio.com
    service: http://127.0.0.1:8080
  - hostname: jongstocken.com
    service: http://127.0.0.1:8000
  - service: http_status:404
```

```bash
sudo cloudflared tunnel --config /etc/cloudflared/config.yml ingress validate
sudo cloudflared tunnel --config /etc/cloudflared/config.yml ingress rule https://jongstocken.com/health
#   → should match rule 1 (http://127.0.0.1:8000)
sudo systemctl restart cloudflared        # coledigregorio.com drops for a few seconds
systemctl status cloudflared --no-pager
sudo grep '^tunnel:' /etc/cloudflared/config.yml   # the tunnel ID, for the DNS record
```

Then add the DNS record in the Cloudflare dashboard: **jongstocken.com → DNS → Records → Add record**:

- Type `CNAME`, Name `@`, Target `<tunnel ID>.cfargotunnel.com`, **Proxied** (orange cloud) on.

(`cloudflared tunnel route dns` can file the record under coledigregorio.com instead, because the login cert is tied to that zone, so use the dashboard.)

## 5. Check it (phase 9 "done when")

1. **Strangers are blocked.** From your Mac with no Access session (a private window, or the script):
   ```bash
   deploy/check_access.sh jongstocken.com     # every path "ok", none "EXPOSED"
   ```
   In a browser, try to sign in with an email that isn't on the list: Access refuses it.
2. **Each player on their phone** (cellular is fine): open https://jongstocken.com/health → Access login → email → code → `{"status":"ok","database":"ok"}`. Then https://jongstocken.com/docs → **GET /api/v1/participants → Try it out → Execute** → 200 with the three players.
3. **The api refuses requests that skip Access.** On the server:
   ```bash
   curl -s -H "Cf-Access-Authenticated-User-Email: <cole's email>" http://127.0.0.1:8000/api/v1/participants
   #   → {"code":"not_signed_in",...}: a forged header without a signed token is refused
   ```
   From another machine on the LAN or Tailscale, `curl http://<server IP>:8000/health` must fail to connect.

## 6. Backups

`deploy/backup.sh` dumps the database into `~/jongstocken-backups` (custom format, 14 days kept) and, if `BACKUP_RCLONE_REMOTE` is set, copies the folder off the machine with rclone. Picks, rollovers and participants exist nowhere else.

```bash
sudo apt install rclone
rclone config            # n → name "gdrive" → Google Drive; scope drive.file; "Use web browser" n → run the printed
                         # `rclone authorize` on your Mac and paste the token back; "Shared Drive" n (with drive.file,
                         # y fails with a 403 "insufficient scopes"; the remote is still saved)
# in .env: BACKUP_RCLONE_REMOTE=gdrive:jongstocken-backups
deploy/backup.sh         # "wrote ...dump" and "copied to gdrive:jongstocken-backups"

sudo cp deploy/systemd/jongstocken-backup.* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now jongstocken-backup.timer
systemctl list-timers jongstocken-backup.timer --no-pager     # next run 08:00 UTC
journalctl -u jongstocken-backup --no-pager | tail            # after a run
```

Once the external SSD works, point `BACKUP_DIR` in `.env` at it.

**Restore** (into a fresh database first, to check it):

```bash
docker compose exec -T db createdb -U jongstocken restore_check
docker compose exec -T db pg_restore -U jongstocken -d restore_check --no-owner < ~/jongstocken-backups/jongstocken-<stamp>.dump
docker compose exec -T db psql -U jongstocken -d restore_check -c "select count(*) from picks"
# To replace the live database: docker compose stop api worker, restore with
# `pg_restore --clean --if-exists -d jongstocken`, then docker compose up -d.
```

## 7. Go live

Pick the first week, then:

```bash
docker compose exec worker python -m app.cli open-first-week YYYY-MM-DD
```

## 8. Kalshi uploads (K4)

Jon's trader sends its paper bets to one address, `/api/v1/kalshi/uploads`, with a Cloudflare service token. Until this is set up, uploads answer 503 and the rest of the site is unaffected. Click-by-click steps: [KALSHI_FOR_COLE.md](KALSHI_FOR_COLE.md), steps 3 to 9.

As set up on 2026-12-28 (through the `cf` CLI): token `kalshi-upload-jon` (expires 2027-12-29), application `jongstocken kalshi upload`, reusable policy `kalshi upload: Jon token`, and both settings in the server `.env`.

1. **Token.** Zero Trust → Access controls → Service credentials → Service Tokens → create `kalshi-upload-jon`. Save the Client ID and Client Secret in a password manager (the secret is shown once), and turn on the notification for an expiring service token.
2. **A second application**, never the existing `jongstocken` one: self-hosted, name `jongstocken kalshi upload`, domain `jongstocken.com`, path `api/v1/kalshi/uploads`. One policy: action **Service Auth**, Include → Service Token → `kalshi-upload-jon`. Copy its own AUD tag.
3. **Server `.env`:**

   | Variable | Value |
   | --- | --- |
   | `CF_ACCESS_UPLOAD_AUD` | the new application's AUD tag (not `CF_ACCESS_AUD`) |
   | `KALSHI_UPLOAD_CLIENT_JON` | the token's Client ID, never the secret |

4. **Back up and deploy.** `deploy/backup.sh` on the server, then `deploy/release.sh` on the Mac. If it says the server already runs main, `docker compose up -d` on the server loads the new settings. In `docker compose logs api --since 10m`, there should be no "Kalshi uploads are off" line and no warning about `CF_ACCESS_UPLOAD_AUD`.
5. **Strangers are refused.** `deploy/check_access.sh jongstocken.com`: every line `ok`. The upload line should now say **403**. A 302 to the login means the new application isn't covering that path, so recheck step 2.
6. **The token works.** `deploy/check_upload.sh jongstocken.com` on the Mac asks for the ID and secret and sends an empty list, which saves nothing. `ok` means the whole path works. `invalid_upload_token` means the wrong AUD tag in `.env`; `unknown_uploader` means the wrong Client ID.
7. **Give Jon the token** through a password manager share or in person. Never by GitHub, email or an AI chat.

**To stop uploads right away,** disable the token in Cloudflare. Don't remove migration 0009 from `main`: the api wouldn't start.

**To replace the token** (leaked or expired): create a new one, put it in the upload application's policy, set its Client ID in `.env`, run `docker compose up -d`, repeat 5 to 7, then delete the old one.

## Updating

**Always through `deploy/release.sh`, from the Mac** (Cole, 2026-12-04). Jon and Aditya have write access and GitHub's free plan can't protect `main` on a private repo, so anyone could push to it directly. The script deploys only commits that are the squash merge of a pull request merged by Cole:

```bash
git checkout main && git pull
deploy/release.sh --check     # lists what would go up; "NOT OK" for anything Cole didn't merge
deploy/release.sh             # the same check, then asks, then deploys exactly that commit
```

It refuses if any commit wasn't merged by Cole, or if main was rewritten. It moves the server to the checked commit (`git merge --ff-only <sha>`, not a plain `git pull`), runs `docker compose up -d --build` (migrations run on api start; the worker waits for the api) and waits for /health. Needs `gh` signed in on the Mac. If it refuses, look at the listed commits (`git show <sha>`) before doing anything else.

Afterwards, on the server:

```bash
ssh homelab
cd ~/docker/jongstocken
docker compose ps
docker compose logs api --since 10m | grep -i -E "warn|error"
```

Research checks: a "FINNHUB_API_KEY is not set" warning means Research is off. Repeated "live prices: socket failed" lines mean the server can't reach Finnhub's websocket (the stock pages then show the quote, without "Live"). Live prices hold one Finnhub connection per key: don't run a local copy with the server's key.
