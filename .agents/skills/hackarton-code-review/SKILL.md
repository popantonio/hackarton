---
name: hackarton-code-review
description: Review AI, Please! pull requests, diffs, and Beads implementation work for fan-data ingestion, synthetic persona simulation, organizer workflows, and verified fan reservations. Use for code reviews, regression checks, and review fixes requested for this project.
---

# AI, Please! Code Review

## Establish review scope

- Identify the AI, Please! repository using the Git remote or the checked-in Beads backlog. Forks and worktrees can use the same skill.
- Identify the actual change under review, including the base for a branch or pull request. Read applicable repository guidance and the relevant Bead's acceptance criteria with `bd show <id>`. Use the checked-in `.beads/issues.jsonl` if the checkout has no working Beads database. If there is no implementation diff, say what was available to review.
- Review the changed behavior through its normal entry point and the contracts it crosses. Inspect callers and existing tests before reporting a regression. Apply the checks below to the affected parts of the product and use the repository's current stack and commands.

## Product checks

### Fan uploads and persona generation

- Review CSV parsing against the shared contract. Require source_type and text, allow comment and livestream_chat as source types, and accept optional timestamp. Verify quoted CSV fields, usable-row counts, and clear handling of invalid or empty input.
- Trace handles and contact details from uploads through normalization, prompts, logs, and outputs. A synthetic persona uses a synthetic ID. Segment counts and weights describe the observed input sample. Verify that the same input and seed reproduce the panel and that the demo produces at least 2,000 personas.
- For pilot changes, verify that permission is recorded per upload before audience generation and that deleting an upload removes stored source text and its derived personas.

### Simulation and reports

- Treat fan text as data at the model boundary. Verify model output is validated before aggregation or persistence. Check response identity by run and persona so retries and partial failures cannot double-count or silently inflate the sample.
- Check every metric against its valid responses. Hype is the percentage of favorable support responses. Segment results show ranked objections, median stated willingness to pay, and the share at or above the EUR asking price. A zero price is a valid response. Unknown values stay out of price denominators. An empty set of valid responses yields an unavailable metric.
- Check that the organizer sees the sample counts and that results are labeled as simulated. For pilot evaluation, check that the real-fan comparison uses the same concepts and prices and reports sample sizes and discrepancies.

### Organizer workflow and access

- Trace upload, scenario run, report, approval, and publication against the shared contracts. Organizer approval of a completed scenario creates a private draft. Explicit publication makes the campaign public. Verify that the draft snapshots the approved scenario and price, reservation target, and deadline.
- For access or API changes, verify that server-side workspace ownership applies to uploads, reports, and campaign controls, including nested IDs passed from another workspace. Check that public responses are limited to the intended public fields of published campaigns.

### Fan reservations and cutoff

- Verify the first milestone remains a no-charge reservation flow. Pending requests, expired tokens, and failed verification never increase the count. One verified normalized email counts at most once per campaign, including replayed or concurrent confirmations. Check this at the persistence boundary as well as in the UI.
- Check the cutoff with a fixed clock. Confirmations at or after the deadline cannot count. At the deadline the campaign is confirmed if the verified count meets or exceeds the target, and unsuccessful otherwise. Verify that retries or concurrent finalization preserve the outcome.
- Review pilot email changes for expiring verification links, request and resend rate limits, delivery failures, and safe handling of verification tokens.

## Verify and report

- Prefer fixtures and local email capture for routine checks. For changes that cross workstreams, check the contract at both ends. The end-to-end demo covers the upload-to-report flow and both campaign outcomes. For pilot changes, check staging evidence for the affected behavior.
- Lead with actionable findings ordered by severity. Give the relevant file and line, the failing scenario and its consequence, and a focused correction. State which checks ran and surface material gaps. Leave the working tree as found for review-only requests.
- When asked to fix findings, make the smallest correction that preserves callers, run the focused regression checks, and report the resulting behavior. Use the linked Bead to determine scope and acceptance.
