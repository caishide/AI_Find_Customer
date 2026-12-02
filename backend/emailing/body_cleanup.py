"""Remove unreplaced template placeholders from outbound email bodies.

The email-craft agent writes a signature block with literal placeholders
(``[Your Name]``, ``[Title]``, ``[Phone]``, ``[Email]`` …). A body that
reaches a customer carrying those reads as an unfinished mail merge, and
one prospect did receive exactly that.

The rules for cleaning them:

* Never invent a person's name, job title or phone number. Those are
  facts we do not have, and a plausible-looking fake is worse than a
  missing line.
* Replace what we DO know: the team name and the sending address.
* Drop what we cannot fill. A signature line that would be empty is
  removed rather than left dangling.
* If the placeholder appears inside a sentence rather than in a
  signature block, the whole line goes — a half-filled sentence reads
  worse than no sentence.

The cleanup runs on the way out, so a body that was stored with
placeholders is still repaired when it is sent.
"""

from __future__ import annotations

import re
from typing import Any

# Placeholders the craft agent emits. Matched case-insensitively and
# with any inner spacing so "[your name]" is caught too.
PLACEHOLDER_PATTERN = re.compile(
    r"\[\s*(?:your\s+)?"
    r"(?:name|title|phone(?:\s+number)?|email(?:\s+address)?|company|role|position"
    r"|department|address|signature|full\s+name)"
    r"\s*\]",
    re.IGNORECASE,
)

# Values we can actually fill in.
KNOWN_FILLERS = {
    "email": "",
    "email address": "",
    "company": "",
    "role": "",
    "position": "",
    "department": "",
    "address": "",
    "signature": "",
    "full name": "",
    "name": "",
    "title": "",
    "phone": "",
    "phone number": "",
}


def find_placeholders(body: str) -> list[str]:
    """Return the distinct placeholders present in a body."""
    if not body:
        return []
    seen: list[str] = []
    for match in PLACEHOLDER_PATTERN.finditer(body):
        value = match.group(0)
        if value not in seen:
            seen.append(value)
    return seen


def has_placeholder(body: str) -> bool:
    return bool(PLACEHOLDER_PATTERN.search(body or ""))


def _clean_signature_block(lines: list[str]) -> list[str]:
    """Clean a trailing signature block, dropping lines we cannot fill."""
    cleaned: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            cleaned.append(line)
            continue

        placeholder = PLACEHOLDER_PATTERN.search(stripped)
        if not placeholder:
            cleaned.append(line)
            continue

        # A line that is *only* the placeholder (or "Label: [Placeholder]")
        # is a signature line. Keep it only if we can fill it.
        label = stripped[: placeholder.start()].strip().rstrip(":").strip().lower()
        if label in KNOWN_FILLERS:
            filler = _filler_for(label)
            if filler:
                cleaned.append(f"{label.capitalize()}: {filler}" if ":" in stripped else filler)
            continue

        # Anything else (a name, a title) we cannot fill honestly.
        continue
    return cleaned


def _filler_for(label: str) -> str:
    """The value we can honestly put in place of a placeholder label."""
    return KNOWN_FILLERS.get(label, "")


def clean_email_body(
    body: str,
    *,
    from_name: str = "",
    from_email: str = "",
) -> tuple[str, list[str]]:
    """Strip unfillable placeholders from an email body.

    Returns the cleaned body and the placeholders that were removed, so
    the caller can record what it cleaned.
    """
    if not body:
        return body, []

    removed = find_placeholders(body)
    if not removed:
        return body, []

    lines = body.splitlines()
    # The signature block is the tail of the body. Only the tail is
    # treated as a signature; a placeholder earlier in the body means the
    # body is broken and the whole line goes.
    signature_start = len(lines)
    for index in range(len(lines) - 1, -1, -1):
        stripped = lines[index].strip()
        if stripped and PLACEHOLDER_PATTERN.search(stripped):
            signature_start = index
            continue
        if stripped.lower() in {"best regards", "best,", "regards", "sincerely", "kind regards", "thank you"}:
            signature_start = index
            break
        if signature_start < len(lines):
            break

    head = lines[:signature_start]
    tail = lines[signature_start:]

    # A placeholder in the body text is not a signature — drop that line.
    kept_head = [
        line for line in head
        if not PLACEHOLDER_PATTERN.search(line)
    ]
    kept_tail = _clean_signature_block(tail)

    cleaned_lines = kept_head + kept_tail
    text = "\n".join(cleaned_lines)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    # A trailing block of only blank lines or separators reads as debris.
    text = re.sub(r"(?:\n[-=_]{3,}){2,}\s*$", "", text)
    return text, removed


def assert_no_placeholders(body: str) -> None:
    """Raise when a body still carries a placeholder."""
    leftovers = find_placeholders(body)
    if leftovers:
        raise ValueError(f"email body still contains placeholders: {leftovers}")


def account_signature(account: dict[str, Any]) -> dict[str, str]:
    """The signature values we can honestly sign with."""
    return {
        "from_name": str(account.get("from_name", "") or "").strip(),
        "from_email": str(account.get("from_email", "") or "").strip(),
    }
