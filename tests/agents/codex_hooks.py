"""The hooks of the Codex plugin in DIR, as `codex -c hooks=...` takes them: TOML in one line."""

import json
import sys
from pathlib import Path


def toml(value: object) -> str:
    if isinstance(value, dict):
        return "{" + ",".join(f"{key}={toml(one)}" for key, one in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ",".join(map(toml, value)) + "]"
    return json.dumps(value)


if __name__ == "__main__":
    print(toml(json.loads((Path(sys.argv[1]) / ".codex-plugin/hooks.json").read_text())["hooks"]))
