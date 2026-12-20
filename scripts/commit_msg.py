#!/usr/bin/env python3
"""Check each commit entry against the repository's git-rules.bnf."""

import subprocess
import sys
from pathlib import Path

PREFIXES = "+-*!~^?=@$%"


def validate(message):
    for number, line in enumerate(message.splitlines(), 1):
        prefix, _, body = line.partition(" ")
        if len(prefix) != 1 or prefix not in PREFIXES + "&" or not body.strip():
            raise ValueError(f"line {number} needs a prefix, a space and a description")
        if prefix != "&" and body != body.lower():
            raise ValueError(f"line {number} must be lowercase")
    if not message:
        raise ValueError("empty commit message")


if __name__ == "__main__":
    with Path(sys.argv[1]).open() as message:
        cleaned = subprocess.check_output(
            ["git", "stripspace", "--strip-comments"], stdin=message, text=True
        )
    try:
        validate(cleaned)
    except ValueError as error:
        sys.exit(f"{error}. Use one of {PREFIXES} or & for raw git text.")
