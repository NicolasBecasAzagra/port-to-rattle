"""Blank out comments, and optionally literals, so that searches only see code."""

import re

C_LIKE = re.compile(
    r"""//[^\n]*|/\*.*?(?:\*/|\Z)|\bb?r(\#*)".*?"\1|"(?:\\.|[^"\\\n])*"|'(?:\\.[^'\n]*|[^'\\\n])'""",
    re.S,
)
HASH = re.compile(
    r'''\#[^\n]*|""".*?(?:"""|\Z)|\'\'\'.*?(?:\'\'\'|\Z)|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*\'''',
    re.S,
)
HASH_LANGUAGES = {"Python", "Ruby"}
# A template string of JavaScript or a raw string of Go.
BACKQUOTED = re.compile(C_LIKE.pattern + r"|`(?:\\.|[^`\\])*`", re.S)
BACKQUOTE_LANGUAGES = {"JavaScript", "TypeScript", "Go"}


def blank(text):
    return re.sub(r"[^\n]", " ", text)


def strip(text, language):
    """Return (text without comments, text without comments and literals), line for line."""
    if language in HASH_LANGUAGES:
        pattern = HASH
    elif language in BACKQUOTE_LANGUAGES:
        pattern = BACKQUOTED
    else:
        pattern = C_LIKE

    def comment(match):
        found = match.group()
        return found.startswith(("//", "/*", "#")) and not found.startswith("#include")

    kept = pattern.sub(lambda m: blank(m.group()) if comment(m) else m.group(), text)
    code = pattern.sub(lambda m: blank(m.group()), text)
    return kept, code
