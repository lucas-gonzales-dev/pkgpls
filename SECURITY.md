# Security

pkgpls parses files that may be hostile, and prints package names people paste into root shells.
Please report problems privately through "Report a vulnerability" in the Security tab.

In scope: code execution, hangs or memory exhaustion caused by a crafted file, an error message or
an MCP request; terminal or CI log injection through names in a file; and any way to get a wrong
or a malicious package name into the shipped maps or the printed commands.

## What pkgpls does and does not do

- It never installs or downloads anything, and never runs the files it reads. It prints commands;
  you or your agent run them, under your agent's permission settings.
- It reads files only to look at their ELF headers, and Python files only for library names.
- `verify` runs the package manager's own query commands (`apt-cache policy`, `dnf repoquery`,
  `apk policy`, `pacman -Si`, `zypper info`, `xbps-query`) as a list of words, never through a
  shell, and only with names that pass the package-name check. It needs no root and changes
  nothing. dnf and zypper may refresh their metadata from your configured repositories.
- The MCP server reads requests on stdin and answers on stdout. It opens no network port.
- The Claude Code hook reads the result of each shell command on stdin. It prints nothing unless
  the output is an error about something missing, and it never fails the command or the turn.
- The hook of the Claude Code and Codex plugins also reads each request that you send, on this machine, to see
  if it asks to install packages of R, Perl or Ruby by name. It then tells the agent of `pkgpls get` with
  those names. Otherwise it says nothing. It keeps nothing of the request and sends it nowhere.

## Threats and what stops them

| Threat | Defence |
|---|---|
| An agent invents a package name that an attacker has registered ("slopsquatting") | Every name pkgpls prints comes from an official distro index or from NVIDIA's wheels on PyPI. It prints nothing it has not found there. |
| A tampered map, on a mirror or in an installed copy, carries `foo; curl … \| sh` | Names are checked against `[A-Za-z0-9][A-Za-z0-9+._-]*` when the maps are built and again each time one is read. Anything else counts as not found. |
| A crafted ELF file or log hangs or crashes pkgpls | Bounded reads, a cap on tags and strings, regular expressions tested for linear time on hostile input, and fuzzing with Hypothesis. |
| Escape sequences or CI commands in file names rewrite the terminal or the log | Control characters in names are replaced before printing, and so are GitHub Actions commands. JSON output escapes them. |
| A runaway agent floods the MCP server | Requests are capped at 4 MiB of text and 256 paths. A malformed or deeply nested message gets an error, and the session goes on. |
| The package to install is real but comes from somewhere you did not mean: a PPA, a COPR, a mirror or a repository with signatures turned off | `verify` tells, for each package, the repository it would come from and whether its signatures are checked. The hook gives Claude an install command only when every package comes from the distribution's own signed repositories, and tells it to ask you about any other. |
| An installed package was tampered with in transit | The package manager checks each package's hash against an index signed by the distribution, and `verify` reports a repository where that check is off (`trusted=yes`, `gpgcheck=0`, `SigLevel = Never`) as unsigned. pkgpls does not scan packages with an antivirus: for packages signed by the distribution, the signature is the stronger check. |
| A crafted command output tricks the hook into another install | The hook reads only the error patterns pkgpls knows, maps them through the shipped maps, and prints names that pass the package-name check. Output from a container or another machine gets no command for this one. |
| The hook reads more of the session than it should | To know which release a log is from, it reads your last request in the agent's own record of the session, only looks for names of Linux releases in it, and stores and sends nothing. |
| A Python import is installed under its own name, which on PyPI is another project | The hook names the project that Debian packages for that import, and a name it does not know is not guessed. |
| A dependency of pkgpls is compromised | pkgpls has none at run time. The build backend is pinned. |
| The package on PyPI differs from this repository | Builds are reproducible: `python -m build` gives the same wheel, byte for byte. Each GitHub release names its commit and the hashes of its files. For now they are uploaded by hand, so PyPI has no attestations for them; the release workflow, which uses trusted publishing and adds them, is waiting for GitHub Actions to work again on this account. |
| A workflow leaks or misuses its token | Actions are pinned by commit, permissions are read-only by default, checkouts do not keep credentials, and the workflows pass [zizmor](https://docs.zizmor.sh). |
| The weekly map refresh brings in poisoned data | It only opens a pull request, which a maintainer reviews. Maps are built over HTTPS from the distros' own servers, and a map with too few libraries is refused. |

## Checking a release

Each GitHub release names the commit its PyPI files were built from. Build that commit and compare:

```bash
pip download pkgpls==0.5.9 --no-deps -d from-pypi
git clone https://github.com/lucas-gonzales-dev/pkgpls && cd pkgpls
git checkout <commit>  # the commit named in the release notes
python -m build && sha256sum dist/*.whl ../from-pypi/*.whl
```

The two hashes must match.
