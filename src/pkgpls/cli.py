"""Command line interface."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import sys
import textwrap
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from urllib.parse import urlencode

from .banner import show
from .distro import (
    Distro,
    UnknownDistro,
    find_distro,
    host_arch,
    host_distro_id,
    host_versions,
    library_directories,
    supported,
)
from .modules import VIRTUALENV, in_words, is_module, needs_system_python
from .named import as_called
from .scan import ScanResult, find_missing, find_too_new, is_installed, scan
from .survey import (
    DRIVER_ADVICE,
    from_driver,
    instead,
    is_symbol_version,
    names_in,
    needed_on,
    one_of_each,
    pip_packages,
    provider,
    survey,
    version_advice,
    wrong_versions,
)
from .verify import OFFICIAL, NoPackageManager, verify

Needs = Mapping[str, list[Path]]


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    if not (sys.argv[1:] if argv is None else argv):
        show(sys.stdout)
        parser.print_help()
        return 0
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):  # not every locale can show every path
            stream.reconfigure(errors="backslashreplace")
    try:
        code: int = args.run(args)
        sys.stdout.flush()
        return code
    except KeyboardInterrupt:
        return 130  # what shells report for SIGINT
    except BrokenPipeError:
        _discard_output()
        return 141  # and for SIGPIPE, as in `pkgpls ... | head`
    except (UnknownDistro, NoPackageManager, OSError) as error:
        print(f"pkgpls: {error}", file=sys.stderr)
        _discard_output()
        return 2


def _discard_output() -> None:
    """Keep Python from failing again when it flushes what could not be written."""
    real = sys.__stdout__
    if real is not None and sys.stdout is real:
        os.dup2(os.open(os.devnull, os.O_WRONLY), real.fileno())


def _require(paths: Sequence[Path]) -> None:
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(f"no such file or directory: {path}")


CUDA_CHOICE = (
    "Take the wheels for the CUDA release your framework was built for. For PyTorch:\n"
    "python -c 'import torch; print(torch.version.cuda)'"
)


def _read_stdin() -> str:
    """A log from a Latin-1 machine, or with binary in it, is read all the same."""
    stream = getattr(sys.stdin, "buffer", None)
    return stream.read().decode(errors="replace") if stream else sys.stdin.read()


def _find(args: argparse.Namespace) -> int:
    text = _read_stdin() if args.text == ["-"] else " ".join(args.text)
    names, wrong = names_in(text), wrong_versions(text)
    word = text.strip()
    loose = all(name == f"package:{word}" for name in names)
    if loose and not wrong and re.fullmatch(r"[A-Za-z][\w+-]{1,59}", word):
        # Only a word, as `pkgpls find yaz` or `find libyaz`: what a build needs of that library
        stem = word.removeprefix("lib")
        distros = [find_distro(one) for one in ([args.distro] if args.distro else supported())]
        for name in (f"{word}.pc", f"{stem}.pc", f"-l{stem}"):
            if any(provider(name, one) for one in distros):
                names = [name]
                break
    if not names and not wrong:
        print(
            "pkgpls: nothing there names a library, a header or a pkg-config module",
            file=sys.stderr,
        )
        return 2
    if args.format == "packages":
        code = _print_packages_for(args.distro or host_distro_id(), names) if names else 1
        for item in wrong:
            print(f"pkgpls: {_safe(item.advice)}", file=sys.stderr)
        return 1 if wrong else code
    distros = [find_distro(name) for name in ([args.distro] if args.distro else supported())]
    if args.distro:
        names = [name for name in names if needed_on(name, distros[0])]
    answers = {
        name: {d.id: found for d in distros if (found := provider(name, d))} for name in names
    }
    chosen = distros[0] if args.distro else None
    elsewhere = {name: _elsewhere(name) for name, found in answers.items() if chosen and not found}
    if args.format == "json":
        report = _answers_report(answers, elsewhere, chosen)
        report |= {
            item.name: {
                "wrong_version": {"needs": item.needs, "found": item.found, "advice": item.advice}
            }
            for item in wrong
        }
        print(json.dumps(report, indent=2))
    else:
        _print_answers(answers, elsewhere, chosen)
        _print_command_for(args.distro or host_distro_id(), names, unattended=bool(args.distro))
        for position, item in enumerate(wrong):
            print("\n" * bool(names or position) + textwrap.fill(_safe(item.advice), 96))
    answered = (found or pip_packages(n) or from_driver(n) for n, found in answers.items())
    return 0 if all(answered) and not wrong else 1


def _needs(args: argparse.Namespace) -> int:
    from .needs import (  # only this command needs it
        BESIDE,
        is_manifest,
        named,
        needs_of,
        projects_in,
    )

    projects: list[str] = []
    for given in args.projects:
        path = Path(given)
        if path.is_dir() or (path.is_file() and is_manifest(path)):
            projects += projects_in(path)
        elif "/" in given and ":" not in given:
            raise FileNotFoundError(f"no manifest pkgpls reads: {given}")
        else:
            projects.append(named(given))
    wanted = args.distro or host_distro_id()
    if not wanted:
        raise UnknownDistro(
            f"this system is not supported, pass --distro ({', '.join(supported())})"
        )
    distro = find_distro(wanted)
    found = needs_of(projects, distro)
    packages = {package for need in found.values() for package in need.values() if package}
    if packages and (finder := provider("bin:pkg-config", distro)):
        packages.add(finder)  # most builds ask it where the libraries are, and few recipes say so
    unknown = sorted({name for need in found.values() for name in need if not need[name]})
    command = distro.install_command(packages, unattended=bool(args.distro)) if packages else ""
    beside = [BESIDE[project] for project in found if project in BESIDE]
    # Silence would read as "needs nothing": wand was left out so, and it does not load alone
    silent = [project for project in dict.fromkeys(projects) if project not in found]
    if args.format == "json":
        report = {
            "distro": distro.id,
            "read": len(set(projects)),
            "projects": found,
            "not_known": silent,
            "install": command or None,
            "notes": beside,
        }
        print(json.dumps(report, indent=2))
        return 0
    if args.format == "packages":
        for package in sorted(package.partition("@")[0] for package in packages):
            print(package)
    elif not found:
        print(
            f"Of {len(set(projects))} projects, none is known to need a system package to be built"
            f" on {distro.id}."
        )
        if silent:
            print("\n" + textwrap.fill(_not_known(silent), 96, break_on_hyphens=False))
    else:
        print(f"To build them from source on {distro.id}:\n")
        width = max(len(project) for project in found)
        for project, need in found.items():
            names = sorted({_with_repository(package) for package in need.values() if package})
            print(f"  {_safe(project):<{width}}  {' '.join(names) or '?'}")
        if command:
            print(f"\n{command}")
        if silent:
            print("\n" + textwrap.fill(_not_known(silent), 96, break_on_hyphens=False))
        for note in beside:
            print("\n" + textwrap.fill(note, 96, break_on_hyphens=False))
        print("\n" + textwrap.fill(NEEDS_NOTE, 96))
    if unknown:
        print(
            f"pkgpls: Debian also uses, unknown for {distro.id}: {' '.join(unknown)}",
            file=sys.stderr,
        )
    return 0


def _not_known(projects: Sequence[str]) -> str:
    named = ", ".join(map(_safe, projects[:MAX_NOT_KNOWN]))
    if more := len(projects) - MAX_NOT_KNOWN:
        named += f" and {more} more" if more > 0 else ""
    return (
        f"Not in pkgpls's map, so it cannot say whether they need a system package: {named}. Many"
        " need none; for the others, check their documentation or try the build."
    )


MAX_NOT_KNOWN = 12  # a lock file has hundreds, and most are pure Python
NEEDS_NOTE = (
    "From the recipes Debian builds them with, optional parts included. With a wheel or another"
    " ready binary, nothing here is needed: `pkgpls scan` reads what that one wants."
)


def _print_packages_for(wanted: str | None, names: Sequence[str]) -> int:
    if not wanted:
        raise UnknownDistro(
            f"this system is not supported, pass --distro ({', '.join(supported())})"
        )
    distro = find_distro(wanted)
    names = one_of_each(names, distro)
    found = {name: provider(name, distro) for name in names if not is_symbol_version(name)}
    packages = {package for package in found.values() if package}
    for package in sorted({package.partition("@")[0] for package in packages}):
        print(package)
    repositories = sorted({package.partition("@")[2] for package in packages} - {""})
    if repositories:
        print(f"pkgpls: these need {' and '.join(repositories)} enabled", file=sys.stderr)
    unknown = [name for name, package in found.items() if not package]
    _print_unknown(distro, unknown)
    return 1 if unknown else 0


NO_SUCH_PACKAGE = (
    "Not found: no release pkgpls knows has a package with this name and a library, header or"
    " program in it. Check where the name comes from, and do not install one that only looks"
    " like it."
)
ISSUES = "https://github.com/lucas-gonzales-dev/pkgpls/issues/new"


def _report_link(name: str, distro: Distro | None) -> str:
    """A wrong-package issue with the distro and the library filled in, for a gap no release
    fills. Nothing is sent: the person opens it, or not."""
    if is_symbol_version(name) or from_driver(name) or pip_packages(name):
        return ""
    if name.startswith("package:"):  # invented or misspelled more often than missing here
        return ""
    fields = {"template": "wrong-package.yml", "distro": distro.id if distro else ""}
    return f"{ISSUES}?{urlencode(fields | {'library': name})}"


def _print_unknown(distro: Distro, unknown: Sequence[str]) -> None:
    """On stderr, so that the packages on stdout can go straight to the package manager."""
    if unknown:
        names = " ".join(_safe(name) for name in unknown)
        print(f"pkgpls: no package known in {distro.id}: {names}", file=sys.stderr)
    for name in unknown:
        if note := _absent(name, distro, listing=True):
            print(f"pkgpls: {_safe(name)}: {note}", file=sys.stderr)
        elif not _elsewhere(name) and (link := _report_link(name, distro)):
            print(f"pkgpls: if a {distro.id} package has {_safe(name)}: {link}", file=sys.stderr)


def _elsewhere(name: str) -> dict[str, str]:
    """The other releases with it, release -> package."""
    releases = (find_distro(release) for release in supported())
    return {distro.id: found for distro in releases if (found := provider(name, distro))}


def _absent(name: str, distro: Distro, *, listing: bool) -> str:
    """Why a release lacks what others have, or "" if none have it.

    Without `listing` the caller shows the other releases itself.
    """
    others = _elsewhere(name)
    if not others or from_driver(name) or pip_packages(name):
        return ""
    family = name.partition("_")[0]
    if family == "GLIBC" and family not in distro.versions:
        note = f"Not in {distro.id}, which uses {distro.libc}."
    elif is_symbol_version(name) and family not in distro.versions:
        note = f"Not known for {distro.id}."
    elif is_symbol_version(name):
        note = f"Not in {distro.id}, which has {family} {distro.versions[family]}."
    elif other := instead(name, distro):
        note = (
            f"Not in {distro.id}, which has {other.library} ({other.package}): this was built"
            f" for {other.built_for} release. Use a build made for {distro.id}, or a release"
            " that ships it:"
        )
    else:
        note = f"Not in {distro.id}. These releases ship it:"
    if note.endswith(".") and listing:
        note += " These releases have it:"
    return f"{note} {', '.join(others)}." if listing else note


def _answers_report(
    answers: Mapping[str, Mapping[str, str]],
    elsewhere: Mapping[str, Mapping[str, str]],
    chosen: Distro | None,
) -> dict[str, object]:
    report: dict[str, object] = {}
    for name, by_distro in answers.items():
        entry: dict[str, object] = {
            distro: {"has": found.replace(" ", "_")}
            if is_symbol_version(name)
            else {
                "package": found.partition("@")[0],
                "install": find_distro(distro).install_command([found], unattended=True),
            }
            for distro, found in by_distro.items()
        }
        if pip := pip_packages(name):
            single = {"install": f"pip install {pip[0]}"} if len(pip) == 1 else {}
            entry["pip"] = {"packages": pip, **single}
        if from_driver(name):
            entry["nvidia_driver"] = DRIVER_ADVICE
        if others := elsewhere.get(name):
            entry["elsewhere"] = {
                release: found.partition("@")[0] for release, found in others.items()
            }
        if chosen and name in elsewhere and (other := instead(name, chosen)):
            entry["this_release_has"] = {"library": other.library, "package": other.package}
        if name.startswith("package:") and not entry:
            entry["note"] = NO_SUCH_PACKAGE
        report[name] = entry
    return report


def _print_answers(
    answers: Mapping[str, Mapping[str, str]],
    elsewhere: Mapping[str, Mapping[str, str]],
    chosen: Distro | None,
) -> None:
    for position, (name, found) in enumerate(answers.items()):
        title = in_words(name).removeprefix("the ") if is_module(name) else name
        print("\n" * bool(position) + _safe(title) + "\n")
        # elsewhere first: _absent reads every release's map, only needed when this one lacks it
        if chosen and elsewhere.get(name) and (note := _absent(name, chosen, listing=False)):
            print(textwrap.indent(textwrap.fill(note, 96), "  ") + "\n")
            found = elsewhere[name]
        releases: dict[tuple[str, str], list[str]] = {}
        for distro, package in found.items():
            family, _, release = distro.partition(":")
            releases.setdefault((family, package), []).append(release)
        rows = [(family, " ".join(r), package) for (family, package), r in releases.items()]
        if pip := pip_packages(name):
            rows.append(("pip", "", " or ".join(pip)))
        widths = [max((len(row[column]) for row in rows), default=0) for column in (0, 1)]
        for family, versions, package in rows:
            print(f"  {family:<{widths[0]}}  {versions:<{widths[1]}}  {_with_repository(package)}")
        if from_driver(name):
            print(textwrap.indent(textwrap.fill(DRIVER_ADVICE, 96), "  "))
        elif is_symbol_version(name):
            if not rows:
                print("  No release we know has it yet.")
            print("\n" + textwrap.fill(version_advice(name), 96))
        elif name.startswith("package:") and not rows:
            print(textwrap.indent(textwrap.fill(NO_SUCH_PACKAGE, 94), "  "))
        elif not rows:
            print("  Not found. It may belong to a project or a vendor, not to a distro.")
            if link := _report_link(name, chosen):
                print(f"  If a distro package has it, tell us: {link}")


def _print_command_for(wanted: str | None, names: Sequence[str], *, unattended: bool) -> None:
    if wanted:
        distro = find_distro(wanted)
        wanted_names = (name for name in names if not is_symbol_version(name))
        packages = {found for name in wanted_names if (found := provider(name, distro))}
        if packages:
            command = distro.install_command(packages, unattended=unattended)
            print(f"\nOn {distro.id}:\n\n{command}")
            if any(needs_system_python(name) for name in names):
                print("\n" + textwrap.fill(VIRTUALENV, 96))
    missing = [name for name in names if not (wanted and provider(name, find_distro(wanted)))]
    _print_pip([pip for name in missing if (pip := pip_packages(name))])


def _print_pip(choices: Sequence[Sequence[str]]) -> None:
    """One pip command, or how to choose when each CUDA release has its own wheel."""
    if not choices:
        return
    if all(len(choice) == 1 for choice in choices):
        print(f"\npip install {' '.join(sorted({choice[0] for choice in choices}))}")
    else:
        print(f"\n{CUDA_CHOICE}")


def _where(args: argparse.Namespace) -> int:
    _require(args.paths)
    arch = args.arch or host_arch()
    distros = [find_distro(name, arch) for name in supported()]
    results, verdicts = survey(args.paths, distros, arch=arch, ignore=args.ignore)
    if args.format == "json":
        report = [
            {
                "distro": verdict.distro.id,
                "runs": verdict.obstacle is None and not verdict.unpackaged,
                "obstacle": verdict.obstacle,
                "packages": verdict.packages,
                "not_packaged": verdict.unpackaged,
                "nvidia_driver": verdict.driver,
            }
            for verdict in verdicts
        ]
        print(json.dumps(report, indent=2))
    else:
        width = max(len(verdict.distro.id) for verdict in verdicts)
        for verdict in verdicts:
            answer, detail = "yes", " ".join(verdict.packages) or "nothing to install"
            if verdict.obstacle:
                answer, detail = "no", verdict.obstacle
            elif verdict.unpackaged:
                answer, detail = "maybe", f"not packaged: {_safe(' '.join(verdict.unpackaged))}"
            if verdict.driver and not verdict.obstacle:
                detail += ", and the NVIDIA driver"
            print(f"{answer:<5}  {verdict.distro.id:<{width}}  {detail}")
        if any(result.opened for result in results.values()):
            print("\nCode there also opens libraries by name. `pkgpls scan` lists them.")
    unreadable = {path for result in results.values() for path in result.unreadable}
    for path in sorted(unreadable):
        print(f"pkgpls: could not read {_safe(str(path))}", file=sys.stderr)
    return 0 if any(verdict.obstacle is None for verdict in verdicts) else 1


def _run(args: argparse.Namespace) -> int:
    _require(args.paths)
    checking = args.command == "check"
    wanted = host_distro_id() if checking else args.distro or host_distro_id()
    arch = host_arch() if checking else args.arch or host_arch()
    if wanted:
        distro = find_distro(wanted, arch)
    elif checking:
        # Missing libraries can still be found, only the package names are unknown.
        musl = any(Path("/lib").glob("ld-musl-*"))
        distro = Distro("alpine" if musl else "this system", {})
    else:
        raise UnknownDistro(
            f"this system is not supported, pass --distro ({', '.join(supported())})"
        )

    result = scan(args.paths, arch=arch, libc=distro.libc, ignore=args.ignore)
    if result.wrong_libc:
        other = "musl" if distro.libc == "glibc" else "glibc"
        print(
            f"pkgpls: these files are built for {other}, but {distro.id} uses {distro.libc}",
            file=sys.stderr,
        )
        return 1

    needs: Needs = {k: v for k, v in result.needs.items() if not distro.is_libc_package(k)}
    opened = _packaged(result.opened, distro)
    provided = dict(distro.versions)
    if checking:
        directories = library_directories()
        needs = find_missing(needs, arch=arch, directories=directories)
        opened = {name: f for name, f in opened.items() if not is_installed(name, directories)}
        provided |= host_versions(directories)
    too_new = find_too_new(result.versions, provided)
    opened = {name: files for name, files in opened.items() if name not in needs}
    # A named distro is for a Dockerfile or script, otherwise the command is for this machine.
    unattended = not checking and args.distro is not None
    packages = {distro.packages[lib] for lib in needs if lib in distro.packages}
    command = distro.install_command(packages, unattended=unattended) if packages else ""

    if args.format == "json":
        _print_json(distro, arch, result, needs, command, too_new, opened)
    elif args.format == "packages":
        for package in sorted(package.partition("@")[0] for package in packages):
            print(package)
        repositories = sorted({package.partition("@")[2] for package in packages} - {""})
        if repositories:
            print(f"pkgpls: these need {' and '.join(repositories)} enabled", file=sys.stderr)
        _print_unknown(distro, [library for library in needs if library not in distro.packages])
    else:
        _print_text(distro, result, needs, command, checking)
        if opened:
            print(
                "\nOpened by name at run time (Python code or dlopen), so they can be optional:\n"
            )
            rows = [(distro.packages[lib], lib, files) for lib, files in opened.items()]
            _print_table(sorted(rows))
            names = {package for package, _, _ in rows}
            print(f"\n{distro.install_command(names, unattended=unattended)}")
    if too_new and args.format != "json":
        out = sys.stdout if args.format == "text" else sys.stderr
        print(f"\nCannot run on {distro.id}, whatever is installed:\n", file=out)
        for symbol, files in too_new.items():
            offered = provided[symbol.partition("_")[0]]
            more = f" (+{len(files) - 1} more)" if len(files) > 1 else ""
            print(f"  {symbol}, has {offered}  {_safe(str(files[0]))}{more}", file=out)
    # A gate must not pass on files it could not look at.
    return 1 if too_new or (checking and (needs or result.unreadable)) else 0


def _packaged(opened: Needs, distro: Distro) -> dict[str, list[Path]]:
    """Give opened names their library. Those that the distro lacks are mostly for other systems."""
    found: dict[str, set[Path]] = {}
    for name, files in opened.items():
        library = distro.library_named(name)
        if library and not distro.is_libc_package(library):
            found.setdefault(library, set()).update(files)
    return {library: sorted(files) for library, files in found.items()}


def _print_json(
    distro: Distro,
    arch: str,
    result: ScanResult,
    needs: Needs,
    command: str,
    too_new: Needs,
    opened: Needs,
) -> None:
    def entries(libraries: Needs, files_key: str) -> list[dict[str, object]]:
        return [
            {"library": lib, "package": distro.package(lib), files_key: [str(f) for f in files]}
            for lib, files in libraries.items()
        ]

    report = {
        "distro": distro.id,
        "arch": arch,
        "scanned": result.scanned,
        "packages": sorted({package for lib in needs if (package := distro.package(lib))}),
        "install": command or None,
        "libraries": entries(needs, "needed_by"),
        "opened_by_name": entries(opened, "opened_by"),
        "too_new": [
            {"version": symbol, "needed_by": [str(file) for file in files]}
            for symbol, files in too_new.items()
        ],
        "skipped": {
            "other_arch": result.skipped_arch,
            "other_libc": result.skipped_libc,
            "unreadable": len(result.unreadable),
        },
    }
    print(json.dumps(report, indent=2))


def _print_text(
    distro: Distro, result: ScanResult, needs: Needs, command: str, checking: bool
) -> None:
    files = f"{result.scanned} native file{'s' * (result.scanned != 1)} scanned"
    known = [(distro.packages[lib], lib, needs[lib]) for lib in needs if lib in distro.packages]
    driver = [("", lib, needs[lib]) for lib in needs if from_driver(lib)]
    pip = {lib: pip_packages(lib) for lib in needs if lib not in distro.packages}
    unknown = [("", lib, needs[lib]) for lib in needs if lib not in distro.packages]
    unknown = [row for row in unknown if not from_driver(row[1]) and not pip[row[1]]]
    from_pip = [(" or ".join(pip[lib]), lib, needs[lib]) for lib in pip if pip[lib]]
    if not needs and not result.unreadable:
        answer = "Nothing is missing" if checking else "No system packages needed"
        print(f"{answer} on {distro.id} ({files}).")
    if known:
        verb = "Missing" if checking else "Needed"
        print(f"{verb} on {distro.id} ({files}):\n")
        _print_table(sorted(known))
        print(f"\n{command}")
    if from_pip:
        print(("\n" if known else "") + f"Not packaged by {distro.id}, but on PyPI:\n")
        _print_table(from_pip)
        _print_pip([row[0].split(" or ") for row in from_pip])
    if driver:
        print(("\n" if known or from_pip else "") + "From the NVIDIA driver:\n")
        _print_table(driver)
        print("\n" + textwrap.fill(DRIVER_ADVICE, 98))
    if unknown:
        blank = "\n" if known or from_pip or driver else ""
        print(f"{blank}Not packaged by {distro.id}, install from the vendor or --ignore:\n")
        _print_table(unknown)
        for _, library, _ in unknown:
            if note := _absent(library, distro, listing=True):
                print("\n" + textwrap.indent(textwrap.fill(f"{library}: {note}", 96), "  "))

    skipped = [
        (result.skipped_arch, "for another CPU"),
        (result.skipped_libc, "for another C library"),
    ]
    notes = [f"{count} {reason}" for count, reason in skipped if count]
    if notes:
        print(f"\nSkipped files: {', '.join(notes)}.")
    if result.unreadable:
        print("\nCould not read:\n")
        for path in result.unreadable:
            print(f"  {_safe(str(path))}")


def _print_table(rows: Sequence[tuple[str, str, list[Path]]]) -> None:
    cells = []
    for package, library, files in rows:
        more = f" (+{len(files) - 1} more)" if len(files) > 1 else ""
        cells.append((_with_repository(package), _safe(library), _safe(str(files[0])) + more))
    widths = [max(len(row[column]) for row in cells) for column in (0, 1)]
    for package, library, user in cells:
        print("  " + f"{package:<{widths[0]}}  {library:<{widths[1]}}  {user}".lstrip())


def _with_repository(package: str) -> str:
    """libzmq@EPEL -> libzmq (EPEL)"""
    name, _, repository = package.partition("@")
    return f"{name} ({repository})" if repository else name


# DBD::Sybase, alone between spaces and shorter than any line that is written here: a command to
# GitHub Actions begins its line with the colons, and those of such a name never do
_MODULE = re.compile(
    r"(?:(?<!\S)|(?<=\bcpan:))[A-Za-z]\w{0,19}(?:::[A-Za-z]\w{0,19}){1,3}(?![\w:])", re.ASCII
)


def _safe(text: str) -> str:
    """Names come from untrusted files: neutralise terminal escapes and CI log commands."""
    bad = "\N{REPLACEMENT CHARACTER}"
    text = "".join(char if char.isprintable() else bad for char in text)
    parts, at = [], 0
    for module in _MODULE.finditer(text):
        parts += [text[at : module.start()].replace("::", f"{bad}:"), module[0]]
        at = module.end()
    text = "".join(parts) + text[at:].replace("::", f"{bad}:")
    return text.replace("##[", f"{bad}#[")


def _version() -> str:
    from importlib.metadata import PackageNotFoundError, version  # slow, and rarely needed

    try:
        return version("pkgpls")
    except PackageNotFoundError:
        of_plugin = Path(__file__).parents[2] / ".claude-plugin" / "plugin.json"
        with contextlib.suppress(OSError, ValueError, KeyError):
            return f"{json.loads(of_plugin.read_text())['version']}, as it came with the plugin"
        return "(not installed)"


class _ShowVersion(argparse.Action):
    def __call__(self, parser: argparse.ArgumentParser, *_: object) -> None:
        show(sys.stdout)
        print(f"pkgpls {_version()}")
        parser.exit()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pkgpls",
        description="Find the system packages your project's native binaries need.",
        epilog=WHAT_IT_CHANGES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action=_ShowVersion, nargs=0, help="show it and exit")
    commands = parser.add_subparsers(dest="command", required=True)

    finder = commands.add_parser(
        "find", help="name the package behind an error, a library or a C header"
    )
    finder.add_argument(
        "text", nargs="+", help="an error message, a name such as openssl/ssl.h, or - to read a log"
    )
    finder.add_argument("--distro", help="only this one, for example debian:13")
    finder.add_argument("--format", choices=("text", "packages", "json"), default="text")
    finder.set_defaults(run=_find)

    needs = commands.add_parser(
        "needs", help="tell what projects need from the system to be built, before they fail"
    )
    needs.add_argument(
        "projects",
        nargs="+",
        help="a manifest or its folder (requirements.txt, Cargo.lock, Gemfile...), or names such as"
        " psycopg2 and crate:openssl-sys",
    )
    needs.add_argument("--distro", help="for example debian:13 (default: this system)")
    needs.add_argument("--format", choices=("text", "packages", "json"), default="text")
    needs.set_defaults(run=_needs)

    runner = commands.add_parser(
        "run",
        help="run a command, and with --install get the packages it lacks until it works: a pip"
        " install of all your projects at once, for example",
        epilog=RUN_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    runner.add_argument(
        "--install",
        action="store_true",
        help="install them (root, or sudo without a password), only from the distribution's own"
        " signed repositories; without it they are only named",
    )
    runner.add_argument("words", nargs="+", metavar="command", help="after --, for example pip")
    runner.set_defaults(run=_run_command)

    getter = commands.add_parser(
        "get",
        help="install packages of R, Perl, Ruby and Python so that they load: compiled by the"
        " distribution where it has them, and from source with what they need where it does not",
        epilog=GET_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    getter.add_argument("names", nargs="+", metavar="name", help="cran:, cpan:, gem: or pypi:NAME")
    getter.add_argument("--python", default="", help="for pypi: the one of a virtual environment")
    getter.add_argument(
        "--newest",
        action="store_true",
        help="take none from the distribution, whose releases can be older",
    )
    getter.add_argument(
        "--no-posit",
        action="store_true",
        help="compile the packages of R that the distribution does not have, in the place of taking"
        " those that Posit, the makers of RStudio, compiled. For when who asked named the sources"
        " and Posit is not among them",
    )
    getter.set_defaults(run=_get)

    waiter = commands.add_parser(
        "wait",
        help="wait for the `get`, `run --install` or package manager that is at work",
    )
    waiter.set_defaults(run=_wait)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("paths", nargs="+", type=Path, help="files or directories to read")
    common.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="GLOB",
        help="skip libraries or files that match (repeatable)",
    )
    target_arch = argparse.ArgumentParser(add_help=False)
    target_arch.add_argument(
        "--arch", help="CPU to look at, as in `uname -m` (default: this system)"
    )
    formats = argparse.ArgumentParser(add_help=False)
    formats.add_argument("--format", choices=("text", "packages", "json"), default="text")

    where = commands.add_parser(
        "where", parents=[common, target_arch], help="tell which distros can run these files"
    )
    where.add_argument("--format", choices=("text", "json"), default="text")
    where.set_defaults(run=_where)
    scanner = commands.add_parser(
        "scan",
        parents=[common, target_arch, formats],
        help="list the packages a distro must have installed",
    )
    scanner.add_argument(
        "--distro", help="for example debian:13, or alpine for the newest (default: this system)"
    )
    scanner.set_defaults(run=_run)
    checker = commands.add_parser(
        "check", parents=[common, formats], help="exit 1 if this system lacks something"
    )
    checker.set_defaults(run=_run)
    verifier = commands.add_parser(
        "verify",
        help="tell where this system's package manager would take packages from, and if signed",
    )
    verifier.add_argument("packages", nargs="+", help="package names, as find prints them")
    verifier.add_argument("--format", choices=("text", "json"), default="text")
    verifier.set_defaults(run=_verify)
    hooker = commands.add_parser(
        "hook", help="read a Claude Code tool result on stdin and name what it is missing"
    )
    hooker.set_defaults(run=_hook)
    server = commands.add_parser(
        "mcp", help="serve the commands to coding agents over the Model Context Protocol"
    )
    server.set_defaults(run=_serve)
    return parser


A_WHILE = 60  # seconds that one project took
ALL_AT_ONCE = "More projects to build? Give them all to pip in one command: it takes less time."
RUN_HELP = """\
Give pip all the projects in one command. They are built at the same time, one that fails does not
stop the others, and the end says which can be imported, with their compiled modules, and why the
others failed:

  pkgpls run --install -- /venv/bin/pip install --no-binary lxml,psycopg2 lxml psycopg2
  pkgpls run --install -- cpanm DBD::Pg XML::LibXML
  pkgpls run --install -- Rscript -e 'install.packages(c("curl", "xml2"), repos=...)'

