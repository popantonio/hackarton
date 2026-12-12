# Present the local organizer and fan demo

The presentation runs on one laptop. The organizer uses fictional CSVs, the simulation uses fixture responses, and the fan confirms a free reservation through a local inbox. Both servers listen on loopback. Each start gets a fresh database and a temporary organizer login.

## Start the demo

The organizer epic branch predates the integrated fan application. From the checkout containing this guide, use PowerShell to create a separate checkout of the [tested application revision](https://github.com/popantonio/hackarton/tree/88eac9201492608142b4b031c943a05f20faac7e). Setup needs Node.js 22.12 or later and Python 3.11 or later.

```powershell
$launcher = (Resolve-Path .\present_demo.py).Path
git worktree add --detach ..\hackarton-presentation 88eac9201492608142b4b031c943a05f20faac7e
Set-Location ..\hackarton-presentation
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build -- --configuration development
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe $launcher
```

Open the organizer URL and enter the username and password printed in the terminal. Leave that terminal open during the presentation. To rehearse again in the same shell, press Ctrl+C and repeat the last command.

## Three-minute walkthrough

1. **Build the audience.** On Upload, choose both CSVs from `fan_data/samples`. Show the 20 accepted messages, then open Scenario.
2. **Test an offer.** Enter **After Hours Festival** at **€48** and run it. Select **Check run status** if the run is pending, then **Review simulated report**. Show one segment's main objection and how many of the 2,000 simulated responses came from that segment.
3. **Switch to the fan's view.** Approve the offer as a private draft, select **Publish campaign**, then **Open public campaign**.
4. **Verify one reservation.** Reserve with `presenter@example.test`. Open **Dev inbox**, select **Open confirmation link**, then **Confirm my reservation**. Return to the campaign and show the verified count move from zero to one.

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

The 12 December 2026 rehearsal covers the local presentation. Beads task `hackarton-5fh.6` remains open because its original criteria require a staging organizer, real mailbox delivery and a public pilot launch. [Original email delivery handoff](https://github.com/popantonio/hackarton/pull/9)
