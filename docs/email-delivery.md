# Real email delivery

The local demo captures verification emails in the database and shows them in the **Dev inbox**. For the pilot, the backend sends them through an SMTP provider instead. Any provider with SMTP access works, for example Brevo, Mailgun, Amazon SES, Postmark or a Gmail account with an app password.

## Configure

Set these variables before starting the backend:

| Variable | Example | Notes |
| --- | --- | --- |
| `HACKARTON_EMAIL_BACKEND` | `smtp` | `capture` (default) keeps emails local |
| `HACKARTON_SMTP_HOST` | `smtp-relay.brevo.com` | Required for `smtp` |
| `HACKARTON_SMTP_PORT` | `587` | Use `465` with `ssl` |
| `HACKARTON_SMTP_SECURITY` | `starttls` | `starttls` (default), `ssl`, or `none` for local test servers only |
| `HACKARTON_SMTP_USERNAME` | | From your provider |
| `HACKARTON_SMTP_PASSWORD` | | From your provider. Keep it out of git. |
| `HACKARTON_EMAIL_FROM` | `"AI, Please!" <reservations@your-domain.com>` | Must be a sender your provider allows |
| `HACKARTON_PUBLIC_URL` | `https://staging.your-domain.com` | Base of the links in emails |
| `HACKARTON_VERIFICATION_TTL_HOURS` | `48` | How long a link works. It never works after the campaign deadline. |

The backend refuses to start with `smtp` and no host, so a misconfigured server fails at startup rather than when a fan reserves.

Check the provider settings before involving fans. From `backend/`:

```sh
.venv/Scripts/python -m app.send_test_email you@your-mailbox.com
```

## Verify with a staging mailbox

Run these steps on staging with a real mailbox you control, and record the results in the pilot release notes (hackarton-5fh.6).

1. Publish a campaign with a short deadline, for example `python -m app.reservations.demo --days 0.05 --target 1`.
2. Reserve on the public page with the staging mailbox. The email should arrive within a minute, from the configured sender, with a link to `HACKARTON_PUBLIC_URL/verify?token=...`. Check the spam folder too.
3. Open the link and press **Confirm my reservation**. The campaign page should show 1 verified reservation.
4. Reserve again with the same mailbox. No new email should arrive, because the reservation is already confirmed.
5. With a second mailbox, reserve, then wait until the link expires or the deadline passes before opening it. Confirming should be refused, and the count should stay the same.
6. After the deadline, the campaign page should show the outcome: confirmed if the target was met.

## Delivery failures

If the provider refuses or cannot be reached, the fan sees "We couldn't send your confirmation email right now" (HTTP 503) and can try again. The reservation stays unverified, so a failed delivery never counts. The backend logs a warning with the campaign ID but not the address.

## Rate limits

Limits are stored in the database, so they hold across restarts and API workers. A refused request returns HTTP 429 with a message to wait.

| Limit | Default |
| --- | --- |
| Reservation requests from one IP address, across campaigns | 20 per 10 minutes |
| Verification emails to one inbox per campaign, including "send it again" | 3 per hour |
| Confirmation attempts from one IP address | 30 per 10 minutes |

Emails and IP addresses are hashed before they are stored for rate limiting. Behind a reverse proxy, start uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy address>`. Without it, every fan appears to come from the proxy's address.
