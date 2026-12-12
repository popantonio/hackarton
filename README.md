# Hackarton

Hackarton helps festival organizers, labels, and artist teams test headliners, ticket prices, and event concepts with synthetic audiences built from fan comments and livestream chat. Organizers can then collect verified, no-charge reservations from real fans before confirming an event.

## Run the local organizer demo

Use Node.js 22+ and Python 3.11+ with their standard libraries. The demo reads
the shared `fan_data` and `simulation` modules from the repository root. On an
organizer branch that predates those directories, put the shared modules in a
sibling checkout once, from the organizer repository root:

```sh
git fetch origin
git worktree add --detach ../hackarton-contracts 1273f19
```

Start the demo from the organizer repository root:

```sh
node demo/server.mjs
```

Open [the Fieldwork Festival workspace](http://127.0.0.1:4173). If that port is
busy, pass another one, for example `node demo/server.mjs 4174`, and open the
address printed in the terminal.

1. On **Upload**, choose a UTF-8 comments or livestream chat CSV, then select
   **Upload CSV**. Try either file in `fan_data/samples` in the shared checkout.
   The import shows accepted and skipped counts and the line and reason for
   skipped rows. A rejected file leaves the previous upload active.
2. On **Scenario**, enter a headliner, event concept, or both, and a positive
   EUR ticket price. Select **Run scenario**, then **Check run status** while
   pending. Each run uses the shared eight-person fixture to score the offer.
   The upload identifies the selected source. Fixture answers stay fixed.
3. Select **Approve as private draft** to open **Campaign** with that run's
   details. Select **Preview verification email** to inspect the sample message.
   The preview stays local.

All three screens also work immediately with the seeded Open Air Sessions
scenario and private draft. The local process shares one in-memory workspace
across tabs. Stop it with Ctrl+C and restart to restore the seed.

The demo needs no model or email credentials. Run the HTTP workflow tests from the repository root.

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
