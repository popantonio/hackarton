# AI, Please!

AI, Please! helps festival organizers, labels, and artist teams test headliners, ticket prices, and event concepts with synthetic audiences built from fan comments and livestream chat. Organizers can then collect verified, no-charge reservations from real fans before confirming an event.

## Run the local organizer demo

Use Node.js 22+ and Python 3.11+ with their standard libraries. From the
repository root, run the following command.

```sh
node demo/server.mjs
```

Open [the Fieldwork Festival workspace](http://127.0.0.1:4173) and sign in
with username `demo` and the temporary password printed in the terminal. If that port is
busy, pass another one, for example `node demo/server.mjs 4174`, and open the
address printed in the terminal.

1. On **Upload**, pick the festival under **Festival**: Beach, Please! 2026,
   Galaxia or Nebula X at Nibiru 2026. Each festival keeps its own upload and
   latest run, and its profile sets the artists and prices the app recognizes
   and the model's starting budget. Then choose one or both CSVs from [fan_data/samples](fan_data/samples)
   and select **Upload CSV**. For a fuller demo, upload `demo_beach_please.csv` or
   `demo_galaxia.csv` with the matching festival selected. They are synthetic, with
   hundreds of authors including repeat fans and superfans (see the
   [fan data guide](docs/fan-data.md)). The importer combines the accepted rows and builds
   a 2,000-persona panel with seed 42. The page shows accepted and skipped counts
   and identifies the file and line for skipped rows. A rejected selection leaves
   the previous audience active.
2. On **Scenario**, write the announcement draft in Romanian or English. It is
   the only input. A price can be stated (`1.203 lei`, `182€`), given as a change
   to the current price (`up by 15 euros`, `20% off`, `se scumpește cu 100 lei`)
   or left out to keep the current price. **Check announcement** shows the
   headliner, artists (including ones not in the festival lineup), prices and the
   ticket price it will use. Select **Run scenario**, then **Check run status** while
   pending. The `choice-v2` model answers for every persona in the uploaded
   panel, so a higher price lowers support, and naming artists that fans
   mentioned raises their support. Its coefficients are assumptions; see the
   [simulation guide](docs/simulation.md#model-choices). Set
   `HACKARTON_SIMULATION=fixture` before starting the organizer to replay the
   eight fixed sample answers instead.
3. Open **Review simulated report** to see each segment's favorable share,
   ranked objections, median willingness to pay, and share at or above the asking
   price. The report uses the responses from the selected run.
4. On **Compare**, paste two or three announcement drafts and select
   **Compare drafts**. Every draft runs on the
   active upload with the same model seed. The table shows each verdict,
   score, favorable support, share willing to pay, median willingness to pay
   and top objections, with differences against draft A.
5. Select **Approve as private draft**. The campaign snapshots the reviewed
   run, EUR asking price, a target of 120 verified reservations, and a deadline
   seven days after approval. **Preview verification email** stays local.
6. Select **Publish campaign**, then **Open public campaign** to view the fan
   page. Its link keeps showing the approved offer when a later run is approved.

Each workspace starts with the eight-person Open Air Sessions example. Organizers
assigned to the same workspace share its uploads, scenario results and campaign
controls. Restarting the organizer resets its in-memory state. Published fixture
pages open without signing in.

### Configure organizer access

For unattended startup or multiple organizers, set `HACKARTON_ORGANIZERS` on
the organizer server to a JSON object mapping each sign-in to its password and
workspace ID. This PowerShell 7.1+ example creates a local account using a
password you supply.

```powershell
$env:HACKARTON_ORGANIZERS = @{ alice = @{ workspace = 'summer'; password = (Read-Host 'Organizer password' -MaskInput) } } | ConvertTo-Json -Compress
```

To connect the reservations service, set `HACKARTON_CAMPAIGN_KEYS` to the same
JSON object on both servers. Each workspace ID maps to its own random service
key. Generate one per workspace with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
For example, the configuration for Alice's workspace has the shape
`{"summer":"<generated key>"}`. Keep these keys on the servers. The existing
demo database uses workspace ID `demo` by default.

Set `HACKARTON_CAMPAIGN_API` on the organizer to the API origin (locally
`http://127.0.0.1:8000`) and `HACKARTON_PUBLIC_URL` to the fan frontend origin
(default `http://localhost:4200`). Restart the services after configuring accounts
or rotating keys. For a hosted organizer, terminate HTTPS at the reverse proxy,
set `HACKARTON_ORGANIZER_ORIGIN` to its exact HTTPS origin, and use HTTPS for
campaign API traffic that leaves loopback.

Run the HTTP workflow tests from the repository root.

```sh
node --test demo/server.test.mjs
```

## Verify the organizer and fan demo end to end

For a live presentation, complete the frontend development build and install
the backend dependencies below, then run `python present_demo.py` from the
repository root. Open the organizer URL and sign in with the temporary
credentials printed in the terminal. Each start uses an empty local inbox
and reservation database.

Upload both sample CSVs, run a €48 festival scenario and open its report.
Switch the segment chart between favorable support and willingness to pay,
then invite the audience to play **Call the crowd**. Each round compares
their guess with the valid price responses for that group. Approve and
publish the offer locally to show a fan confirming through the captured inbox.

The Chromium check runs the organizer, the reservations API with local email
capture, and the development build of the fan pages on loopback. It creates a
temporary SQLite database for each run. From the repository root, build the
fan frontend with the Dev inbox enabled.

```sh
npm --prefix frontend ci
npm --prefix frontend run build -- --configuration development
```

With a Python virtual environment active, install the browser and API
dependencies, then run the check.

```sh
python -m pip install -r backend/requirements.txt playwright
python -m playwright install chromium --only-shell
python -m demo.e2e.verify_demo
```

The check uploads 12 comments and 8 chat messages, verifies all five segment
sizes, and approves and publishes two €48 campaigns. Both start with 119
verified reservations toward a target of 120. A fan opens a captured email
and confirms the first campaign's 120th reservation. A repeat request and a
replayed link leave it at 120. On the second campaign, a fan opens a fresh
link before the cutoff and attempts to confirm at exactly 12:00 UTC on
8 June 2030, the fixed deadline for both campaigns. The public
pages show **confirmed** at 120 and **unsuccessful** at 119 after reload.

## Workstreams and parallel starters

One teammate can take each epic. All four starter tasks below are ready to begin in parallel.

Run `git fetch origin` from your clone, then check out the branch for your epic.

| Workstream | Epic ID | Starter task | GitHub branch | Checkout command |
| --- | --- | --- | --- | --- |
| Fan data and personas | `hackarton-5rb` | `hackarton-5rb.1` · Define the CSV format and sample data | [epic/fan-data](https://github.com/popantonio/hackarton/tree/epic/fan-data) | `git switch epic/fan-data` |
| Simulation and evaluation | `hackarton-lv7` | `hackarton-lv7.1` · Define scenario and report contracts | [epic/simulation](https://github.com/popantonio/hackarton/tree/epic/simulation) | `git switch epic/simulation` |
| Organizer experience and integration | `hackarton-5fh` | `hackarton-5fh.1` · Set up the app and local demo | [epic/organizer](https://github.com/popantonio/hackarton/tree/epic/organizer) | `git switch epic/organizer` |
| Fan reservations | `hackarton-f4v` | `hackarton-f4v.1` · Define the campaign lifecycle | [epic/reservations](https://github.com/popantonio/hackarton/tree/epic/reservations) | `git switch epic/reservations` |

Simulation can build scoring with fixtures while the persona pipeline is in progress. The model-backed run needs the generated personas. The organizer demo brings all four workstreams together.

Run `python -m fan_data demo --summary` from the repository root with Python 3.11+ to inspect the synthetic audience. The [fan data guide](docs/fan-data.md) covers the CSV files, JSON output, and pilot controls.

Run `python -m simulation demo` for the fixed organizer report or `python -m simulation run --concept "In-person concert" --price-eur 56` for the local model. The [simulation guide](docs/simulation.md) covers the report contract, retries and held-out survey results.

## Run the backend

The API is a FastAPI app in [`backend/`](backend). It needs Python 3.11 or newer. Set it up once from the repository root:

```sh
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # macOS/Linux: .venv/bin/python
```

From `backend/`, start the API and open the interactive reference at <http://127.0.0.1:8000/docs>. Run the tests with the second command.

```sh
.venv/Scripts/python -m uvicorn app.main:app --reload
.venv/Scripts/python -m unittest
```

The API stores data in `backend/data/hackarton.db`. Set `HACKARTON_DATABASE` to use another file. The [campaign contract](docs/campaign-contract.md) describes campaign states, rules and JSON.

## Run the frontend

The fan-facing pages are an Angular app in [`frontend/`](frontend). They need Node.js 20.19 or newer. With the backend running, start the frontend in a second terminal:

```sh
cd frontend
npm install
npm start
```

The dev server at <http://localhost:4200> forwards `/api` requests to the backend on port 8000. Run the unit tests with `npm test -- --watch=false`.

To try the public campaign page, publish a demo campaign from `backend/` and open the link it prints:

```sh
.venv/Scripts/python -m app.reservations.demo
```

Reserve with any email address, then open **Dev inbox** in the page header. It shows the verification email the backend captured instead of sending. Open its link and confirm, and the campaign page shows one more verified reservation.

To send real emails for the pilot, see [Real email delivery](docs/email-delivery.md).

## Import the Beads backlog

Install the [Beads CLI](https://github.com/gastownhall/beads/blob/main/docs/getting-started/installation.md) (`bd`) and clone the private repo. The commands below were tested with Beads 1.4.0 and use the [checked-in backlog](.beads/issues.jsonl).

```sh
git clone https://github.com/popantonio/hackarton.git
cd hackarton
bd bootstrap
bd ready --type task
```

`bd bootstrap` creates your local Beads database and imports the backlog. Run it once per clone.

If you already have a Beads database in your clone, pull the latest backlog and run these commands from the repo root instead. Import updates matching issues in your local database.

```sh
bd import .beads/issues.jsonl
bd ready --type task
```

Agree on ownership with the team before claiming a task, since claims update your local database. Use your starter's ID to read its acceptance criteria and claim it.

```sh
bd show hackarton-5rb.1
bd update hackarton-5rb.1 --claim
```

## Use the code-review skill

Open the AI, Please! checkout in Codex and invoke the [repository skill](.agents/skills/hackarton-code-review/SKILL.md) with your task ID.

```text
$hackarton-code-review Review my current changes for hackarton-5rb.1.
```

The skill uses the task's acceptance criteria to guide the review. It can read the checked-in backlog when the local Beads database is unavailable.
