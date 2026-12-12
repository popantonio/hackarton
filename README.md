# Hackarton

Hackarton helps festival organizers, labels, and artist teams test headliners, ticket prices, and event concepts with synthetic audiences built from fan comments and livestream chat. Organizers can then collect verified, no-charge reservations from real fans before confirming an event.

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
