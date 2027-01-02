"""What the user asks for, read when they send it: the projects of R, Perl and Ruby to install.

An agent decides how to install in its first steps. gpt-6.3-astra read of `pkgpls get` after its
first command in each of 15 rounds, and in 7 it had begun by hand and did not go back. Claude Code
and Codex tell a plugin of the request itself (UserPromptSubmit), so this answers before the first
command, with the names as `get` takes them. Nothing of the request leaves this machine.
"""

from __future__ import annotations

import re

from .offer import _NAMES, MAX_NAMES, MEASURED, can_offer

MAX_REQUEST = 20_000
# Words, and what stands between them. Each character is read once, whatever the request has
_TOKEN = re.compile(r"\w[\w.:-]*|[^\w\s`'\"*]")
_KIND = {
    **dict.fromkeys(("r", "cran"), "cran"),
    **dict.fromkeys(("perl", "cpan"), "cpan"),
    "ruby": "gem",
    "rubygems": "gem",
}
_THINGS = {
    *("package", "packages", "library", "libraries", "module", "modules", "distribution"),
    *("distributions", "pacote", "pacotes", "biblioteca", "bibliotecas"),
    *("módulo", "módulos", "modulo", "modulos"),
}
_GEMS = {"gem", "gems"}
_OF = {"of", "from", "for", "de", "do", "para"}
_IN = {"in", "em", "no"}
_AND = {"and", "e", "y", "&", ","}
# What is asked is to have them. "Plot this with the R package ggplot2" is not that
_INSTALL = {"install", "reinstall", "instala", "instale", "instalar"}
_NEED = {"need", "needs", "preciso"}
_FAR = 2 * MAX_NAMES + 3  # words
_NO = {"don't", "dont", "not", "never", "without", "não", "nao", "sem", "t"}
_WORDS = set(
    """
a an the that this these those it its is are be for from with of to in on at as by or not no
which who what when where how i we you my our your all any each some named called installed
working needed below above listed here there and but so if then o os um uma que de do da dos
das para por com em na ao se e ou ruby perl cran cpan gem gems package packages module
modules install installs build get need instala instale instalar please latest new old other
missing required following native right same r two three four five six both
""".split()  # noqa: SIM905
)


def _said_after(words: list[str]) -> str:
    """The kind that is named after a list, as in "sf and terra for R"."""
    after = [word.lower().rstrip(".:-") for word in words[len(_with_and(words)) :][:2]]
    return _KIND.get(after[1], "") if len(after) == 2 and after[0] in _OF | _IN else ""


def _named(words: list[str]) -> list[tuple[str, int, int]]:
    """Where a kind is named, from which word to which: "R packages", "pacotes de R", "gems"."""
    low = [word.lower() for word in words]
    found = []
    at = 0
    while at < len(low):
        here, rest = low[at], low[at + 1 : at + 3]
        size, kind = 0, ""
        if here in _KIND and rest[:1] and (rest[0] in _THINGS or rest[0] in _GEMS):
            size, kind = 2, _KIND[here]
        elif here in _GEMS:
            size, kind = (3 if rest[:1] and rest[0] in _OF and rest[1:] == ["ruby"] else 1), "gem"
        elif here in _THINGS and rest[1:] and rest[0] in _OF and rest[1] in _KIND:
            size, kind = 3, _KIND[rest[1]]
        elif here in _THINGS and rest[:1] and rest[0] in _KIND:
            size, kind = 2, _KIND[rest[0]]
        elif (here in _THINGS or here in _INSTALL) and (
            kind := _said_after(words[at + 1 :][:_FAR])
        ):
            found.append((kind, -1, at + 1))  # what is before it is no name
            kind, size = "", 1
        if kind:
            # "rugged (ruby gem)"
            found.append((kind, at - 1 if at and low[at - 1] == "(" else at, at + size))
        at += size or 1
    return found


def _listed(words: list[str], kind: str) -> list[str]:
    """The names that these words begin with, as in "A, B and C. Then". None if one is a word."""
    names: list[str] = []
    for word in words if words and words[0].lower() not in _AND else ():
        if word.lower() in _AND:
            continue
        name = word.rstrip(".:-")
        if name.lower() in _WORDS or not _NAMES[kind].fullmatch(name):
            break
        names.append(name)
        if name != word:  # the sentence ends
            break
    return names


def _with_and(words: list[str]) -> list[str]:
    """The words of a list, up to the first two that nothing joins."""
    for at in range(1, len(words)):
        if words[at].lower() not in _AND and words[at - 1].lower() not in _AND:
            return words[:at]
    return words


def projects(request: str) -> list[str]:
    """The projects that a request wants installed, as `pkgpls get` takes them. None when unsure."""
    if len(request) > MAX_REQUEST:
        return []
    words = [word for word in _TOKEN.findall(request.replace("n't", " not")) if len(word) <= 100]
    low = [word.lower().rstrip(".:-") for word in words]
    if any(
        word in _INSTALL and _NO.intersection(low[max(0, at - 2) : at])
        for at, word in enumerate(low)
    ):
        return []
    found: dict[str, str] = {}
    named = _named(words)
    # "Fix the bug in the gem A" and "the gem A does not work" are not asked for an install
    if not (
        _INSTALL.intersection(low)
        or {"get", "working"} <= set(low)
        or {"set", "up"} <= set(low)
        or any(
            _NEED.intersection(low[max(0, start - 2) : start]) for _, start, _ in named if start > 0
        )
    ):
        return []
    # "the R packages A, B": the kind that is before a list wins, for A can be before "gem" too
    for kind, _, end in named:
        rest = words[end : end + 2 * MAX_NAMES + 1]
        for name in _listed(_with_and(rest[1:] if rest[:1] == [":"] else rest), kind):
            found.setdefault(name, kind)
    for kind, start, _ in [one for one in named if one[1] >= 0]:
        before = _with_and(words[max(0, start - 2 * MAX_NAMES) : start][::-1])
        for name in _listed(before, kind)[::-1]:
            found.setdefault(name, kind)
    if _KIND.keys() & {"perl", "cpan"} & set(low):
        for word in words:
            if "::" in word and _NAMES["cpan"].fullmatch(name := word.rstrip(".:-")):
                found.setdefault(name, "cpan")
    return [f"{kind}:{name}" for name, kind in found.items()][:MAX_NAMES]


def answer(request: str) -> str:
    wanted = projects(request)
    if not wanted or not can_offer():
        return ""
    return (
        f"pkgpls is installed on this system for this. `pkgpls get {' '.join(wanted)}` does the"
        " whole installation in one command, so run it first and install nothing before: it brings"
        " R, Perl or Ruby and the libraries that are wanted, builds side by side, loads and tries"
        f" each one, and reports what is left to do. {MEASURED}"
    )
