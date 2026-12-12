# Hackarton

Hackarton helps festival organizers, labels, and artist teams test headliners, ticket prices, and event concepts with synthetic audiences built from fan comments and livestream chat. Organizers can then collect verified, no-charge reservations from real fans before confirming an event.

## Run the local organizer demo

From the repository root, start the demo with Node.js 22 or newer. It uses only
Node's standard library and runs without model or email credentials.

```sh
node demo/server.mjs
```

Open [the Fieldwork Festival workspace](http://127.0.0.1:4173). If that port is
busy, pass another one, for example `node demo/server.mjs 4174`, and open the
address printed in the terminal.

1. On **Upload**, select **Load livestream chat** to replace the active festival
   comments sample. The active upload shows the fixture rows.
2. On **Scenario**, select **Run After Hours** to simulate the €48 concept with
   that upload. The latest run shows its source and completion status.
3. Select **Approve as private draft** to open **Campaign** with that run's
   details. Select **Preview verification email** to inspect the sample message.
   The preview stays local.

All three screens also work immediately with the seeded Open Air Sessions
scenario and private draft. The local process shares one in-memory workspace
across tabs. Stop it with Ctrl+C and restart to restore the seed.

The sample uploads, simulated runs, campaign drafts and email previews live in
[`demo/fixtures.mjs`](demo/fixtures.mjs). Run the HTTP workflow tests from the repository root.

```sh
node --test demo/server.test.mjs
```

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

Install the [Beads CLI](https://github.com/gastownhall/beads/blob/main/docs/getting-started/installation.md) (`bd`) and clone the private repo. The commands below were tested with Beads 1.0.2 and use the [checked-in backlog](.beads/issues.jsonl).

```sh
git clone https://github.com/popantonio/hackarton.git
cd hackarton
bd import .beads/issues.jsonl
bd ready --type task
```

If you already have a clone, run the last two commands from its root after pulling the latest backlog. Import updates matching issues in your local Beads database.

Agree on ownership with the team before claiming a task, since claims update your local database. Use your starter's ID to read its acceptance criteria and claim it.

```sh
bd show hackarton-5rb.1
bd update hackarton-5rb.1 --claim
```

## Use the code-review skill

Open the Hackarton checkout in Codex and invoke the [repository skill](.agents/skills/hackarton-code-review/SKILL.md) with your task ID.

```text
$hackarton-code-review Review my current changes for hackarton-5rb.1.
```

The skill uses the task's acceptance criteria to guide the review. It can read the checked-in backlog when the local Beads database is unavailable.
