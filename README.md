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
3. Open **Review simulated report** to see each segment's favorable share,
   ranked objections, median willingness to pay, and share at or above the asking
   price. Both sample uploads use the same eight synthetic personas. The two
   [report fixtures](demo/fixtures/scenario-reports.json) are outputs of the
   shared simulation for the €35 and €48 offers.
4. Select **Approve as private draft**. The campaign snapshots the reviewed
   run, EUR asking price, a target of 120 verified reservations, and a deadline
   seven days after approval. **Preview verification email** stays local.
5. Select **Publish campaign**, then **Open public campaign** to view the fan
   page. Its link keeps showing the approved offer when a later run is approved.

The demo starts with a completed Open Air Sessions scenario. Its tabs share
one in-memory workspace. Restarting the process resets the fixture campaigns.

To hand off to a running reservations service, set `HACKARTON_CAMPAIGN_API`
to its origin (for example `http://127.0.0.1:8000`) before starting the demo.
Set `HACKARTON_PUBLIC_URL` to the fan frontend origin (default
`http://localhost:4200`). Approval and publication then use the organizer
campaign API, and the public link opens the fan frontend.

Run the HTTP workflow tests from the repository root.

```sh
node --test demo/server.test.mjs
```

## Workstreams and parallel starters

One teammate can take each epic. All four starter tasks below are ready to begin in parallel.

| Workstream | Epic ID | Starter task |
| --- | --- | --- |
| Fan data and personas | `hackarton-5rb` | `hackarton-5rb.1` · Define the CSV format and sample data |
| Simulation and evaluation | `hackarton-lv7` | `hackarton-lv7.1` · Define scenario and report contracts |
| Organizer experience and integration | `hackarton-5fh` | `hackarton-5fh.1` · Set up the app and local demo |
| Fan reservations | `hackarton-f4v` | `hackarton-f4v.1` · Define the campaign lifecycle |

Simulation can build scoring with fixtures while the persona pipeline is in progress. The model-backed run needs the generated personas. The organizer demo brings all four workstreams together.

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
