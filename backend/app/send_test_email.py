"""Send one test email through the configured SMTP provider.

Run from backend/ with the HACKARTON_SMTP_* variables set:
    python -m app.send_test_email you@example.com
"""

from __future__ import annotations

import sys

from .deps import utc_now
from .mail import DeliveryError, Email, SmtpMailer
from .settings import Settings


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(__doc__.strip())
        return 2
    settings = Settings.from_env()
    if not settings.smtp_host:
        print("Set HACKARTON_SMTP_HOST (and usually HACKARTON_SMTP_USERNAME and HACKARTON_SMTP_PASSWORD) first.")
        return 2
    email = Email(
        to=args[0],
        subject="Hackarton test email",
        body="If you can read this, Hackarton can deliver verification emails through your SMTP provider.\n",
    )
    try:
        SmtpMailer(settings.smtp).send(email, now=utc_now())
    except DeliveryError as error:
        print(f"Delivery failed through {settings.smtp_host}:{settings.smtp_port}: {error}")
        return 1
    print(f"Sent a test email to {args[0]} through {settings.smtp_host}:{settings.smtp_port}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
