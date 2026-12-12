# Pilot release verification

**12 December 2026 — release on hold.** The local rehearsal passed on [revision 88eac92](https://github.com/popantonio/hackarton/tree/88eac9201492608142b4b031c943a05f20faac7e). No pilot organizer has verified this revision in staging as part of this run, and no campaign was opened to real fans. The outstanding prerequisite for `hackarton-5fh.6` is receipt and use of a verification email in a real staging mailbox. [Email delivery handoff, PR #9](https://github.com/popantonio/hackarton/pull/9)

## Evaluation at €56

`python -m simulation evaluate` compared the same two offers using the `choice-v1` model and a held-out survey of 93 concert attendees. Each simulated offer had 2,000 valid price responses. The figures below show the share willing to pay at least €56.

| Offer | Survey | Simulation | Difference |
| --- | ---: | ---: | ---: |
| In-person concert | ≈69% | 50.15% (1,003/2,000) | −18.85 percentage points |
| Livestream concert | ≈1% | 8.90% (178/2,000) | +7.90 percentage points |

Both groups ranked the in-person concert first. The survey used rounded spending bands and a pandemic-era convenience sample. The simulation drew on 20 fictional messages. These results have limited value for predicting a particular organizer's reservations. [Evaluation method and survey source](https://github.com/popantonio/hackarton/blob/88eac9201492608142b4b031c943a05f20faac7e/docs/simulation.md#held-out-comparison-for-hackarton-lv74)

## Local rehearsal

| Check | Observed result |
| --- | --- |
| Organizer workflow | Chromium uploaded 12 comments and 8 chat messages, reviewed 2,000 fixture responses across five segments, approved two private drafts and published both test campaigns. A second workspace retained its own private draft. |
| Reservation and cutoff | With 119 seeded reservations toward a target of 120, a captured email confirmed one more. A duplicate request and replay left the count at 120. At the exact cutoff a late confirmation was rejected. The public pages showed confirmed at 120 and unsuccessful at 119 after reload. |
| Data deletion | The pilot store test deleted one source message and both panels derived from it (4,000 personas). Reopening the database confirmed their removal and preserved the independent panel. The organizer demo uses an in-memory upload path, so this check covers the store only. |
| Email delivery | Backend tests exercised a local SMTP server, provider failures, link expiry and rate limits. The Chromium run used the local Dev inbox. |

All 137 tests passed (41 fan-data and simulation, 15 organizer HTTP, 65 backend, 16 frontend). The frontend development build and the separate Chromium workflow also passed. [Local workflow and commands](https://github.com/popantonio/hackarton/blob/88eac9201492608142b4b031c943a05f20faac7e/README.md#verify-the-organizer-and-fan-demo-end-to-end)

## Staging and release

| Pending check | Evidence to record |
| --- | --- |
| Pilot organizer workflow | Deployed revision, workspace, permitted test upload, simulation run, approved draft and published staging campaign. |
| Data deletion and isolation | Deletion receipt for that test upload, removal of its source and derived panels, and results when a second organizer tries to read or modify the first workspace's data and campaign. |
| Real email and deadlines | Mail receipt time, successful confirmation, counts before and after confirmation, and final counts and statuses for one staging campaign meeting its target and one missing it. Record the result of the expired or late link attempt. [Staging mailbox procedure](https://github.com/popantonio/hackarton/blob/88eac9201492608142b4b031c943a05f20faac7e/docs/email-delivery.md#verify-with-a-staging-mailbox) |
| Open the approved campaign | After staging verification, record the pilot organizer's approved campaign, its public URL, opening time, target and deadline. |