The program itself is installed too, if it is missing. What matters is printed when it ends: wait
for that, without reading its log.
"""


WHAT_IT_CHANGES = """\
Only `get` and `run --install` change this system. The system packages that they install come from
the distribution's own signed repositories, and on Debian and Ubuntu apt is told to remove none.
`get` also installs the projects that you name, and what they depend on, from the distribution,
CRAN, Posit, CPAN, rubygems.org or PyPI, as apt, R, cpanm, gem and pip do by hand. Every command
that they run is in the log that they name.
"""

GET_HELP = """\
All in one command, whatever the language. Root, or sudo without a password, is needed:

  pkgpls get cran:RCurl cran:ncdf4 cpan:DBD::Pg gem:pg
  pkgpls get --python /venv/bin/python pypi:lxml pypi:psycopg2

System packages come only from the distribution's own signed repositories. The end has one line for
each: it was loaded just now, its version and where it came from, so it need not be loaded again.
When one loads and says itself that a part of it is not there, a line repeats it. An example of its
own help, or its own tests, is run too if it brings one that is short: its line says how that went.

What it does, so that its source need not be read: it asks the package manager which of them the
distribution has compiled, reads the sources of the others for the libraries and tools that they
want, installs all of that in one transaction without recommended packages, compiles the rest, and
loads each one. It removes nothing.

