# Campaign contract

A campaign collects free, email-verified reservations from real fans for one approved scenario. The organizer flow creates and publishes campaigns, and the public reservation pages show them to fans. Both sides use the JSON shape and rules below.

The code lives in [`backend/app/reservations`](../backend/app/reservations). [`fixtures/campaigns.json`](../backend/app/reservations/fixtures/campaigns.json) has one example campaign in each state.

## Lifecycle

```
draft ──publish──▶ published ──deadline──▶ confirmed
                                       └─▶ unsuccessful
```

| State | Meaning | Accepts reservations |
| --- | --- | --- |
| `draft` | The organizer approved a scenario. Private, with no public link. | No |
| `published` | The organizer explicitly published it. Fans can reach it at `/c/{public_slug}`. | Yes, until the deadline |
| `confirmed` | At the deadline, the verified count met or exceeded the target. | No |
| `unsuccessful` | At the deadline, the verified count was below the target. | No |

The rules:

- **A draft takes a snapshot.** It copies the approved simulation run's `run_id` and `scenario`, which includes the EUR price, plus the reservation target and the deadline. Later changes to the scenario do not affect the draft. To change any of these values, create a new draft.
- **Only explicit publication makes a campaign public.** Publishing again changes nothing. A draft cannot be published once its deadline has passed.
- **Reservations stop at the deadline.** Only a published campaign accepts reservations, and only while the current time is before the deadline. A reservation counts only if its email was verified before the deadline. A verification at or after the deadline does not count.
- **The outcome is decided once.** At the deadline, the campaign becomes `confirmed` if the verified count is at least the target, and `unsuccessful` otherwise. The outcome and count are stored once and never change, even if the outcome is requested again or by several requests at the same moment.
- **Outcomes don't wait for a job.** A campaign past its deadline is finalized the first time anyone reads it. `settle_due()` finalizes all due campaigns for a scheduled job.

## Campaign JSON

Times are ISO 8601 in UTC. Prices are JSON numbers in EUR with at most two decimals.

```json
{
  "id": "6f1c2b9e-0d3a-4c51-9a37-2f8e4b7d1a03",
  "status": "confirmed",
  "run_id": "open-air-35",
  "scenario": {
    "headliner": "The Night Ferries",
    "concept": "Open Air Sessions",
    "price_eur": 35.0
  },
  "price_eur": 35.0,
  "target": 150,
  "deadline": "2026-12-01T18:00:00Z",
  "created_at": "2026-11-10T09:00:00Z",
  "published_at": "2026-11-10T12:00:00Z",
  "public_slug": "Rt7wE2nYc4Hs",
  "outcome": { "verified_count": 163, "finalized_at": "2026-12-01T18:00:00Z" }
}
```

| Field | Notes |
| --- | --- |
| `run_id` | The completed simulation run the organizer approved |
| `scenario` | The run's offer, in the same shape as the simulation report's `scenario`: a `headliner`, a `concept`, or both, and `price_eur`. |
| `price_eur` | The scenario's positive EUR price, repeated for convenience. |
| `target` | The number of verified reservations needed to confirm the event, at least 1. |
| `deadline` | Verifications must happen before this moment. |
| `public_slug` | `null` until published. |
| `outcome` | `null` until the deadline, then the final verified count and when it was recorded. |

## Organizer API

To approve a run, pass the simulation report's `run_id` and `scenario` (see [the simulation guide](simulation.md)) together with a target and a deadline. Only completed runs are eligible for approval. The organizer flow checks that before creating the draft, because this API does not store simulation runs.

The workspace always comes from the server, never from the request. Until the organizer epic adds sign-in, it comes from the `HACKARTON_WORKSPACE` setting, which defaults to `demo`. A campaign from another workspace returns 404, the same as a missing one.

| Method and path | Body | Result |
| --- | --- | --- |
| `POST /api/campaigns` | `{ "run_id": "...", "scenario": {...}, "target": 120, "deadline": "2027-01-15T18:00:00Z" }` | `201` with the draft. `422` with a reason if a rule is broken. |
| `GET /api/campaigns` | | The workspace's campaigns, newest first |
| `GET /api/campaigns/{id}` | | The campaign, or `404` |
| `POST /api/campaigns/{id}/publish` | | The published campaign with its `public_slug`. Publishing again returns the same campaign. `409` if the deadline has passed. |

## Public API

Anyone with a published campaign's link can use these endpoints. Drafts are never reachable here.

| Method and path | Body | Result |
| --- | --- | --- |
| `GET /api/public/campaigns/{slug}` | | The public view below, or `404` |
| `POST /api/public/campaigns/{slug}/reservations` | `{ "email": "ana@example.com" }` | `202` with a message asking the fan to confirm by email. `409` once the campaign has closed. `422` for an invalid address. |

The public view contains only what fans need. It has no campaign ID, workspace or scenario ID.

```json
{
  "slug": "kX3v9QmZ2bLp",
  "status": "published",
  "headliner": "The Night Ferries",
  "concept": "Open Air Sessions",
  "price_eur": 35.0,
  "target": 150,
  "verified_count": 42,
  "deadline": "2027-01-20T18:00:00Z",
  "accepting_reservations": true
}
```

`verified_count` is the live count of verified reservations, and the final count once the campaign has an outcome.

A reservation request never costs anything and counts only after the fan confirms their email. One inbox reserves once per campaign. Addresses are compared without case and `+tags`, and Gmail addresses also without dots. A repeated request gets the same `202` answer, so the endpoint never reveals whether an address has already reserved.

The full interactive API reference is at <http://127.0.0.1:8000/docs> while the backend is running.
