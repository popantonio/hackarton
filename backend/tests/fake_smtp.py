"""A tiny SMTP server for tests: accepts messages and keeps them in memory."""

from __future__ import annotations

import email
import socketserver
import threading
from email.message import Message


class _Handler(socketserver.StreamRequestHandler):
    def reply(self, line: str) -> None:
        self.wfile.write(f"{line}\r\n".encode())

    def handle(self) -> None:
        server: FakeSmtpServer = self.server  # type: ignore[assignment]
        self.reply("220 fake-smtp ready")
        recipients: list[str] = []
        while line := self.rfile.readline().decode().rstrip("\r\n"):
            command = line.split(" ", 1)[0].upper()
            if command in ("EHLO", "HELO"):
                self.reply("250 fake-smtp")
            elif command == "MAIL":
                recipients = []
                self.reply("250 OK")
            elif command == "RCPT":
                if server.reject_recipients:
                    self.reply("550 Mailbox unavailable")
                    continue
                recipients.append(line.split(":", 1)[1].strip(" <>"))
                self.reply("250 OK")
            elif command == "DATA":
                self.reply("354 End data with <CR><LF>.<CR><LF>")
                data = []
                while (chunk := self.rfile.readline().decode()) not in (".\r\n", ".\n", ""):
                    data.append(chunk[1:] if chunk.startswith("..") else chunk)
                server.messages.append((recipients, email.message_from_string("".join(data))))
                self.reply("250 OK queued")
            elif command == "QUIT":
                self.reply("221 Bye")
                return
            else:
                self.reply("250 OK")


class FakeSmtpServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.messages: list[tuple[list[str], Message]] = []
        self.reject_recipients = False
        self._thread = threading.Thread(target=self.serve_forever, daemon=True)

    @property
    def port(self) -> int:
        return self.server_address[1]

    def __enter__(self) -> FakeSmtpServer:
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.shutdown()
        self.server_close()
