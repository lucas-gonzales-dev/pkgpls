"""How the command is called here: `pkgpls`, or the path of the one that came with the plugin."""

import os
import re
import shlex

_OURS = re.compile(r"(?<![\w/.-])pkgpls (?=(?:get|run|wait|find|needs|verify|scan|check|where)\b)")


def as_called(text: str) -> str:
    """The same text, with commands that the reader's shell finds."""
    own = os.environ.get("PKGPLS_COMMAND")
    return _OURS.sub(lambda _: f"{shlex.quote(own)} ", text) if own else text
