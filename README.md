# Cobalt Battle Online

Website of the Cobalt Battle Online Minecraft game server. It presents the game, explains how to join, and includes a store where players top up the in-game currency: they sign in with their server account, pick a pack, pay online, and the balance is credited to the game automatically.

Live: https://shop.nekrasovdev.space

> Not an official Minecraft product. Not approved by or associated with Mojang or Microsoft.

## Features

- Account registration on the site itself: the form creates the account on the auth server through its admin API and signs the player in.
- A small JSON endpoint, `POST /api/account/register`, that lets the game launcher create accounts through the same admin API. It can require a stateless, HMAC-signed proof of work (`ACCOUNT_REGISTER_POW_BITS`), so automated signups cost the sender CPU time while verification costs the server one hash.
- Server landing page: game modes and features, screenshots, one-click launcher download and a three-step join guide.
- Launcher download: the site reads the electron-updater manifests published next to the launcher builds (`latest.yml`, `latest-mac.yml`, `latest-linux.yml`, `latest-linux-arm64.yml`), picks the newest build for each platform and links straight to the installer. Patch releases reach installed launchers through auto-update, so the button points at the installer of the series base version (`X.Y.0`, derived from the file name in the manifest) when it exists on the CDN, and falls back to the newest build when it does not. The visitor's system is detected from the user agent on the server and refined in the browser through client hints, so the button already says "Download for Windows", "macOS" or "Linux". Manifests and base installer checks are cached for five minutes, and the last known builds are kept if the CDN is briefly unreachable.
- Sign-in with the same account the player uses in the launcher. Passwords are forwarded to the auth server and discarded, the session is a signed `httpOnly` cookie.
- Player profile at `/profile`: the current skin as a 3D model you can rotate by dragging, skin upload with a live preview and automatic classic or slim arm detection, reset, password change, in-game statistics from the game server, a link to the referral program and sign-out. See [Player profile](#player-profile).
- Server-side catalog: prices never come from the client.
- Hosted GoDonate checkout: the shop asks the provider for a payment page with the exact catalog price, redirects the buyer there, then credits the currency from a signature-verified, idempotent notification webhook. The provider-specific code lives in a single module, `shared/api/payments`.
- Payment result page that reads the payment ledger for the buyer's latest checkout, so returning from the payment page never shows a success message before the currency is actually credited.
- Currency is credited to the game server through a small authenticated HTTP contract.
- Referral program for content creators: a creator picks a code, shares `/r/<code>`, and earns a percentage of every payment made by the players they bring. Attribution, hold period, balance and payout requests are described in the [Referral program](#referral-program) section.
- Legal and compliance pages needed by payment providers: public offer, privacy policy, delivery terms, contacts and requisites.
- Responsive flat dark UI with a single accent colour, chamfered buttons, large in-game screenshots and Oswald plus Inter typography, built from a small set of shared primitives.
- Next.js image optimization and security headers.

## Tech stack

- Next.js 16 (App Router, Server Actions), React 19, TypeScript
- Tailwind CSS 4 with a small component layer (plain CSS in `src/app/styles/globals.css`)
- Zod for environment and input validation, jose for session tokens
- PostgreSQL through `pg`, used by the referral program and the payment ledger (the rest of the site is stateless)
- Docker, Docker Compose and a self-hosted GitHub Actions runner for deployment

## Architecture

The project follows [Feature-Sliced Design](https://feature-sliced.design). Next.js routes live in the root `app` directory and are thin re-exports of pages from `src/pages`. The root `pages` directory is an empty stub that stops Next.js from treating `src/pages` as the Pages Router.

| Layer | Slices |
| --- | --- |
| `app` | root layout, global styles, API route handlers |
| `pages` | home, shop, login, register, profile, partner, delivery, offer, privacy, contacts, payment-result, not-found |
| `widgets` | header, footer, hero, game-features, modes-preview, game-loop, feature-showcase, shops-preview, server-mods, join-guide, pack-showcase, how-it-works, faq, legal-document, partner-intro, partner-dashboard |
| `features` | sign-in, sign-up, change-skin, change-password, download-launcher, buy-currency, check-payment-status, confirm-payment, become-partner, request-payout, track-referral, process-payouts |
| `entities` | currency-pack, launcher, payment, session, partner, player |
| `shared` | config, lib, ui, assets, api clients (auth server, payments, game server, database) |

Imports only go downwards, slices expose a public API through `index.ts`, and server-only modules are guarded with `server-only`.

```text
app/                      Next.js routes (re-exports only)
pages/                    stub for the Next.js and FSD name clash
src/
  app/                    layout, styles, API routes
  pages/                  page compositions
  widgets/                self-contained UI blocks
  features/               user scenarios
  entities/               business entities
  shared/                 reusable code, configuration, API clients
```

## Payment flow

```mermaid
sequenceDiagram
    participant P as Player
    participant S as Shop
    participant D as Auth server
    participant R as GoDonate
    participant G as Game server
    P->>S: Sign in with nick and password
    S->>D: POST /authlib-injector/authserver/authenticate
    D-->>S: profile (uuid, name)
    S-->>P: signed session cookie
    P->>S: Buy a pack
    S->>R: Create a payment for the catalog product (order id carries the player and the pack)
    R-->>S: payment page address
    S-->>P: redirect to the GoDonate payment page
    R->>S: POST /api/payment/webhook (signed notification)
    S->>S: Verify the signature, then the amount and the pack against the catalog
    S->>G: POST /credits (Idempotency-Key = GoDonate payment id)
    S-->>R: 200 OK
```

The payment request names the GoDonate catalog product of the pack, and GoDonate takes the price from its own catalog. The order id of every checkout is `<nonce>_<pack>_<player uuid>` and is sent as the external order id, so the shop needs no table of pending orders. The webhook only trusts a notification that passes verification, and only a paid notification credits anything. The paid amount is checked against the shop's own catalog price before crediting.

The provider contract lives in `shared/api/payments/contract.ts`. A notification is accepted only when the HMAC-SHA256 of its raw body, sent in the `X-GoDonate-Signature` header, matches the webhook secret. Only a `payment.captured` event of the configured store with a real payment credits anything. Test payments made with a sandbox key are acknowledged and never credited, and events of other stores or other kinds are ignored.

With a database configured, each payment is claimed in the `processed_payments` ledger before crediting, so concurrent or repeated notifications credit it once and a failed credit releases the claim. The game server must stay idempotent on the payment id as well. A failed credit answers with a non-2xx status, so the provider can retry the notification.

After the payment the buyer returns to `/payment/result`. The page does not trust the redirect and reads the ledger instead: a credited payment of the signed-in player that appeared after the latest checkout started means paid, no such payment yet means pending, and without a database the page shows a neutral state. The start time of the checkout is kept in a short-lived `httpOnly` cookie that is bound to the player.

## Configuration

| Variable | Required | Description |
| --- | --- | --- |
| `SESSION_SECRET` | yes | Random string, at least 32 characters, used to sign sessions |
| `DRASL_URL` | yes | Base URL of the auth server, including a path prefix if it has one |
| `DRASL_ADMIN_TOKEN` | for registration and profile | API token of an admin account on the auth server. It creates accounts and applies skin and password changes from the profile page. Without it the register page links to the auth server web form instead, and the profile can neither show nor change skins and passwords |
| `POSTGRES_PASSWORD` | Docker | Password of the bundled PostgreSQL container. Compose builds `DATABASE_URL` from it |
| `PROXY_NETWORK` | no | Docker network shared with the reverse proxy, defaults to `cbo_default` |
| `DATABASE_URL` | for referrals | PostgreSQL connection string. Without it the referral program is switched off and its links are hidden |
| `PARTNER_ADMIN_TOKEN` | for payouts | Bearer token (16+ characters) for the payout administration endpoint. Without it the endpoint answers 404 |
| `PARTNER_COMMISSION_PERCENT` | no | Default creator share of each payment, 1 to 50, defaults to `10`. Fixed per creator at sign-up |
| `PARTNER_HOLD_DAYS` | no | Optional days before a commission becomes payable, 0 to 90. Defaults to `0`, so commissions are payable immediately |
| `PARTNER_MIN_PAYOUT_RUB` | no | Minimum payout request in rubles, defaults to `500` |
| `SITE_URL` | no | Public URL of the shop, defaults to `http://localhost:3000`. Set it in production, it is used for metadata, referral links and redirects |
| `PAYMENT_API_KEY` | for payments | GoDonate API key. A `gd_test_` key uses the sandbox |
| `PAYMENT_STORE_ID` | for payments | Id of the GoDonate store, taken from the address of its dashboard page |
| `PAYMENT_PRODUCT_IDS` | for payments | JSON object that maps pack ids to GoDonate product ids, for example `{"pack-100":"<uuid>"}` |
| `PAYMENT_WEBHOOK_SECRET` | for payments | Webhook secret from the GoDonate dashboard, the `whsec_` value |
| `GAME_API_URL` | for crediting | Base URL of the game server credit API |
| `GAME_API_TOKEN` | for crediting | Bearer token for the game server credit API |
| `GAME_PROFILE_ENABLED` | no | `true` shows in-game statistics on the profile page. It needs `GAME_API_URL`, `GAME_API_TOKEN` and the profile endpoint from the [game server contract](#profile-statistics) |
| `SELLER_FULL_NAME` | for legal pages | Seller name shown in the footer, offer and contacts |
| `SELLER_INN` | for legal pages | Seller tax identification number |
| `SELLER_EMAIL` | for legal pages | Support and requisites email |
| `SELLER_PHONE` | for legal pages | Contact phone number |
| `SELLER_STATUS`, `SELLER_SUPPORT_HOURS` | no | Optional overrides for the status line and support hours |
| `SERVER_ADDRESS` | no | Game server address shown on the home page |
| `SERVER_VERSION` | no | Minecraft version shown next to the address, defaults to `1.20.1` |
| `COMMUNITY_URL`, `COMMUNITY_LABEL` | no | Link to the community chat and its button label |
| `LAUNCHER_CDN_URL` | no | Public address of the folder with launcher builds and update manifests, defaults to `https://cdn.nekrasovdev.space/launcher` |
| `LAUNCHER_CDN_MIRROR_URLS` | no | Comma-separated addresses of mirror folders with the same launcher files, tried in order when the main address does not answer, defaults to `https://cbo-cdn.s3.cloud.ru/launcher` |
| `LAUNCHER_URL` | no | Fallback download link (an absolute URL or a path such as `/launcher.zip`), used only when the manifests cannot be read |
| `LAUNCHER_NOTE` | no | Short note under the hero download button |

Seller details are read from the environment, so personal data never lands in the repository. Brand copy lives in `src/shared/config/site.ts`, the pack catalog in `src/entities/currency-pack/model/packs.ts`.

## Account registration

Only admin API tokens can create users on the auth server, so the shop calls its users endpoint with the token from `DRASL_ADMIN_TOKEN`, then signs the player in through the same endpoint used for login. The token never leaves the server. Use a dedicated admin account for it and rotate the token if it leaks. The form has a honeypot field, and the auth server validates the username and password rules.

## Player profile

Signed-in players manage their account on `/profile`. The page is rendered on the server and every block loads on its own, so an unreachable auth server or game server degrades one block instead of the whole page.

- **Skin.** The player is read from the auth server admin API (`GET /drasl/api/v3/players/{uuid}`) and the current skin is rendered on a 2D canvas as a 3D model that rotates by dragging or with the arrow keys. Every body part is a box whose faces are textured straight from the skin PNG with nearest-neighbour scaling, then projected orthographically with back-face culling and depth sorting, so no 3D library is needed. The player's head is drawn the same way next to the nickname. The renderer handles classic and slim arms, the second texture layer, the legacy 64x32 layout and higher resolution textures. A chosen PNG is previewed in the browser before saving, checked again on the server (PNG signature, 64x64 or 64x32, at most 128 KB) and sent with `PATCH /drasl/api/v3/players/{uuid}`. The arm model is detected in the browser the same way the launcher does it: the skin is slim when the outer pixel column of both arms is fully transparent. The same endpoint resets the skin.
- **Password.** The signed-in player is resolved to its auth server user and the new password is applied with `PATCH /drasl/api/v3/users/{uuid}`. Attempts are rate limited per player.
- **Statistics.** With `GAME_PROFILE_ENABLED=true` the page shows level and experience, K/D, win rate, accuracy, headshots, favourite weapons, recent form, titles and the currency balance. The data comes from the game server, see the [contract](#profile-statistics) below. The block is hidden when the feature is off.
- **Referral program, server address and sign-out** live on the same page, so the header carries a single account link.

## Game server contract

```http
POST {GAME_API_URL}/credits
Authorization: Bearer <GAME_API_TOKEN>
Idempotency-Key: <GoDonate payment id>
Content-Type: application/json

{ "paymentId": "a1b2c3", "playerUuid": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx", "amount": 1000 }
```

Respond with any 2xx status once the balance is updated. The endpoint must be idempotent on `paymentId`, because notifications can be delivered more than once.

### Profile statistics

Optional. It feeds the statistics block of the profile page and is called only when `GAME_PROFILE_ENABLED=true`.

```http
GET {GAME_API_URL}/players/{uuid}/profile
Authorization: Bearer <GAME_API_TOKEN>
```

Respond with `200` and a JSON body, or with `404` when the player has not joined the server yet. Any other answer shows "statistics are temporarily unavailable" on the page.

```json
{
  "level": 12,
  "rank": "Corporal",
  "title": "Champion of the week",
  "xp": 11832,
  "levelXp": 11000,
  "nextLevelXp": 12600,
  "balance": 1250,
  "kills": 24,
  "deaths": 44,
  "matches": 6,
  "wins": 2,
  "accuracy": 10,
  "headshotRate": 8,
  "winStreak": 2,
  "bestWinStreak": 2,
  "titles": { "unlocked": 6, "total": 68 },
  "form": ["win", "win", "draw", "loss", "loss", "loss"],
  "weapons": [
    { "name": "Cobra Vanguard", "kills": 13, "accuracy": null },
    { "name": "HK-416A5", "kills": 2, "accuracy": 13 }
  ]
}
```

| Field | Required | Meaning |
| --- | --- | --- |
| `level`, `rank`, `xp`, `levelXp`, `nextLevelXp` | yes | Level, rank name, total experience, experience at the start of the level and at the start of the next one (`null` at the maximum level) |
| `kills`, `deaths`, `matches`, `wins` | yes | Raw counters. The page derives K/D and win rate from them |
| `title` | no | Equipped title |
| `balance` | no | Balance of the currency sold in the shop. Adds a top-up button |
| `accuracy`, `headshotRate` | no | Percentages from 0 to 100, or `null` when unknown |
| `winStreak`, `bestWinStreak` | no | Current and best win streaks, `0` when omitted |
| `titles` | no | Unlocked and total titles |
| `form` | no | Up to 10 latest results, newest first: `win`, `draw` or `loss` |
| `weapons` | no | Up to 5 favourite weapons with kills and accuracy (`null` when unknown) |

## Referral program

Creators sign in with their server account on `/partner`, pick a code and get a link such as `https://<your-domain>/r/mychannel`.

```mermaid
sequenceDiagram
    participant C as Creator
    participant V as Viewer
    participant S as Shop
    participant R as GoDonate
    C->>V: Shares /r/mychannel
    V->>S: GET /r/mychannel
    S-->>V: 302 to home, httpOnly cookie with the code (30 days)
    V->>S: Registers, signs in or starts a purchase
    S->>S: First touch wins: player is bound to the creator
    R->>S: Payment notification
    S->>S: Currency is credited, then the commission is recorded
```

- **Attribution.** The cookie is turned into a binding on registration, sign-in and checkout. A player keeps the first creator who brought them, and a creator can never be attributed to themselves.
- **Commission.** Recorded after the currency has been credited, keyed by the GoDonate payment id, so repeated webhook deliveries never pay twice. Amounts are stored as integer kopecks and the share is computed in integer arithmetic.
- **Hold period.** Optional and off by default. With `PARTNER_HOLD_DAYS` above zero a commission becomes payable only after that many days, which leaves room for refunds and chargebacks.
- **Payouts.** A creator requests the whole available balance from the cabinet. The request runs in a transaction that locks the creator row, so double submits and parallel requests cannot over-withdraw. Only one request can be pending at a time.
- **Storage.** `partners`, `referrals`, `commissions` and `payouts` tables are created on first use under a PostgreSQL advisory lock, so no separate migration step is needed.

Payout requests are processed through a small authenticated JSON endpoint:

```bash
# list pending requests
curl -H "Authorization: Bearer $PARTNER_ADMIN_TOKEN" https://<your-domain>/api/partner/payouts

# after sending the money, mark a request as paid (or "rejected")
curl -X POST -H "Authorization: Bearer $PARTNER_ADMIN_TOKEN" -H "Content-Type: application/json" \
  -d '{"id": 1, "status": "paid"}' https://<your-domain>/api/partner/payouts
```

Refunds are not wired to the commission ledger. If a payment is refunded, delete its row from `commissions` by `payment_id` before the creator requests a payout.

## Local development

```bash
npm install
cp .env.example .env.local
npm run dev
```

Useful scripts: `npm run build`, `npm run start`, `npm run typecheck`.

## Deployment

The site runs on your own server as two containers, the Next.js app (standalone output) and PostgreSQL. A reverse proxy that already runs in Docker terminates TLS in front of it.

**One-time server setup**

1. Create `~/cbo-shop/.env` and put every variable from the table above into it, including `POSTGRES_PASSWORD` (use a hex string so it is safe inside a URL), `SITE_URL` and `SESSION_SECRET`. Compose builds `DATABASE_URL` from the password.
2. Install a [self-hosted runner](https://docs.github.com/en/actions/hosting-your-own-runners) for this repository (Settings, Actions, Runners) in its own directory, run it as a service, and make sure its user can run `docker`. A runner serves a single repository, so it cannot be shared with other projects.
3. Attach the app to the network of your reverse proxy. The compose file joins the external network named by `PROXY_NETWORK` (default `cbo_default`, check with `docker network ls`) under the alias `cbo-shop`, so the proxy config is:

```caddyfile
shop.example.com {
    reverse_proxy cbo-shop:3000
}
```

4. In the GoDonate dashboard create a catalog product for every pack with the webhook delivery type, add the shop domain to the allowed return domains, issue an API key and point the webhook at `https://<your-domain>/api/payment/webhook`. Then put the key, the store id, the product ids and the webhook secret into `PAYMENT_API_KEY`, `PAYMENT_STORE_ID`, `PAYMENT_PRODUCT_IDS` and `PAYMENT_WEBHOOK_SECRET`. The buyer returns to `/payment/result` on its own, the shop passes that address with every payment request.

**CI/CD**

Every push to `main` runs `.github/workflows/deploy.yml` on the runner: it builds the Docker image, copies the compose file to `~/cbo-shop` and runs `docker compose up -d --wait`. The job fails if the app does not become healthy. Old images and build cache are pruned at the end of each run. The workflow has no `pull_request` trigger on purpose, so code from forks never reaches the runner.

To deploy by hand, run `docker build -t cbo-shop:latest .` and `docker compose up -d` in the project directory.

## Security notes

- Secrets are read only in server-only modules and never reach the client bundle.
- The session is an HS256 token in an `httpOnly`, `sameSite=lax` cookie, `secure` in production.
- The temporary access token is invalidated right after the profile is read.
- Redirect targets after sign-in are restricted to internal paths.
- The result page reads the payment ledger only for the signed-in player and only for payments credited after the player's latest checkout.
- The payment webhook rejects any notification that fails signature verification, and the credit is claimed in the ledger before it is made.
- The payout endpoint compares the bearer token in constant time and is disabled unless a token is configured.
- All referral queries are parameterised, and the referral cookie value is validated before it reaches the database.
- Skin and password changes act on the player id from the signed session and never on an id sent by the browser.
- Skin uploads are checked on the server by PNG signature, dimensions and size before they are forwarded, and the skin URL returned by the auth server must be http or https.
- Password changes are rate limited per player and only available to a signed-in session.

## Screenshots

Every picture on the landing page is a slot filled from `public/screens`. Drop a file in, and it replaces the placeholder, no code changes needed. Supported formats: `webp`, `avif`, `png`, `jpg`. Use 16:9 for everything.

| Path | Where it appears |
| --- | --- |
| `hero.webp` | Main frame next to the headline |
| `modes/team.webp`, `capture.webp`, `ffa.webp`, `pve.webp`, `zombies.webp` | Top of the five mode cards |
| `features/loadout.webp`, `progress.webp` | The two feature sections |
| `shops/coin.webp`, `donat.webp` | The two shop cards |

A missing file is not rendered in production, so the page never ships an empty frame. In `next dev` it leaves a labelled placeholder with the exact file path printed on it.