Packages of R that the distribution does not have come from CRAN as Posit, the makers of RStudio,
compiled them, where it did, and their lines say so. --no-posit or PKGPLS_NO_POSIT=1 compiles them.

With a folder in PKGPLS_CACHE, what was compiled is kept there for a week, for the next container
that has the same folder. Only you or root may be able to write in it, or it is not used.

In the last thirteen sets measured, 78 projects and four models, each against itself without pkgpls,
the cost in tokens was lower in 82 of the 85 rounds that used `get`, and at worst 46% higher.
docs/benchmark.md in the repository has each run, the sets before, and the goals that were lost.

It takes one to six minutes: run it in the foreground, with a limit of ten. It returns as soon as it
ends, and a fixed sleep beside it waits for longer.
"""


def _get(args: argparse.Namespace) -> int:
    from .get import NotAName, get, told  # only this command needs these
    from .kept import folder
    from .turns import in_turn, leave_out

    wanted = host_distro_id()
    if not wanted:
        raise UnknownDistro("this system is not supported")
    distro = find_distro(wanted)

    def work() -> int:
        got = get(
            args.names,
            distro,
            python=args.python,
            newest=args.newest,
            no_posit=args.no_posit,
            cache=folder(),
        )
        print("\n".join(_safe(as_called(line)) for line in told(got)))
        leave_out(
            [str(one) for one in got.wanted if one.error],
            [str(one) for one in got.wanted if not one.error],
        )
        return int(any(one.error for one in got.wanted))

    try:
        return in_turn(
            ["get", *args.names, args.python, str(args.newest), str(args.no_posit)], work
        )
    except NotAName as error:
        print(f"pkgpls: {error}", file=sys.stderr)
        return 2


def _wait(args: argparse.Namespace) -> int:
    from .hook import installing  # only this command needs them
    from .turns import LOOK, at_work, wait

    if not at_work() and (manager := installing()):
        while installing():
            time.sleep(LOOK)
        print(f"{manager} has ended. What it said is where its command sent it")
        return 0
    return wait()


def _run_command(args: argparse.Namespace) -> int:
    from .turns import in_turn  # only this command needs it

    if not args.install:
        return _run_and_report(args)
    return in_turn(args.words, lambda: _run_and_report(args))


def _run_and_report(args: argparse.Namespace) -> int:
    from .before import elsewhere  # only this command needs these
    from .needs import RECIPES
    from .runner import run, tail
    from .script import UNREAD, run_steps, script_of, steps_of

    wanted = host_distro_id()
    if not wanted:
        raise UnknownDistro("this system is not supported")
    distro = find_distro(wanted)
    script = script_of(args.words)
    steps = steps_of(script)
    report = run_steps(steps, lambda words: run(words, distro, install=args.install))
    if report is None:
        report = run(
            ["sh", "-c", script] if len(args.words) == 1 and script else args.words,
            distro,
            install=args.install,
        )
        if report.code and "--no-binary" in script:
            report.advice.append(UNREAD)
    if report.code and not report.failed:
        print("\n".join(map(_safe, tail(report))) + "\n")
    outcome = f"failed with {report.code}" if report.code else "worked"
    print(f"{outcome} after {report.rounds} rounds, {report.seconds:.0f} s, log {report.log}")
    if report.installed:
        print(f"installed: {' '.join(report.installed)}")
    if report.wanted:
        print(f"to install: {distro.install_command(report.wanted, unattended=True)}")
    if report.worked:
        print(f"one by one, worked: {_safe(' '.join(report.worked))}")
    if loads := [p for p in report.loads if p not in report.partial and p not in report.wants]:
        print(f"imported, with their compiled modules: {_safe(' '.join(loads))}")
    for project, lines in report.failed.items():
        print(f"one by one, failed: {_safe(project)}")
        if project not in report.not_packaged:
            print("\n".join(f"  {_safe(line)}" for line in lines))
    for project, error in report.not_loading.items():
        print(f"installed, but does not load: {_safe(project)}: {_safe(error.splitlines()[0])}")
    for project, module in report.wants.items():
        print(f"imported, but {_safe(module)}, which {_safe(project)} does not declare")
    for project, error in report.partial.items():
        print(f"installed, but without its compiled modules: {_safe(project)}: {_safe(error)}")
    for project, names in report.not_packaged.items():
        where = (f"{n} (packaged in {', '.join(elsewhere(n, distro) or [RECIPES])})" for n in names)
        print(
            f"{_safe(project)} is built with {', '.join(where)}. pkgpls knows of no such package in"
            f" {distro.id}"
        )
    if report.conflicts:
        print(f"the package manager did not install: {_safe(' '.join(report.conflicts))}")
    for check in report.refused:
        print(f"not installed, {check.verdict}: {_safe(check.package)} {_safe(check.detail)}")
    if report.code and report.unknown:
        print(f"missing, in no package known here: {_safe(' '.join(report.unknown))}")
    for advice in dict.fromkeys(report.advice):
        print(textwrap.fill(_safe(advice), 96, break_on_hyphens=False))
    if report.stopped:
        print(f"stopped: {_safe(report.stopped)}")
    if args.install and len(report.loads) == 1 and not report.code and report.seconds > A_WHILE:
        print(ALL_AT_ONCE)
    return report.code


def _verify(args: argparse.Namespace) -> int:
    checks = verify(args.packages)
    safe = all(check.verdict == OFFICIAL for check in checks)
    if args.format == "json":
        report = {
            "packages": [
                {key: value for key, value in vars(check).items() if value} for check in checks
            ],
            "all_official": safe,
        }
        print(json.dumps(report, indent=2))
        return 0 if safe else 1
    width = max(len(check.package) for check in checks)
    for check in checks:
        where = " ".join(part for part in (check.version, check.source) if part)
        if check.installed:
            where += f" (installed: {check.installed})"
        print(f"{_safe(check.package):<{width}}  {check.verdict:<11}  {_safe(where)}".rstrip())
        if check.detail:
            print(f"{'':<{width}}  {check.detail}")
    sys.stdout.flush()
    if not safe:
        print(
            "\nOnly official packages come from the distribution's own signed repositories.",
            file=sys.stderr,
        )
    return 0 if safe else 1


def _hook(_: argparse.Namespace) -> int:
    from .hook import main as run_hook

    return run_hook(sys.stdin)


def _serve(_: argparse.Namespace) -> int:
    from .mcp import serve  # only this command needs it

    serve(sys.stdin, sys.stdout)
    return 0
