"""What a log line may hold: no email address.

The logs are read by whoever runs the server and are kept for a time, so they are no
place for a volunteer's address. A line of our own never names one. What another
system or the database says may (a refusal quotes what it was sent, an address is in a
URL's query), and so may a traceback, so the handler takes addresses out of every
finished line, whichever library wrote it."""

import logging
import re

_END = r"\s\"<>(),;:=&?/\\"
# An address as it is written, in a URL (%40) and in JSON (\u0040).
ADDRESS = re.compile(rf"[^{_END}@]+(?:@|%40|\\u0040)[^{_END}@]+", re.IGNORECASE)


def without_emails(text):
    return ADDRESS.sub("[email]", str(text))


class NoEmailFormatter(logging.Formatter):
    """The usual line, traceback and all, with the addresses taken out."""

    def format(self, record):
        return without_emails(super().format(record))
