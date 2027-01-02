<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/lucas-gonzales-dev/pkgpls/main/assets/logo-dark.svg">
    <img alt="pkgpls" src="https://raw.githubusercontent.com/lucas-gonzales-dev/pkgpls/main/assets/logo-light.svg" width="334">
  </picture>
</h1>

*pkgpls: therapy for your shared trauma.*

**Your AI agent stops guessing Linux packages.** When a command or a build fails for a
missing library, header, module or program, the agent gets the real package for that distro,
checked against the distribution's signed repositories, and installs it. Nobody pastes anything. By hand, paste the
error and get the package on 22 Linux releases at once, offline.

[![pkgpls MCP server on Glama](https://glama.ai/mcp/servers/lucas-gonzales-dev/pkgpls/badges/score.svg)](https://glama.ai/mcp/servers/lucas-gonzales-dev/pkgpls)

![An agent's command fails for libfuse.so.2; pkgpls names libfuse2t64, checks it comes from Ubuntu's signed archive, the agent installs it and the app runs; a repository with signatures off makes it ask first](https://raw.githubusercontent.com/lucas-gonzales-dev/pkgpls/main/assets/demo.gif)

## What's new

**0.5.9** puts the answer in the failed command's own output, in Claude Code, OpenAI's Codex and Google's
Antigravity. The hook reads the file that failed, without running it, and names all that it lacks and not
only the first: libraries, headers, programs of a shell script, Perl modules and Python imports. `import
ldap` is `python-ldap` on PyPI, where `ldap` is a placeholder. For a log of another system, it answers for
the release your request names. On a new task with four Python imports, six models of the three agents took
73 s instead of 112 s, with 31% fewer input tokens. On other new tasks it was a tie for GPT, and Claude
used more tokens: all of it is in [docs/benchmark.md](docs/benchmark.md). It also corrects the install line
of `gcc` on Debian, Ubuntu and Alpine, which came without the C library's headers.

**0.5.8** goes from naming the package to finishing the build.
`pkgpls run --install -- pip install --no-binary lxml lxml` runs a command, reads why it failed,
installs what it lacks from the distribution's own signed repositories, and repeats until it works
or nothing more can be done, in one call. `pkgpls needs requirements.txt` says what to install before anything fails. Of 74
Python projects drawn at random among conda-forge's that pip could not install on openSUSE, with
the compilers already there, pkgpls got 28. Of 9 drawn among the most downloaded ones, it got none. Both are in
[docs/benchmark.md](docs/benchmark.md#building-python-projects-from-source), with what is still
lost. It also corrects 44 wrong answers for headers of the C library on Alpine.

**0.5.7** makes agents spend fewer calls: `find_package` answers for this machine's release
when no distro is given, `verify_packages` says which packages are installed already, and the
tool descriptions ask for the whole output in one call. The agent hook can also ask a fast model
whether a command hit the error or only read it in a log, and stay quiet on the second: on 63
real firings it silenced 13 of the 24 false ones and none of the 39 that helped. Off unless you
turn it on (see "Optional: a second look by a fast model" below).

**0.5.6** answers `gcc-c++` for `-lstdc++` on Fedora, RHEL, Amazon Linux and openSUSE (found
rerunning Epic-Drytu's Go test), reads pkgconf's short `Package 'gdk-3.0' not found`, and starts
faster: the first `find --distro` of a session went from 1.7 s to 0.25 s on a cold disk. The
Gemini extension and the Claude Code plugin now start without uv. How much it helps agents:
[docs/benchmark.md](docs/benchmark.md).

**0.5.5** comes from a stranger's pull request: adjenk ran the PyPI build test on Fedora 45 and
wrote down each wrong answer, and all four are fixed (`cairo-gobject.h`, `-lltdl`, mysqlclient's
alternatives, M2Crypto). It also reads a package name the package manager no longer knows
(`E: Unable to locate package libasound2`) and gives this release's name for the same files
(`libasound2t64`), from apt, dnf, zypper, apk, pacman and xbps alike.

**0.5.3** is faster: `check` on PyQt6 went from 2.7 s to 1.0 s.

**0.5.2** tells a library that is missing from one that is installed with a version the build does
not take, and says so instead of naming the package you already have.

**0.5.1** reads far more failures, each measured by building from source in clean images:

- R, Python, npm, Ruby, Rust and Go packages, and Python itself, down to `_dbm` and `_gdbm`.
- Missing programs, such as `protoc: command not found`, and errors in 19 languages.
- ARM64, from the ARM64 index of 21 releases.
- `CXXABI` and `GCC` symbol versions, besides GLIBC and GLIBCXX: the same verdict as `ldd` 5280
  times out of 5280.
- Cursor and VS Code in one click, a Gemini CLI extension and a pre-commit hook.

Update with `pipx upgrade pkgpls`. Everything is in the
[changelog](https://github.com/lucas-gonzales-dev/pkgpls/blob/main/CHANGELOG.md).

## Thank you

pkgpls gives better answers because of people who ran it where its author had not:

- **[adjenk](https://github.com/adjenk)** ran the build tests of Python on Fedora and openSUSE
  Tumbleweed, of Rust and Go on Tumbleweed and of Ruby on Alpine
  ([#17](https://github.com/lucas-gonzales-dev/pkgpls/pull/17),
  [#26](https://github.com/lucas-gonzales-dev/pkgpls/pull/26),
  [#30](https://github.com/lucas-gonzales-dev/pkgpls/pull/30),
  [#31](https://github.com/lucas-gonzales-dev/pkgpls/pull/31),
  [#32](https://github.com/lucas-gonzales-dev/pkgpls/pull/32)).
- **[Epic-Drytu](https://github.com/Epic-Drytu)** brought the build tests of Go, npm, Ruby and R to
  Fedora and Alpine, and made the dev container feature
  ([#16](https://github.com/lucas-gonzales-dev/pkgpls/pull/16),
  [#18](https://github.com/lucas-gonzales-dev/pkgpls/pull/18),
  [#19](https://github.com/lucas-gonzales-dev/pkgpls/pull/19),
  [#23](https://github.com/lucas-gonzales-dev/pkgpls/pull/23),
  [#24](https://github.com/lucas-gonzales-dev/pkgpls/pull/24)).

There is room for you here: paste the log of a build that pkgpls could not read in
[#29](https://github.com/lucas-gonzales-dev/pkgpls/issues/29), or pick a
[good first issue](https://github.com/lucas-gonzales-dev/pkgpls/contribute).

## With an AI agent

With the Claude Code plugin, nobody pastes an error. When a command Claude runs fails because a
library, a header, a module or a program is missing, the plugin's hook reads the output, names the package for
this machine's release and checks where the package manager would take it from. Claude gets the
verdict and the install command, installs the package, asking you as your permission settings say,
and runs the command again.

```bash
claude plugin marketplace add lucas-gonzales-dev/pkgpls
claude plugin install pkgpls@pkgpls
```

The plugin brings pkgpls with it and needs only Python 3.10 or newer. To use the command yourself too, add
`pipx install pkgpls`; then the plugin uses that one.

Or inside Claude Code: `/plugin install pkgpls --marketplace lucas-gonzales-dev/pkgpls`.

What Claude reads after `./MyApp.AppImage` fails on Ubuntu 24.04:

```text
pkgpls read this command's output: libfuse.so.2 is missing.
On ubuntu:24.04: libfuse.so.2 is in libfuse2t64.
Where the package manager would take them from:
- libfuse2t64 official 2.9.9-8.1build1 from http://archive.ubuntu.com/ubuntu noble/universe (Ubuntu archive, signatures checked by apt)
They come from the distribution's own signed repositories. Install them with:
sudo apt-get install -y --no-remove --no-install-recommends libfuse2t64
and then run the command that failed again.
If sudo asks for a password, which you cannot type, show the user this install line, ask them to run it in a terminal, and run the failing command again once they have.
```

Only packages from the distribution's own signed repositories get an install command. For one from
a PPA, a COPR or another added repository, or from a repository whose signatures are off, Claude is
told to ask you first. Where `sudo` asks for a password, Claude cannot type it: it shows you the
line to run, then tries again. As root, in a container or a dev container, the loop needs no one.
The hook installs nothing itself, needs no root, and adds about 0.08 s to a
command whose output is not such an error. Output from `docker run`, `ssh` and the like gets no
command for this machine.

**Optional: a second look by a fast model.** Output that only quotes errors, such as an old log,
test data or a transcript being read, can make the hook speak when nothing is missing here. A
"System 1" classifier, such as [TypeSafe](https://typesafe.ai)'s Jev or a model you serve with
vLLM's `/v1/systemone` API, can tell the two apart before the hook answers. It is off unless you
set it, because it sends the command and the end of its output to that server:

```bash
mkdir -p ~/.config/pkgpls && cat >> ~/.config/pkgpls/gate.env <<'EOF'
PKGPLS_GATE_URL=https://api.typesafe.ai/v1/systemone
TYPESAFE_API_KEY=your-key
EOF
chmod 600 ~/.config/pkgpls/gate.env
```

On 63 real firings of the hook in agent sessions, labelled by hand, 24 were noise. With Jev it
kept all 39 that helped and stayed quiet on 13 of the 24, adding 0.2 s only when it was about to
speak. It only ever silences the hook, only when the model is at least 0.7 sure, and any failure
or a reply later than 3 s leaves the hook as it was. A model on this machine
(`PKGPLS_GATE_URL=http://127.0.0.1:8000/v1/systemone`, `PKGPLS_GATE_MODEL=...`) needs no key and
sends nothing out.

The whole loop, from the failure to the program running, was tested in clean images of Ubuntu
24.04, Debian 13, Fedora 45, AlmaLinux 9, Alpine 3.25, Arch, openSUSE Tumbleweed and Void.

Cursor, Codex, Gemini CLI, VS Code and Claude Desktop use the MCP server. One click, with
[uv](https://docs.astral.sh/uv/) installed (the buttons run `uvx pkgpls mcp`):

[![Install in Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=pkgpls&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJwa2dwbHMiLCJtY3AiXX0%3D)
[![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_pkgpls-0098FF?logo=visualstudiocode&logoColor=white)](https://vscode.dev/redirect/mcp/install?name=pkgpls&config=%7B%22name%22%3A%22pkgpls%22%2C%22type%22%3A%22stdio%22%2C%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22pkgpls%22%2C%22mcp%22%5D%7D)

Or by hand: see [Coding agents](#coding-agents).

## By hand

A missing shared library, C header, pkg-config module, program or GLIBC version: `pkgpls` names the
package that each distro ships it in, and the command to install it.

```console
$ pkgpls find "ImportError: libGL.so.1: cannot open shared object file: No such file or directory"
libGL.so.1

  alpine       3.24 3.25                mesa-gl
  amazonlinux  2023                     libglvnd-glx
  arch                                  libglvnd
  debian       11 12 13                 libgl1
  fedora       44 45                    libglvnd-glx
  opensuse     15.6 16.0 16.1           libglvnd
  rhel         8 9 10                   libglvnd-glx
  tumbleweed                            libglvnd
  ubuntu       20.04 22.04 24.04 26.04  libgl1
  void                                  libglvnd
  wolfi                                 libglvnd

On ubuntu:24.04:

apt-get install --no-install-recommends libgl1
```

Better still, ask before it breaks:

| Question | Command |
|---|---|
| What is this error asking me to install? | `pkgpls find "<error>"` |
| What does this failed build need? | `pip install . 2>&1 \| pkgpls find -` |
| Where will this program run? | `pkgpls where ./app` |
| What goes in my Dockerfile? | `pkgpls scan .venv --distro debian:13` |
| Is this machine or image complete? | `pkgpls check .venv` |
| Where would this package come from, and is it signed? | `pkgpls verify libfuse2t64` |

## Install

```bash
pipx install pkgpls
```

Python 3.10 or newer, no dependencies, about 15 MB. It works offline, because the package maps ship
with it. For Claude Code, add the plugin too: see [With an AI agent](#with-an-ai-agent).

## Why

`pip install` succeeds. The image builds. Then the first import fails in production, because a
compiled file wants a system library that nobody mentioned. Or there is no wheel for your platform,
and the build stops at `fatal error: libpq-fe.h: No such file or directory`. pip, npm and cargo
cannot install those, and do not tell you which package would.

The error names a file, not a package, and every distro names the package differently. So you search
the web, guess, rebuild, and meet the next missing one. Coding agents do the same loop, only faster.

Nobody needs to guess. Every binary lists what it needs, and every distro publishes which package has
it. `pkgpls` joins the two.

## Use

### `find`: what does this error want?

It reads the errors of the loader, `ldd`, GCC, Clang, `ld`, pkg-config, CMake, autoconf, Meson,
Cargo, Go, R, pip, npm and Ruby gem builds, and the shell's `command not found`, in English or in 18 other languages
(`comando não encontrado`, `erro fatal`). Give it a whole log: when the log has an error, only what the error names counts.

```console
$ pip install psycopg2 2>&1 | pkgpls find -
pg_config

  alpine       3.24 3.25                libpq-dev
  amazonlinux  2023                     libpq-devel
  arch                                  postgresql-libs
  debian       11 12 13                 libpq-dev
  fedora       44 45                    libpq-devel
  opensuse     15.6 16.0 16.1           postgresql-devel
  rhel         8 9 10                   libpq-devel
  tumbleweed                            postgresql-devel
  ubuntu       20.04 22.04 24.04 26.04  libpq-dev
  void                                  postgresql-libs-devel
  wolfi                                 postgresql-19-dev

On debian:13:

apt-get install --no-install-recommends libpq-dev
```

With `libpq-dev` installed, psycopg2 builds. CMake works the same way:

```console
$ cmake -B build 2>&1 | pkgpls find - --distro fedora:45
cmake:ZLIB

  fedora  45  zlib-ng-compat-devel

On fedora:45:

dnf install -y zlib-ng-compat-devel
```

What a language or a framework loads by name is not a library or a header, and has a package too:

```console
$ pkgpls find --distro fedora:45 "Can't locate FindBin.pm in @INC"
Perl module FindBin

  fedora  45  perl-FindBin

On fedora:45:

dnf install -y perl-FindBin
```

The same for PHP extensions, LaTeX styles, GObject typelibs (`Namespace Gtk not available for
version 4.0`), GStreamer elements, Fortran modules, Erlang applications, GSettings schemas and
PostgreSQL extensions. Of Python modules, only those that come with the system (`gi`, `apt`,
`tkinter`...): for `requests` the answer is pip, and pkgpls says nothing. Alpine, Wolfi and Void
publish no list of files, so there it knows little more than Perl modules and PHP extensions.

Names work too: `libGL.so.1`, `openssl/ssl.h`, `cairo.pc`, `-lz`, `pg_config`, `cmake:Qt6`,
`GLIBC_2.38`, and a program as `bin:protoc`.
Packages from a repository that is off by default say so, and the command turns it on:

```console
$ pkgpls find sodium.h --distro rockylinux:9
sodium.h

  rhel  9  libsodium-devel (EPEL)

On rhel:9:

dnf install -y epel-release && dnf install -y --enablerepo=crb libsodium-devel
```

In a script, `--format packages` prints only the names, and `--format json` adds the command for
each distro.

GPU libraries are not all a distro's business. The CUDA libraries come as wheels on PyPI, one per
CUDA release. pkgpls lists the libraries inside NVIDIA's wheels:

```console
$ pkgpls find "ImportError: libcudnn.so.9: cannot open shared object file"
libcudnn.so.9

  arch           cudnn
  ubuntu  26.04  nvidia-cudnn
  pip            nvidia-cudnn-cu11 or nvidia-cudnn-cu12 or nvidia-cudnn-cu13

Take the wheels for the CUDA release your framework was built for. For PyTorch:
python -c 'import torch; print(torch.version.cuda)'
```

`libcuda.so.1` and the other libraries of the NVIDIA driver are never matched to a package: they
must match the kernel module, and a wrong one can take the display down. pkgpls says where they
come from instead, and in a container that is `--gpus all` with the NVIDIA Container Toolkit.

The loader stops at the first missing library, so a browser or a game engine fails twenty times in
a row. `scan` reads every file at once:

```console
$ pkgpls scan ~/.cache/ms-playwright --format packages
alsa-lib
at-spi2-atk
...
```

Renamed packages are a trap too. On Ubuntu 24.04 an AppImage asks for `libfuse.so.2`, and the
`libfuse2` that most guides name no longer exists:

```console
$ ./app.AppImage 2>&1 | pkgpls find - --distro ubuntu:24.04 --format packages
libfuse2t64
```

pyenv and asdf build Python from source, and a module whose library is missing is left out. Give
`find` what pyenv or `configure` printed:

```console
$ ./configure | pkgpls find - --distro debian:13 --format packages
libbz2-dev
libffi-dev
libgdbm-compat-dev
...
```

A library can also be there and be the wrong version. Installing it again would change nothing, so
no package is named:

```console
$ ./configure 2>&1 | pkgpls find -
This build needs glib-2.0 >= 2.990, and 2.84.4 is installed. Installing its package again
changes nothing unless the release has an update. Otherwise build a version of the project that
accepts 2.84.4, use a release with a glib-2.0 that fits, or build glib-2.0 from source.
```

Some libraries are gone from newer releases. Then no package will do, and pkgpls says so instead
of sending you to a search:

```console
$ pkgpls find libssl.so.1.1 --distro ubuntu:24.04
libssl.so.1.1

  Not in ubuntu:24.04, which has libssl.so.3 (libssl3t64): this was built for an older release.
  Use a build made for ubuntu:24.04, or a release that ships it:

  debian    11     libssl1.1
  opensuse  15.6   libopenssl1_1
  rhel      8      openssl-libs
  rhel      9      compat-openssl11
  ubuntu    20.04  libssl1.1
  void             libssl1.1
```

### `needs`: what will this project want?

Before the first failure: give it a manifest, a folder or names, and it says what to install to build
them from source.

```console
$ pkgpls needs requirements.txt --distro fedora:45
To build them from source on fedora:45:

  pypi:psycopg2  libpq-devel
  pypi:lxml      libxml2-devel libxslt-devel zlib-ng-compat-devel

dnf install -y libpq-devel libxml2-devel libxslt-devel pkgconf-pkg-config zlib-ng-compat-devel
```

It reads `requirements.txt`, `pyproject.toml`, `uv.lock`, `poetry.lock`, `Cargo.lock`,
`Gemfile.lock`, `package.json`, `go.mod`, R's `DESCRIPTION`, `cpanfile` and `.cabal` files, and
names such as `psycopg2` or `crate:openssl-sys`. The answers come from the recipes Debian builds
those projects with, so they include optional parts, and a project Debian does not have is not known.
With a ready wheel none of it is needed.

### `get`: say what you want, not how

```bash
pkgpls get cran:RCurl cpan:DBD::Pg gem:pg
pkgpls get --python /venv/bin/python pypi:lxml pypi:python-ldap
```

What the distribution has compiled is taken from it, in one transaction for all languages. The rest is
installed from CRAN, CPAN, rubygems.org or PyPI, with what its build needs. Then each one is loaded, and
the end has one line for each: its version, where it came from, and that it loads. One that the
distribution has and does not load is repaired, or else compiled.

- The distribution's release can be older. `--newest` takes none from it, and `run` never replaces what
  its command asks for.
- Packages of R that the distribution does not have come from CRAN as
  [Posit](https://packagemanager.posit.co), the makers of RStudio, compiled them for your system: Debian 11 to
  13, Ubuntu, RHEL 8 to 10 and openSUSE 15.6. That is neither CRAN nor your distribution, so their lines say
  "compiled by Posit", and `--no-posit` or `PKGPLS_NO_POSIT=1` compiles them here. One that does not load is
  compiled from CRAN.
- When the newest release of a package of R or a gem wants a newer R or Ruby than yours, the last one that does
  not is installed. When it does not build here, the last of the series before it is tried once. The line says so.
- With a folder in `PKGPLS_CACHE`, what was compiled is kept there for a week, and the next container with the
  same folder, distribution release and language takes it from there, and says from which day it is. Who can
  write in that folder can put programs in your system, so one that others can write to is not used.
- A Ruby, Perl or R of your own (rbenv, plenv) does not see the distribution's packages, so for them
  everything comes from the language's own index.
- CPAN modules are installed without running their own tests, which can take longer than all the rest.

### `run`: build it, and install what it lacks

One command in place of the usual circle of build, read the error, install, build again:

```bash
pkgpls run --install -- pip install --no-binary lxml,psycopg2 lxml psycopg2
```

It installs what the recipes and the source of each project ask for, runs the command, reads what
failed, installs what that names, and repeats until it works. Several projects are built at the same
time, as many as the processors and the free memory allow. One that cannot be built does not hold
the others back, and each is imported at the end, because a build that passed is not yet one that
works. The report is short, and says which failed and why. A plain script works too:
`pkgpls run --install -- sh -c "python3 -m venv v && v/bin/pip install ..."`.

- Without `--install` it installs no system package. It names what is missing.
- With it, system packages come only from the distribution's own signed repositories, as root or with
  a `sudo` that asks for no password.
- When a project needs an older Cython, setuptools or compiler flag, that goes to its build alone,
  from PyPI. When its newest release does not compile here and the command names no version, an older
  release is tried. The report says both.
- It knows the most about pip. Other commands are run, read and repeated in the same way, without
  the reading of sources.

### `where`: will it run there?

`version 'GLIBC_2.38' not found` cannot be fixed by installing something, and neither can
`CXXABI_1.3.15` (libstdc++) or `GCC_14.0.0` (libgcc_s), so it is better to know before you ship:

```console
$ pkgpls where /usr/bin/ssh   # from Ubuntu 24.04
no     alpine:3.24       built for glibc
no     alpine:3.25       built for glibc
no     amazonlinux:2023  needs GLIBC_2.38, has 2.35
maybe  arch              not packaged: libselinux.so.1
no     debian:11         needs GLIBC_2.38, has 2.31
no     debian:12         needs GLIBC_2.38, has 2.36
yes    debian:13         libgssapi-krb5-2 libselinux1 libssl3t64 zlib1g
yes    fedora:44         krb5-libs libselinux openssl-libs zlib-ng-compat
yes    fedora:45         krb5-libs libselinux openssl3-libs zlib-ng-compat
yes    opensuse:15.6     krb5 libopenssl3 libselinux1 libz1
yes    opensuse:16.0     krb5 libopenssl3 libselinux1 libz1
yes    opensuse:16.1     krb5 libopenssl3 libselinux1 libz1
no     rhel:8            needs GLIBC_2.38, has 2.28
no     rhel:9            needs GLIBC_2.38, has 2.35
yes    rhel:10           krb5-libs libselinux openssl-libs zlib-ng-compat
yes    tumbleweed        krb5 libopenssl3 libselinux1 libz1
no     ubuntu:20.04      needs GLIBC_2.38, has 2.31
no     ubuntu:22.04      needs GLIBC_2.38, has 2.35
yes    ubuntu:24.04      libgssapi-krb5-2 libselinux1 libssl3t64 zlib1g
yes    ubuntu:26.04      libgssapi-krb5-2 libselinux1 libssl3t64 zlib1g
yes    void              libcrypto3 libselinux mit-krb5-libs zlib
yes    wolfi             krb5-libs libcrypto3 libselinux zlib
```

`yes` comes with the packages to install, `no` with the reason, and `maybe` with the libraries that
the distro does not package.

### `scan`: what does that distro need?

```console
$ pkgpls scan .venv --distro fedora:45
Needed on fedora:45 (1 native file scanned):

  libgcc     libgcc_s.so.1   .venv/lib/python3.12/site-packages/pyodbc.cpython-312-x86_64-linux-gnu.so
  libstdc++  libstdc++.so.6  .venv/lib/python3.12/site-packages/pyodbc.cpython-312-x86_64-linux-gnu.so
  unixODBC   libodbc.so.2    .venv/lib/python3.12/site-packages/pyodbc.cpython-312-x86_64-linux-gnu.so

dnf install -y libgcc libstdc++ unixODBC
```

In a script, take only the names:

```bash
apt-get install -y --no-remove $(pkgpls scan .venv --distro debian:13 --format packages)
```

Code that loads a library by name does not declare it anywhere: Python with `ctypes` or `cffi`,
and native files that call `dlopen`, as SDL does for X11, Wayland and OpenGL. `scan` reads those
names too and lists them apart, because the code may only try them. In a native file, only one
that imports `dlopen` is read, and only names a distro packages count; a library the wheel
already bundles, even renamed by auditwheel, does not:

```console
$ pkgpls scan .venv --distro debian:13
Needed on debian:13 (36 native files scanned):

  libgcc-s1   libgcc_s.so.1   .venv/lib/python3.12/site-packages/pillow.libs/libavif-c6062d5f.so.16.4.2 (+1 more)
  libstdc++6  libstdc++.so.6  .venv/lib/python3.12/site-packages/pillow.libs/libavif-c6062d5f.so.16.4.2 (+1 more)
  zlib1g      libz.so.1       .venv/lib/python3.12/site-packages/PIL/_imaging.cpython-312-x86_64-linux-gnu.so (+3 more)

apt-get install -y --no-remove --no-install-recommends libgcc-s1 libstdc++6 zlib1g

Opened by name at run time (Python code or dlopen), so they can be optional:

  libfontconfig1       libfontconfig.so.1       .venv/lib/python3.12/site-packages/weasyprint/text/ffi.py
  libglib2.0-0t64      libgobject-2.0.so.0      .venv/lib/python3.12/site-packages/weasyprint/text/ffi.py
  libharfbuzz-subset0  libharfbuzz-subset.so.0  .venv/lib/python3.12/site-packages/weasyprint/text/ffi.py
  libharfbuzz0b        libharfbuzz.so.0         .venv/lib/python3.12/site-packages/weasyprint/text/ffi.py
  libpango-1.0-0       libpango-1.0.so.0        .venv/lib/python3.12/site-packages/weasyprint/text/ffi.py
  libpangoft2-1.0-0    libpangoft2-1.0.so.0     .venv/lib/python3.12/site-packages/weasyprint/text/ffi.py

apt-get install -y --no-remove --no-install-recommends libfontconfig1 libglib2.0-0t64 libharfbuzz-subset0 libharfbuzz0b libpango-1.0-0 libpangoft2-1.0-0
```

`check` reports those that are missing, but does not fail for them.

A directory includes plugins that you may never use. Point at one file to follow only what it loads:
an application that imports `QtWidgets` needs 12 packages on Debian 13, against 72 for all of PyQt6.

### `check`: stop a broken image at build time

It looks at the system it runs on and exits 1 when something is missing:

```dockerfile
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends git libodbc2
RUN pip install pyodbc
RUN pip install pkgpls && pkgpls check /usr/local/lib/python3.13/site-packages
```

### pre-commit

The same check before each commit, on the paths in `args` (a virtualenv, a build directory, a
binary), with [pre-commit](https://pre-commit.com):

```yaml
repos:
  - repo: https://github.com/lucas-gonzales-dev/pkgpls
    rev: v0.5.9
    hooks:
      - id: pkgpls-check
        args: [.venv]
```

### GitHub Actions

The report also goes to the job summary:

```yaml
- uses: lucas-gonzales-dev/pkgpls@v0.5.9
  with:
    paths: .venv
    distro: debian:13
```

### Dev container

The [Dev Container Feature](https://containers.dev/implementors/features/) under
`devcontainer-features/src/pkgpls` installs `pkgpls` (and its Claude Code plugin when the `claude`
CLI is present).

`ghcr.io/lucas-gonzales-dev/features/pkgpls:0` is not on ghcr.io yet (referencing it today will
fail to build). Until it is published, copy `devcontainer-features/src/pkgpls` into your project's
`.devcontainer/` folder — the spec only allows local Feature paths inside `.devcontainer/` — and
add it to `devcontainer.json`:

```json
{
  "features": {
    "./pkgpls": {
      "version": "latest",
      "installClaudePlugin": true
    }
  }
}
```

Once published, it can be referenced directly from ghcr.io:

```json
{
  "features": {
    "ghcr.io/lucas-gonzales-dev/features/pkgpls:0": {
      "version": "latest",
      "installClaudePlugin": true
    }
  }
}
```

### Coding agents

Agents other than Claude Code get the same through MCP (the Claude Code plugin includes it). `pkgpls mcp` is a
[Model Context Protocol](https://modelcontextprotocol.io) server with five tools: `find_package`,
`needs_before_build`, `verify_packages`, `scan_files` and `where_runs`. Its instructions tell the agent to call
`find_package` itself when a command fails, to install only official packages, and to ask before
any other. The tools only read: installing stays with the agent and you.

Claude Code without the plugin:

```bash
claude mcp add pkgpls -- pkgpls mcp
```

Codex, with the hooks and the MCP server:

```bash
codex plugin marketplace add lucas-gonzales-dev/pkgpls && codex plugin add pkgpls@pkgpls
```

The hooks are the part that matters: in our runs the GPT models used the MCP server when asked to, but
did not call it on their own. One names the package in the output of the command that failed, the other
stops an install of a name that does not exist before it runs. They use the `pkgpls` that you installed, or
else the one that the plugin brings. Codex asks you to review new hooks before they run: type `/hooks`.
A third one reads your request, here and nowhere else: when it asks to install packages of R, Perl or Ruby by
name, the agent is told of the `pkgpls get` that does it before it starts by hand.

What it costs: the instructions and the five tools are some 5,600 characters, about 1,400 tokens in each
conversation. An agent that loads the tools only when it needs them pays some 300 at the start.

Cursor and VS Code in one click (needs [uv](https://docs.astral.sh/uv/)):

[![Install in Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=pkgpls&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJwa2dwbHMiLCJtY3AiXX0%3D)
[![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_pkgpls-0098FF?logo=visualstudiocode&logoColor=white)](https://vscode.dev/redirect/mcp/install?name=pkgpls&config=%7B%22name%22%3A%22pkgpls%22%2C%22type%22%3A%22stdio%22%2C%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22pkgpls%22%2C%22mcp%22%5D%7D)

Google's Antigravity, with the hook and the MCP server, from a clone of this repository:

```bash
agy plugin install .
```

Gemini CLI, as an extension (MCP server and instructions, needs uv):

```bash
gemini extensions install https://github.com/lucas-gonzales-dev/pkgpls
```

Cursor (`.cursor/mcp.json`), Gemini CLI without the extension (`~/.gemini/settings.json`) and
Claude Desktop:

```json
{ "mcpServers": { "pkgpls": { "command": "pkgpls", "args": ["mcp"] } } }
```

VS Code (`.vscode/mcp.json`):

```json
{ "servers": { "pkgpls": { "type": "stdio", "command": "pkgpls", "args": ["mcp"] } } }
```

It is also safer than letting the agent guess. A guessed name can be one that an attacker has
registered, which is how slopsquatting works; every name pkgpls gives comes from an official distro
index. See [SECURITY.md](https://github.com/lucas-gonzales-dev/pkgpls/blob/main/SECURITY.md) for
the other defences.

It speaks the stateless protocol of 2026-07-28 and the earlier ones with an `initialize` step, and
is tested with the official MCP SDK in both. Agents without MCP can use the command line. Put this
in your `AGENTS.md` or `CLAUDE.md`:

```markdown
When a shared library, a C header, a pkg-config module, a program or a GLIBC version is missing, do
not guess the package and do not ask me to paste the error. Pipe the output to
`pkgpls find - --format json`, then run `pkgpls verify <packages> --format json`. Install the
packages it calls official, run the command again, and ask me before installing any other. Before
you write the system packages of a Dockerfile, run
`pkgpls scan <virtualenv or binary> --distro <base image> --format json`.
```

<!-- mcp-name: io.github.lucas-gonzales-dev/pkgpls -->

### Reference

Files and directories can be mixed: virtualenvs, `node_modules`, unpacked releases.

| Option | Commands | Meaning |
|---|---|---|
| `--distro NAME[:VERSION]` | `find` `scan` | One target. Without a version, the newest |
| `--arch ARCH` | `where` `scan` | Target CPU, as printed by `uname -m`. Default: this system |
| `--ignore GLOB` | `where` `scan` `check` | Skip matching libraries or files. Repeatable |
| `--format text\|json` | all | `find`, `scan` and `check` also have `packages` |

| Exit code | Meaning |
|---|---|
| 0 | The answer is good: found, it can run, nothing is missing |
| 1 | It is not: a name nobody packages, a release too old, something missing or unreadable |
| 2 | Wrong arguments, or the report could not be written |

## Distros

| | Releases |
|---|---|
| Debian | 11, 12, 13 |
| Ubuntu | 20.04, 22.04, 24.04, 26.04 |
| Fedora | 44, 45 |
| RHEL, Rocky, AlmaLinux, CentOS Stream, Oracle | 8, 9, 10 |
| Amazon Linux | 2023 |
| openSUSE | Leap 15.6, 16.0, 16.1 and Tumbleweed |
| Alpine | 3.24, 3.25 |
| Arch, Void (glibc), Wolfi and Chainguard | rolling |

Linux Mint, Pop!\_OS, Manjaro and other derivatives are recognised by the base they declare. On the
RHEL family, packages that are only in CRB or EPEL are marked as such, and on Amazon Linux those in
SPAL, Amazon's supplementary repository. The kernel version does not
matter, because these libraries do not depend on it.

Yours is missing? [It is often a few lines](https://github.com/lucas-gonzales-dev/pkgpls/blob/main/CONTRIBUTING.md#a-distro-is-missing).

## Can I trust the answer?

It was compared with the systems themselves:

- **Agents, with and without the plugin.** Six tasks on an Ubuntu 24.04 desktop, each given to
  Claude Code in Portuguese as a user would ("run app.py; if it fails, give me one command that
  installs what it needs"): three libraries renamed for 64-bit time, a Makefile with four C
  libraries, `libaio.so.1` and `libssl.so.1.1`, which no package of 24.04 has, three desktop
  libraries, and install lines for a binary on Debian 12, Fedora 45 and openSUSE Leap 16.0. Each
  answer was checked against the package indexes:

  | Model | With pkgpls | Without |
  |---|---|---|
  | Opus 5.5 | 6 of 6 | 5 of 6: ran out of time downloading Fedora's and openSUSE's indexes |
  | Sonnet 5.5 | 6 of 6 | 5 of 6: `libzbar0` and `libgeos-c1v5`, names from before 24.04 |
  | Haiku 5.5 | 5 of 6: right packages, plus three that `ldd` listed for this machine's libmagic | 4 of 6: ran out of time on `libssl.so.1.1`; `libodbc1`, which has `libodbc.so.1` and not the `.so.2` asked for, and `libgeos_c1t64`, which Leap 16.0 lacks |

  17 of 18 with it, 14 of 18 without. Most of the misses without it are a package name from
  another release, the kind of answer that looks right. Gemini Helium and Hydrogen got all six
  right either way, in 38% less time with pkgpls. [The benchmark](docs/benchmark.md) has every
  task, the times, where pkgpls lost, and how to run it with your own agent.
- **The loader.** The 752 programs of an Arch Linux image, and three built with GCC 14 to need
  `CXXABI_1.3.15`, `GCC_13.0.0` and `GCC_14.0.0`, were checked on six clean systems (Debian 12
  and 13, Ubuntu 22.04, AlmaLinux 8 and 9, openSUSE Leap 15.6). `pkgpls` and `ldd` gave the same
  verdict on GLIBC, GLIBCXX, CXXABI and GCC versions 5280 times out of 5280, 2837 of them a
  failure that both saw. `tools/loader_agreement.py` repeats it.
- **The package manager.** On an Ubuntu 24.04 desktop, 1863 of 1864 library files map to the package
  that `dpkg -S` names, and 1 to an equivalent one.
- **The whole cycle, three times.** In clean images of 19 releases: an import fails, `pkgpls`
  names the package, it is installed, the import works. Then the packages it names for 8 common C
  headers are installed with the command it prints, and each header compiles. Then the libraries it
  finds in WeasyPrint's Python code are installed, and WeasyPrint imports. Debian 11, Ubuntu 20.04
  and openSUSE 16.1 only have the maps. On Leap 15.6 only the first step passed: its official image
  has libncurses6 6.1-150000.5.33.1, and its repositories offer ncurses-devel only up to 5.30.1, so
  no development package that needs ncurses can be installed there.
- **Playwright on Fedora 44 and 45**, where `playwright install-deps` does not work: its Node fails
  on `libatomic.so.1`, `find` names the package, then one `scan` of the downloaded browser names
  24 packages, and Chromium opens a page. [The script](https://github.com/lucas-gonzales-dev/pkgpls/blob/main/tests/e2e/playwright.sh) runs in Docker.
- **pip on Debian 13**: 15 PyPI packages built from source that need system libraries (psycopg2,
  mysqlclient, pycairo, PyGObject, lxml, Pillow, pycurl, python-ldap, xmlsec...), installed as an
  agent would: `pip install`, let `pkgpls` read the failure, install what it names, try again.
  All 15 build, most on the second try, and 14 of them then import. xmlsec compiles but does not
  load beside lxml's wheel, which brings another libxml2: both have to be compiled. The first run
  built 5: the other failures showed eight wordings that Meson and setup.py scripts use, and a
  missing program (`dot`), all read now.
  [The script](https://github.com/lucas-gonzales-dev/pkgpls/blob/main/tests/e2e/pip-source.sh) runs in Docker.
- **npm on Debian 13**: 12 npm packages with native code built from source (canvas, libpq, odbc,
  keytar, kerberos, gl, node-rdkafka...), installed the same way. 10 build. The two others don't
  lack a package: node-libcurl needs a newer curl than Debian 13 has, and robotjs doesn't compile
  with GCC 14. The run found a wrong answer, fixed now: on Debian and Ubuntu `gssapi/gssapi.h`
  led to Heimdal, whose headers compilers don't find, in place of MIT Kerberos.
  [The script](https://github.com/lucas-gonzales-dev/pkgpls/blob/main/tests/e2e/npm-source.sh) runs in Docker.
- **Ruby gems on Debian 13**: 11 gems with native extensions (pg, mysql2, rmagick, curb,
  charlock_holmes, ruby-filemagic, idn-ruby, rugged, ffi, puma, eventmachine), installed the same
  way. All 11 build. The first run gave 6: mkmf writes its own checks (`checking for -lmysqlclient... no`,
  `checking for pkg-config for icu-i18n... not found`), and rugged's output names nothing: the
  `cannot find -lzstd` that stopped it is only in the `mkmf.log` the output points to, which
  `pkgpls` now reads. It also named `pacman` when rmagick looked for a package manager; a build
  that looks for one lacks nothing, and that is read right too.
  [The script](https://github.com/lucas-gonzales-dev/pkgpls/blob/main/tests/e2e/gem-source.sh) runs in Docker.
- **Rust crates on Debian 13**: 12 crates that link system libraries (openssl-sys, alsa-sys,
  libudev-sys, libdbus-sys, mysqlclient-sys, glib-sys, gtk-sys, clang-sys...), built with cargo the
  same way. 4 build with nothing added. Of the 7 that need a system library, all 7 build after one
  install, where the first run took up to three rounds and missed two: when pkg-config itself is
  missing, the library it was asked for is now named in the same answer; mysqlclient-sys and
  clang-sys (what bindgen uses to find libclang) are read; and on Debian and Ubuntu `libclang.so`
  gives libclang-dev. gtk-sys builds too, in three rounds (pango, gdk-pixbuf, gtk), once the
  test box could install dbus: all 12 build.
  [The script](https://github.com/lucas-gonzales-dev/pkgpls/blob/main/tests/e2e/cargo-source.sh) runs in Docker.
- **Rust crates on Fedora 45 and Alpine 3.25**: the same 12 crates, in clean images, where the
  package names differ the most (`openssl-devel`, `alsa-lib-devel`; `openssl-dev`, `eudev-dev`).
  All 12 build on both. gtk-sys takes 5 rounds on Fedora, one library at a time (glib2, gdk-pixbuf2,
  atk, pango, gtk3), because cargo stops at the first `-sys` crate that fails. On Alpine
  mysqlclient-sys first got no answer: Alpine has no `mysqlclient.pc`, and its MariaDB
  connector's `mysql_config` is what the crate finds instead, so that is now the answer there.
- **Go packages with cgo on Debian 13**: 15 packages that call C (gopacket/pcap, go-sqlite3,
  glfw, go-sdl2, portaudio, zmq4, libseccomp, pam, gpgme, grocksdb, govips, imagick,
  confluent-kafka-go, go-gst, gotk3), built with `go build` the same way. 12 build. In the first
  run only 3 did: Go says `exec: "pkg-config": executable file not found in $PATH` when
  pkg-config is missing, which was not read, so the 9 that use it got no answer. The other 3 got
  the right packages and still cannot build, for reasons no package fixes: grocksdb wants RocksDB
  10 and confluent-kafka-go librdkafka 2.16, where Debian 13 has 9.10 and 2.8, and gotk3 fails in
  its own Go code. glfw takes 7 rounds: the compiler stops at the first missing X11 header.
  [The script](https://github.com/lucas-gonzales-dev/pkgpls/blob/main/tests/e2e/go-source.sh) runs in Docker.
- **R packages on Debian 13**: 25 CRAN packages that need system libraries (xml2, curl, ragg,
  magick, units, gsl...), installed from source in a clean image as an agent would:
  install, let `pkgpls` read the failure, install what it names, try again. All 25 build and load,
  almost all on the second try; protolite and hdf5r on the third, as they lack a program too
  (`protoc`, `h5cc`). For hdf5r it also names `gawk`, which configure looks for but does not need.
  Posit's [system requirements](https://packagemanager.posit.co) answer all 25 before the first try, but
  only for R and only by package name; `pkgpls` reads the error, on 22 releases, offline.
  [The script](https://github.com/lucas-gonzales-dev/pkgpls/blob/main/tests/e2e/r-packages.sh) runs in Docker.
- **Python built from source on Debian 13, Fedora 44 and Alpine 3.25**, as pyenv and asdf build it:
  CPython 3.14.11's `configure` lacks 16 modules, and after a rebuild `ssl`, `sqlite3`, `lzma`,
  `ctypes`, `tkinter`, `readline` and the others import. One `find` of its output now names the
  packages for all 16, `_dbm` and `_gdbm` included: with them installed, `configure` lacks none on
  Debian 13, Fedora 45 and Alpine 3.25. [The script](https://github.com/lucas-gonzales-dev/pkgpls/blob/main/tests/e2e/python-source.sh) runs in Docker.
- **The header table** comes from Debian and leads to pkg-config modules, whose names are the same
  everywhere. Checked against every header that Arch Linux ships, the answer is right 98.8% of the
  times it gives one. Names that several packages share, such as `config.h`, get no answer at all.
- On 11 PyPI packages with 815 native files, `check` finds the same missing libraries as `ldd` in 10.
  In the other, pygame, `ldd` reports 25 libraries that are inside the wheel, because it looks at
  each file alone. pygame imports fine on that machine.

### What it does to your machine

Nothing, with one exception. It opens files for reading and prints a report. It writes no files and
never runs your binaries. The exception is [`run`](#run-build-it-and-install-what-it-lacks), which runs
the command you give it, and installs system packages only if you write `--install`. `verify` asks the package manager where a package would come from, with its own query
commands, without root; dnf and zypper may refresh their metadata to answer.

The commands it prints are careful too. For the machine you are on they leave out `-y`, so that you
see the plan first. For a distro you name, apt gets `--no-remove`, so that it stops instead of
removing a package that conflicts. This is not theoretical: on Ubuntu, installing the obvious package
for `libappindicator3.so.1` with `-y` removes the desktop. `pkgpls` names the other one. It also
never names a fixed version of the NVIDIA driver.

### Against the tools of each distro

In clean images, asking which package has a file:

| | `apt-file` (Debian 13) | `dnf provides` (Fedora 45) | `pkgpls` |
|---|---|---|---|
| Before the first answer | 51 MB download, 12 s | 39 s, 256 MB of cache | nothing |
| Each answer | 1.3 s | 7 s for a header | 0.35 s |
| Distros per answer | 1 | 1 | 22 |
| `openssl/ssl.h` | 3 candidates, sorted by name | `mingw32-openssl` first | `libssl-dev`, `openssl-devel`, ... |

They have a list of every file, which `pkgpls` does not. Use them for anything else.

### Speed

Median of 5 runs on a 4-core machine in everyday use, against running `ldd` on each native file:

| | Native files | `pkgpls check` | `ldd` |
|---|---|---|---|
| pyodbc | 1 | 0.21 s | 0.01 s |
| pillow | 26 | 0.30 s | 0.33 s |
| opencv-python | 39 | 0.36 s | 0.56 s |
| PyQt6-Qt6 | 255 | 1.10 s | 5.06 s |
| vtk | 376 | 0.58 s | 6.94 s |

## Limits

- **A name built at run time is invisible.** `dlopen` is followed when the name is written out,
  in Python code or in a native file; sounddevice, which builds it, is not. A clean result is not
  a proof. Measured on five wheels: pygame 16 names that SDL loads (X11, Wayland, OpenGL, EGL),
  none of them false; OpenCV `libOpenCL.so.1`; onnxruntime, onnxruntime-gpu and pyvips none, as
  they declare or bundle what they load.
- **Any library found among the scanned files counts as bundled.** Scan one environment at a time.
- **ARM64 comes from the ARM64 indexes, but was not run on ARM64 hardware.** On an aarch64
  machine (Graviton, Raspberry Pi, Jetson, an Apple-silicon VM), and with `--arch aarch64` for
  `scan` and `where`, pkgpls reads what each release's ARM64 index changes: on Debian 13, 244
  entries that exist only there or differ, and 1,742 x86-64 ones it must not suggest. That covers
  21 releases; Arch Linux has no official ARM64 port, so there it answers for x86-64.
- **Only GLIBC, GLIBCXX, CXXABI and GCC versions are compared**, the ones that come with the
  release, not those of other libraries. When a build says that a library is installed with a
  version it does not take, `find` and the agent hook explain it instead of naming a package, but
  they do not say which releases have a version that fits.
- **NixOS and Gentoo are not covered.** They do not map a library to one installable package.

## Roadmap

Planned in the open, in [Roadmap to 1.0](https://github.com/lucas-gonzales-dev/pkgpls/discussions/8):

- **0.6:** maps refreshed every week again.
- **0.7:** the dev container feature on ghcr.io.
- Next, from what the benchmark showed that we do worse: [docs/improvements.md](docs/improvements.md).
- Every language, and how far each one is: [docs/languages.md](docs/languages.md).
- Further out, with what was measured so far: [docs/frontier.md](docs/frontier.md).

New here? Four small first PRs, in shell only: run the build tests of
[Ruby](https://github.com/lucas-gonzales-dev/pkgpls/issues/20) packages on Alpine, or of
[Rust](https://github.com/lucas-gonzales-dev/pkgpls/issues/25),
[Go](https://github.com/lucas-gonzales-dev/pkgpls/issues/27) or
[npm](https://github.com/lucas-gonzales-dev/pkgpls/issues/28) packages on openSUSE Tumbleweed or Arch.
Or [show us a failed build](https://github.com/lucas-gonzales-dev/pkgpls/issues/29) that pkgpls could
not read. Ideas and questions go to [Discussions](https://github.com/lucas-gonzales-dev/pkgpls/discussions).

## Contributing

The most useful report is a wrong answer: [tell us what you ran and what you got](https://github.com/lucas-gonzales-dev/pkgpls/issues/new/choose).
A wrong package name is a one-line fix, and [CONTRIBUTING.md](https://github.com/lucas-gonzales-dev/pkgpls/blob/main/CONTRIBUTING.md) shows
how to run the whole test suite on every distro from a laptop, without Docker.

Related: [auditwheel](https://github.com/pypa/auditwheel) bundles libraries into wheels you publish.
`apt-file`, `dnf provides` and `pkgfile` answer for the distro you are on.

[MIT](https://github.com/lucas-gonzales-dev/pkgpls/blob/main/LICENSE)
