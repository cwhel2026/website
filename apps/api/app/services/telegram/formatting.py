"""Readable owner replies without Telegram markup parsing or invented facts."""
import re

_SENTENCE = re.compile(r"(?<=[.!?]) +(?=[A-Z])")


def format_owner_reply(text: str) -> str:
    """Break dense prose into paragraphs; preserve existing lines and literal markup."""
    lines = []
    for line in text.split("\n"):
        if len(line) <= 220 or line.lstrip().startswith(("-", "•", "*", "http", "`")):
            lines.append(line)
            continue
        sentences = _SENTENCE.split(line)
        paragraph = ""
        for sentence in sentences:
            if paragraph and len(paragraph) + len(sentence) > 180:
                lines.extend((paragraph, ""))
                paragraph = sentence
            else:
                paragraph = f"{paragraph} {sentence}" if paragraph else sentence
        lines.append(paragraph)
    formatted = "\n".join(lines)
    # Do not sacrifice content just to add whitespace near Telegram's limit.
    return formatted if len(formatted.encode("utf-16-le")) <= 8192 else text
