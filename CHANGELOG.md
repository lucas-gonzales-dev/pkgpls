# Changelog

## Unreleased

`get` begins to install in half the time: it reads the sources while the package manager brings its index, asks MetaCPAN each thing
once, and no longer brings in the source of Perl itself to read it. The tests of gems that ask for Coveralls run,
and so do the examples of R that are marked as slow, where a package has no other. A Perl test that calls a program that is not there,
as rpmbuild for URPM, is no longer told as a failure: the program is installed, if it is small and starts no service, and the tests run again.
`get` also brings the other half of a library, a package that it recommends in its very own version, as rpm-common for librpm. Where no
example of a package of R can be run, the report shows how its objects are made, and the code that its manual says not to run.

`get` is quicker where the newest release of a package of R does not build here: all that failed for a reason of its own goes back a
release in one round. It installs the program that an Alien of CPAN looks for, as the cmake of Alien::cmake3, which else downloads it.
Prima and its modules are loaded without a screen where there is none, and the report says how.

The report of `get` shows how a package of R is called, and not only the first lines of its example. Where the call comes late,
it shows the call with only the lines that make its data, or how to run the whole example where those are many.

The plugins of Claude Code and Codex work without `pipx install pkgpls`: they bring pkgpls with them, and use it where there is
no other. Until now the hooks said nothing there, and gave no reason. The agent is told the path of that command.

The report of `get` no longer says that a module of CPAN did its own work when all that its tests do is to load it, as the
one of pEFL.

`get` compiles a gem from its source when the one that comes compiled does not load here. ed-precompiled_bcrypt_pbkdf looks for
libruby.so.3.3, a name that Debian does not give to its library, and all eight runs of set 28 had to find it. The report now
says why a gem does not load, and not where it was called from.

`get` builds what comes from CPAN sooner where make is 4.4 or newer: the builds that run side by side share their places,
so the last one has all the processors. Gtk2 took 191 s with one file at a time, and takes 87 s. It also installs the library of a module before the
build when a header has its name, as gtkspell-2.0 and gtkspell/gtkspell.h.

A gem that does not build with the newest of the gems it asks for is built with those of the day it was released:
taglib-simple takes any rice, and its C++ is of the rice 4.3.3 of its time. The newer one stays installed.

The plugins of Claude Code and Codex answer the request itself: "install the R packages sf and terra" gives the agent
the `pkgpls get` with those names before its first command. Codex asks you to review the new hook: type `/hooks`.
After an agent's first look that ends with `apt-get update`, the hook now tells of `get`; it took that for an install.

`pkgpls get cran:RCurl cpan:DBD::Pg gem:pg pypi:lxml` installs packages of four languages in one command. It
takes what the distribution has compiled, builds the rest from source, loads each one and says so. The six
projects of the benchmark's fourth set take 51 s this way and about four minutes from source, with no agent.
What has to be compiled for R, Perl and Ruby is built at the same time, where the memory and the
processors allow it, and what does not load then is repaired while the others go on.

A build that says "patch(1) or git(1) is required" is answered with the package of `patch`.

A library that was just installed can ask for another one that its package does not depend on: Debian's
SYMPHONY is linked with zlib and does not bring it, and the project says only that it cannot find SYMPHONY.
`get` and `run --install` now ask pkg-config what each new library is linked with, and bring what is not here.

What loads is not always complete: rgrpc without gRPC is a stub whose functions all fail. `get` now reads what a
`configure` written by hand and the gem pkg-config ask for, before the build. When a project still says as it loads
that a part of it is missing, it is built again with what its build named, or else a line says so.

`get` now also tries what it installed, where the project brings something made to be run: an example of the help of an R
package, or the tests of a Perl module that was built here. Each line says how that went, and the others name the file
that says how the project is used. A package that no project declares is shown with the file that asks for it, as
"zlib1g-dev: -lz, asked by /usr/lib/x86_64-linux-gnu/pkgconfig/symphony.pc", and the log has the reason of each one.

`get` compiles several files and several packages of R at the same time, as many as the memory allows, and without
debugging symbols unless you have an R Makevars of your own.

`pkgpls find yaz` and `pkgpls find libyaz` answer with what a build needs of that library.

## 0.5.9 (2026-12-29)

The agent hook now names what the failed program would lack next, and not only what the output
says. A program stops at its first missing library, so an agent installed one, ran again, and met the
next. The hook now reads the file that failed, without running it: the libraries a Python file or a
binary opens, the headers of a C source, and the `-l` flags and compiler of a Makefile. One command
installs them all. It also speaks when a library is here under another name: `libaio.so.1` is
`libaio.so.1t64` on Ubuntu 24.04.

The hook was run in OpenAI's Codex for the first time (0.180.0), and works; the README says how to
turn it on. On six tasks and three GPT models, 18 of 18 answers were right with pkgpls and 17 of 18
without, with 34% fewer input tokens and 20% less time. But the hook was improved on those same six
tasks. On six that it had not seen, two GPT models did as well without it, in the same time. Gemini
Helium took less than half the time and the tokens, and the Claude models used more tokens: see
`docs/benchmark.md`.

The error of `mysqlclient` in pip that names no library is answered.

`import ldap` that fails is answered: python-ldap on PyPI, where `ldap` is a placeholder and `serial`
and `magic` are other projects, and `python3-ldap` on Debian and Ubuntu. The hook reads the file's
other imports too, without running it. The 5,522 names are from Debian's own packages.

When an agent reads a log of another system, the hook answers for the release that the person's
request names ("our image is debian:13"), and not for this machine. It takes the request from the
agent's own record of the session, on this machine, and only looks for the names of releases.

The hook works in Google's Antigravity too (agy 1.6.4): `agy plugin install` brings it, in `hooks.json`.
It gives the command's result back whole, with the answer after it.

The hook also reads shell scripts, Perl scripts and `gi.require_version`, and says that its answer is
checked, so that an agent does not ask the MCP tools for the same names again.

The install line for `gcc` has `libc6-dev` on Debian and Ubuntu and `musl-dev` on Alpine. Without the
recommended packages, `gcc` came with no `stdio.h` and could not build anything.

The benchmark's grader accepted "1t64" anywhere as the right answer for `libaio.so.1`, and did not read
commands inside tables. Both are corrected. The Claude and Gemini answers to that task were graded
before this and were not kept, so their grades could not be checked again.

On openSUSE, `GL/glx.h` is answered with `Mesa-libGL-devel`, which has it, and not with
`libglvnd-devel`. adjenk found it, running the Go build test on Tumbleweed.

When the memory ends while `rustc` compiles, `pkgpls run --install` builds the project again with a
cargo that takes less: one crate at a time, no link-time optimization, no debugging notes and
`opt-level=1`. The report says which settings it was built with. If a crate still does not fit, it
is not tried a third time, so that the other projects of the command get that time. This is not
enough for raygeo on Alpine with 3.6 GB: `pkgpls run` stopped its crate again, at 3.3 GB, and gave
up after 31 minutes, where it had taken 64. Cargo alone, with the same settings and the same 3.6 GB
but without the memory guard of pkgpls, built that crate in 19 minutes.

On Debian and Ubuntu, what `pkgpls run` does to the compiler now reaches Python projects: C made again
from its `.pyx` files when it is of an older Cython, builds that take less memory, and ccache. Python
calls `x86_64-linux-gnu-gcc` there, and pkgpls only stood in for `gcc`, so none of it had any effect.

`pkgpls run --install` reads Perl and Ruby builds to their cause. It installs the program that it is told
to run, if that is what is missing. It brings what Debian builds a Perl module with before the first try,
and a gem's after it fails, reads the logs that `cpanm` and `mkmf` only point to, and shows their end
instead of what went well. It runs the tests of CPAN modules at the same time, and one after another if one
fails. On a Debian 13 without a compiler, one command now installs ruby-magic-static, and one installs
Tickit, Sereal::Encoder, Text::Markdown::Discount and FFI::Platypus: neither ended without help before.

Names as `DBD::Sybase` are printed as they are. pkgpls put a mark in every `::`, so that a hostile file cannot
give commands to GitHub Actions, and a name copied from its output did not work. The protection stays for
all that is not such a name between spaces.

`pkgpls run --install` knows R. `install.packages` ends as if all had gone well when it installed nothing, and
pkgpls said "worked": it now reads what failed. It asks CRAN what is to be compiled, dependencies included, and
brings what Debian builds those with before the first try. It installs several at once, tells R again only
those that failed, and moves away, without deleting it, the lock that an install that was stopped leaves.

A gem that is asked for as source (`--platform=ruby`) gets its packages before the first try too, and "requires
cmake; cmake was not found" is answered.

On four R packages and two gems that pkgpls had not seen, in two rounds, Claude, GPT and Gemini used 57% fewer
input tokens and 42% less time with it. GPT used 5% more in one of the rounds: see `docs/benchmark.md`.

The fixed text that the MCP server adds to each session is 24% shorter.

When several modules of one `cpanm` fail, the end of each is shown, and not only of the last. One that compiled
and only failed its own tests is told apart, with the command that installs it without them. A module that
asks for the folder of its library in a variable, as DBD::Sybase in `SYBASE`, is given `/usr`. Builds started
from a shell in the background hear the interrupt signal again: the tests of AnyEvent failed without it.

Claude, GPT and Gemini were given whole builds to finish, on a bare Debian 13. pkgpls missed its goal in the
first two sets of projects that it had not seen, and met it in the third, after what those two taught: 65% fewer
input tokens with Claude and GPT, and 10% with Gemini. One run each: see `docs/benchmark.md`.

`java` that is not found is answered on Fedora, RHEL, openSUSE and Amazon Linux too, where it is chosen
among alternatives and no list of files has it.

151 error messages are now answered on all 22 releases in the tests, and not only on Debian 13:
`tools/across.py` says which answer changed on which release, so a fix for one distro cannot
change another one unseen. Each message has the stage at which it fails (header, pkg-config, linker,
shared library, program...), and there is a short form to report a failed build. All three were
suggested in a comment on LinkedIn, and the first run showed the gap with `java`.

## 0.5.8 (2026-12-27)

`pkgpls needs` answers before anything fails. It reads `requirements.txt`, `pyproject.toml`,
`uv.lock`, `Cargo.lock`, `Gemfile.lock`, `package.json`, `go.mod`, `DESCRIPTION`, `cpanfile` or a
`.cabal` file, or takes names, and gives the packages to install before building those projects from
source, on any of the 22 releases. The knowledge is Debian's: its recipes build almost 1,300 projects of
these languages that need a system library, and `tools/build_needs.py` reads what each one declares.
Agents have it as the MCP tool `needs_before_build`.
Measured on Debian 13, 30 Python projects from source: 21 built on the first try, against 7 without
it. Half of those 30 are the ones pkgpls is always tested on; of the 15 drawn at random, 10 against 7.
Four misses and one package that got in the way (onnx) are corrected since. On openSUSE it names
`postgresql-server-devel` for psycopg2, as adjenk's run on Tumbleweed confirmed.

The Claude Code plugin now also looks at installs before they run. When the package manager's own
index on this machine has no package of a name in the command, the hook stops it and says what the
package is called here, or where else it is packaged: `libmagickwand-6.q16-dev` is
`libmagickwand-7.q16-dev` on Debian 13. The same command sent again goes through. It says nothing
when there is no index yet, or when the command uses another repository.

It also stops, once, a `pip install torch` on a machine with no NVIDIA card. PyPI's build brings the
libraries for one: 3135 MB for 2.16.0 on x86_64, where PyTorch's own build for processors is of 223
MB. The hook gives the option that takes that one, and the same command sent again goes through.

`pkgpls run -- COMMAND` runs a command and says what it lacks. With `--install` it installs that,
only from the distribution's own signed repositories, and repeats until the command works, in one
call with a short output. Commands with `pip install --no-binary` get their packages before the
first try. If one of several projects cannot be built, the others are still installed, one by one.
Each is then imported, because a build that passed is not yet one that works, and the report says
which failed, which do not load, and which library this release does not package, with the releases
that do.

A plain script works too, as agents write them: `pkgpls run --install -- sh -c "python3 -m venv v &&
v/bin/pip install --no-binary lxml lxml"` runs one command at a time, and each gets all of this.

Before it installs anything, `pkgpls run` reads the source of each project on PyPI, and takes only
the packages that both the recipe and the source ask for. A recipe can be longer than the build, or
of another program with the same name: 27 of those are out of the map, after one brought 393
packages. The rest waits for a failure that speaks of it.

With two projects or more, `pkgpls run --install` builds them at the same time, as many as the
processors and the free memory allow, and says when each one ends. Meanwhile pip chooses the
versions of everything they depend on, so that the command, which runs last, finds both done. The
programs that a `setup.py` calls, as `cmake` and `msgfmt`, are installed before the first build. It
also gives a build what no package has, for that build only and without a change to the system or to the
virtual environment: Boost.Python under the name that the linker looks for, the `qmake` of the
right Qt for a PyQt project, and numpy, Cython or an older setuptools for a project that uses them
and does not declare it. When a failure names nothing, the programs that the source runs are
installed. The six projects of the fourth agent test, on openSUSE Leap 16.0 and with no agent, went
from four that load to six. They are the ones these changes were made for.

Where the newest release of a project does not compile with what this system has, and the command
names no version, `pkgpls run --install` tries the one that the distribution itself packages, and
says so. A project installed without its compiled part, which pip does not mention, is built again
with what it lacked, or reported. A source that the compiler refuses is given what the compiler asks
for, in that build only: the header it forgot, or as a warning what other systems only warn about.

What a build gets for itself alone, and is told about in the report, now also covers:

- `PKGPLS_CACHE`: a folder where `get` keeps what it compiled of R, Perl and Ruby, for the next container.
- `get` takes an older release of a package of R or a gem when the newest wants a newer R or Ruby than the
  system's, or does not build, and its line says which and why.
- The log of `get` says what the machine waited for, and whether an error in it was repaired.
- A plugin for OpenAI's Codex, with the hooks and the MCP server: no more editing of `config.toml`.
- `get` takes the packages of R that the distribution does not have as Posit compiled them for the system, and
  says so. `--no-posit` or `PKGPLS_NO_POSIT=1` compiles them, and what does not load is compiled from CRAN.
- `get` compiles the packages of R while those of the other languages are installed, and more files at once.
- `get` shows how to use each project that it installed, in a few lines: the example of R that ran, or the
  first code of the manual of a Perl module or a gem.
- `get` loads a gem whose file is in a folder, as `rcee/packaged_tarball`, and brings the library behind a
  `gsl-config` before the first build. Each of the two cost a second build in every run of set 10.
- The hook stops once an install by apt that brings 150 or more packages that are only recommended, and says
  how many are needed. The same command sent again goes through.
- `mvn` and `erl_nif.h` have a package on Debian and Ubuntu.
- An older tool that the source was written for: setuptools, pybind11 or Cython below the release
  that broke it, and the policy that CMake 4 asks for.
- Compiler flags, added to Python's own: a warning that a project's `-Werror` made an error, C as it
  was before C23, the header folders of numpy, the folders that pkg-config leaves out.
- Less memory, when the compiler was killed: no debugging notes, then fewer optimizations, one
  compiler at a time and, for C++, clang, which keeps much less of its templates. A file of diode
  does not compile with GCC in 3.6 GB, and takes clang 2.4.
- The folder of a header that is not where compilers look, as `/usr/include/eigen3` of `Eigen/Core`.
- After that, only a source that had no memory is compiled again, when no other one is, and not the
  whole project.
- The pressure on the memory, as the kernel says it: systemd-oomd, of Ubuntu and Fedora, kills all
  that a terminal or an agent started when it is over 50% for 20 seconds.
- When little memory is left the largest compiler goes on and the others wait where they are, so
  that none of their work is lost.
- Not all of the memory: just before it ends, the largest compiler is stopped, its project is built
  again with less, and the others go on. Without swap a full memory gives no error, and nothing
  moves: two builds did nothing for 69 minutes. The limit of a container counts.
- What pip brings for the build and CMake does not find by itself, such as PyTorch, and in the
  release that will be installed.
- PyTorch, where a build uses it and only declares that the project needs it to run: it is
  installed first, in the release that pip chose.
- Where two modules get in each other's way, one job at a time.
- A compiler flag that a project's own CMake flags undo: the compiler gets it last. So are the flags
  for less memory given, as a `CXXFLAGS` takes the place of a Makefile's own, `-fPIC` included.
- PyPI's `gdal`, in the last release that fits the library that is here.
- A release that pip leaves out without a word, for an older one, because the source takes its
  version from the name of its folder: it is built in a folder with that name.
- Modules that were left out in silence: when what was built for this platform has nothing compiled
  in it, as torchopt with its optional extension, it is built again and what stopped it is solved.
- The C++ that the headers of PyTorch ask for, where the project says an older one to CMake.
- A source that newer releases of its own tools broke is built with what PyPI had some days after it
  was released, by pip's `--uploaded-prior-to` (pip 26): mlinsights with the scikit-learn of its time.
- A compiled module that cannot be imported for lack of a Python module that its project does not
  declare is told, as graiax-silkcoder's audioop, that Python 3.13 took away.
- A function that was Python's own, and that the compiler says is now there without its `_`, is given
  to an older source by that name: psycopg2-yugabytedb on Python 3.13.
- `pkgpls run --install` installs ccache with the compiler, if the distribution has it, so that a
  build of many files that has to begin again does not compile the same files twice. It keeps them in
  `~/.cache/pkgpls`, 2 GB at most, and the links that give pip's folders a name that stays.
- What GCC 15 says of templates that nobody uses (`-Wtemplate-body`) does not end a build any more,
  the option that a project gives "to try regardless" is given, a build that ends for lack of memory
  gets no package that it only looked for, and a C++ header without a `return` stays an error.
- What Python 3.13 took away and has under another name (`PyEval_CallObject`) is given it, and the
  header of `gettimeofday`, `usleep` and the like is included for a source that forgot it.
- A project whose libraries CMake installs with another path to load from is built again with ccache
  (xgrammar): what links gets the folders as the build wrote them.
- A module that has no path to its own library, installed beside it, is built again with one
  (simgrid), and a package that ends for a Python module that is not there is not said to load
  because of what was imported before that (ffcv without Pillow).
- A `setup.py` that calls `spawn()` as it was before setuptools 84 is built with an older one.
- What CMake looks for with a module of its own has its package in every distribution that has it:
  Curses, GIF, ICU, BISON, FLEX, Gettext, BLAS, LAPACK, XercesC, ImageMagick and some twenty more. So have
  those that Meson names in its own way: curses, pcap, mpi, qt5, qt6, wxwidgets.
- A build that forgot to declare numpy, Cython or pkg_resources is given what it did declare too.
- pkgpls said that a project loads when only its compiled part did, and the module named after the
  project did not: now it says what that lacks. `pkg_resources`, that setuptools 82 took away, is
  installed for a project that needs it to run (fastwsgi).
- The same for a library of the project that does not find the other one beside it: it is built again
  with a path to it, in the way that Meson keeps (pfapack). And a package that a .pth file adds from
  a folder of its own is found, and not built again for nothing (eigenpy).
- When the compiler has no memory for a source, only that one is compiled in another way: alone, with
  less, and then by clang. Before, the flags of the whole project changed, and all of it was compiled
  again (eigenpy).
- C that an older Cython made is made again from the .pyx file beside it when it is compiled, also
  when setup.py names only the C (cosmic-profiles). A `.pxi` that the source came without is told,
  with the release of the project's repository that has it.
- A clang without memory was not seen as such through ccache, and its source was not compiled again
  alone (eigenpy).
- A build that runs `python`, where there is only `python3` and pip was called by its whole path, is
  given the Python of that pip under this name (pfapack on openSUSE).
- A build that still lacks memory with all that can be asked of the compiler ends there, and is not
  tried again with packages or releases that cannot give it any.
- A newer major release in pip's build environment than the one that CMake accepts gets a limit
  (nanobind 3 for gemmi), a forgotten `<algorithm>` is given, and `klu.h` and the others of
  SuiteSparse are known by their own names.
- When a project hides why its own library does not load, the loader's reason is added.
- The folder of a library's data in /usr/share, that a build says does not exist, is installed: the
  data of GDAL for pygplates.
- On openSUSE, OpenSSL is installed with what would bring LibreSSL in its place, as postgresql-devel:
  after that zypper refused every package that needs OpenSSL itself.
- `pkgpls run --install` says at the end which projects were imported, with their compiled modules,
  and its help says to give pip all the projects in one command.
- When the source on PyPI came without a file of its own, the tag of the project's repository that has
  it, checked, in the words that pip takes: mlinsights 0.5.3 without its `_cmake`.
- A library that a `setup.py` links with and whose header has the same name, as scylla-driver's
  libev, is there before the build: without it the module is left out and nothing says so.
- The `cmake` that a `setup.py` runs with a list, and `[Errno 2] No such file or directory: 'cmake'`.
- The kind of C++ string that the PyTorch here was built with, where a project asks for the other
  and its module does not load: `undefined symbol: _ZN3c10...Ss`.
- `find_package(QT NAMES Qt6 Qt5)`: the names that CMake lists, and not the project's own for them.
- A library that a project names in its own words, as in "requires CFITSIO development metadata".
  This is only tried by `run --install`, where the build says if it was the one, and never told as
  an answer: in reports of all kinds about half of such words are there for another reason.
- A project whose source needs a newer library than this system has: the newest release from before
  the function that is missing, if the command did not name a version.

A short build does not wait for a long one to be tried again, what was built is installed while
others go on, and a project that failed is compiled before pip downloads what it depends on.
The same `pkgpls run --install` started again, as agents do when their tool stops waiting, follows
the one at work and ends with its report, and does not build everything twice.
On openSUSE, BLAS comes with its interface for C, and a Rust project with bindgen gets clang before
its first build. On Debian and Ubuntu, `-lblas` and `-llapack` have an answer.

Measured with one command and no agent, on Python projects drawn at random and never built here
before, 12 at a time, the goal of 10 fixed beforehand. On openSUSE Leap 16.0, the first seven draws
gave 6, 7, 8, 7, 8, 8 and 9, and what each one taught was corrected before the next. The eighth gave
12, and 11 on Debian 13 with the same code. Debian or Ubuntu package all of that last draw, which
can make it easier, and one of its projects shares its hardest part with one used in development.

A header or a library is now also found when no pkg-config module tells of it, from the list of
files that each distribution publishes, for 18 of the 22 releases (Alpine, Void and Wolfi publish none).
This also corrects answers that named a plugin or a program with a library of that name inside:
`-lgc` on openSUSE was `gnome-characters`, and `-lsensors` on Fedora was `lxqt-panel`.

A header such as `QtWidgets/QWidget` is now answered with Qt's own package; it was PySide's, which
does not have what a C++ project needs. On openSUSE the CMake modules of Qt are each in their own
package, no longer all in the one of Qt Gui.

On Arch the install command has `--needed`, so that it does not install again what is there.

Of a command that still fails, `pkgpls run` shows the first error and the last lines, without the
ones that pip writes around them.

Development packages that the maps do not have, such as `libpari-dev` or `liblapack-dev`, now have
their name in every release that publishes the files of its packages. pkgpls had said that some of
them were not packaged, and they were. Two packages count as the same only if they share files, not
for a similar name (`tools/build_names.py`). Of the 1323 projects that `pkgpls needs` knows, the
share with every package named went from 71% to 80%, over 22 releases. Where no package is known,
pkgpls says that, and no longer that there is none.

When the package manager refuses a group of packages, `pkgpls run` tries each alone, so that one in
conflict with what is installed does not keep the others out.

`pkgpls needs html5-parser` tells that it loads only beside an lxml compiled with the same libxml2.

Code written for OpenSSL 3 that does not compile with OpenSSL 4 is recognized, with the cure on
Fedora 45: `openssl3-devel`.

`tests/e2e/pip-source.sh` now also imports what it built. On Debian 13 all 15 packages build and 14
load. The counts of earlier runs are of builds only.

`pkgpls needs` now names the projects it knows nothing about, in its text and as `not_known` in
JSON. Leaving them out read as "needs nothing", and an agent took it so.

`tests/agents/box.sh` is a harder test for agents: a bare Debian 13 or Fedora 45, six Python projects
to compile from source, graded by whether the modules load, not by the answer's text. Trying it
showed what counting builds had hidden: `xmlsec` compiled on Debian 13 and did not load, because
lxml's wheel brings another libxml2. `pkgpls needs` and `pkgpls find` now say how to compile the two
together, and name `libtool-ltdl-devel`, which it lacked on Fedora.

Rules now come from what people really paste. 4,209 code blocks of public GitHub issues were
collected and sorted by a System One model (Jev): 1,846 of them describe a missing system package.
Two rounds of rules were written from the first 3,043 blocks. On the other 1,166, collected
afterwards with other searches and read with the rules already fixed, Jev is sure of a missing
package in 261: pkgpls names a Debian 13 package in 150 of them, against 134 before (it was 151, and one was
wrong: ROS's `serial` is not Debian's libserial).

- QML modules (`module "QtMultimedia" is not installed`), D-Bus services (`org.freedesktop.secrets
  was not provided by any .service files`) and CMake packages (`KF6Crash`, `ECM`, `boost_system`,
  `Ceres`), from the distributions' lists of files.
- Kernel headers for DKMS and out-of-tree modules, when the kernel is the distribution's own. `linux/module.h`
  names them too, and `net/gso.h`, which only the kernel has, no longer names the C library.
- GStreamer elements as WebKitGTK reports them, ALSA's plugins for PipeWire and PulseAudio, PHP's
  `Unable to load dynamic library`, `AX_BOOST_BASE: command not found` (autoconf-archive), Bazel,
  .NET and Go programs that miss another one, `tar (child): xz: Cannot exec`, `Missing tools: ...`.
- `failed to run custom build command for openssl-sys` with its reason cut out: when the crate wraps
  one library, that library. Not for Windows or macOS, nor when the crate builds its own copy.
- When the message itself does not say it, the package its own advice names (`... not found.
  Install: sudo apt-get install libpoppler-glib-dev`), translated to the release.
- Colours and line clearing stuck to a name (`^[[0Klibfontconfig.so.1`) are taken off.
- No longer read as missing: `ls -la`, `ld.so.cache`, `mapfile` and other shell builtins,
  `Failed to run tests` (it named go-bluetooth), `e: command not found`.
- `gofmt` is Go's, not GCC's; `x86_64-w64-mingw32-gcc` is `gcc-mingw-w64-x86-64`.

On openSUSE Leap 16 and Tumbleweed, `libssl.pc` and `libcrypto.pc` are OpenSSL's (`libopenssl-devel`),
not LibreSSL's or AWS-LC's, whose modules have the same names.

What languages and frameworks load by name now has an answer. `tools/build_modules.py` reads the
distributions' lists of files into a new map, `data/modules`, opened only when such a name is
missing: Perl modules (`Can't locate XML/Parser.pm`; on Fedora also Perl's own, `perl-FindBin`), PHP
extensions, LaTeX styles, GObject typelibs, GStreamer elements, Fortran modules, Erlang applications,
GSettings schemas, PostgreSQL extensions, and the Python modules that come with the system and not
from PyPI (`gi`, `tkinter`, `ensurepip`, `apt`, `bcc`...). `No module named 'requests'` still names
nothing. A package that has only such files is found by another release's name too:
`python3-gi` on Fedora is `python3-gobject-base`.

- Programs and libraries that a Python package or a script asks for in its own words: Tesseract,
  Poppler, Graphviz, ffmpeg, libmagic, ZBar, SDL2, libusb, Git LFS, xauth, Ghostscript, `jq is
  required but it's not installed`.
- Messages of phpize, Elixir's Mix, Cabal, opam, SwiftPM, Bazel, Yocto, Flutter's CMake, autoconf's
  undefined macros, Linux's Makefile, libvirt, FUSE, node-gyp without Python, Gradle without Java.
- On Debian and Ubuntu, `java`, `javac` and the MPI compilers, which `update-alternatives` names and
  no index lists, and `gcc-multilib` for a 32-bit build.
- The hook follows variables the command sets (`R=/repo; cd $R; cat test.py`), so an error quoted in
  that file is no longer taken for one that happened.
- A Dev Container Feature, by Epic-Drytu ([#24](https://github.com/lucas-gonzales-dev/pkgpls/pull/24)).
- `tools/blind_spots.py` lists what pkgpls cannot read yet, and mines build logs for more with a
  System One model. [docs/architecture.md](docs/architecture.md) and
  [docs/frontier.md](docs/frontier.md) say how it all works and where it can go.

A wider run of `tests/e2e/pip-source.sh`: 28 more PyPI packages with native code, on Fedora 45
and Debian 13, the failures sorted by `tools/triage.py` (Jev). On Fedora, pkgpls got 13 of the 19
builds that needed a system package through; with these fixes, 18 (the last is mpi4py, whose MPI
Fedora keeps off the PATH). On Debian it now names the right package for all 22; two still do not
build, for reasons outside pkgpls (pymssql wants a newer FreeTDS than Debian 13 has). On Alpine 3.25,
25 of the 28 build (h5py rerun with the fix below), and pkgpls names the right package for every
one that needed a system package; Jev put the other three down to gdal's version, a header Python 3.11 removed (sasl) and no systemd.
`tests/e2e/gem-source.sh` on Fedora 45 went from 0 of 11 gems to 10.

- `mpc.h` and `-lmpc` (gmpy2) are libmpc's development package everywhere. On Fedora and openSUSE
  `-lmpc` named `xfce4-mpc-plugin`, whose panel plugin is also called `libmpc.so`.
- `leveldb/db.h` (plyvel) and FreeTDS's `sqlfront.h` and `sybdb.h` (pymssql), which have no
  pkg-config module on most releases.
- `libhdf5.so: cannot open shared object file` (h5py) names `hdf5-devel`, not `hdf5`: a program
  that opens the bare name needs the file the linker uses, from the development package. Names
  with a number (`libportaudio.so.2`) are unchanged. `-lhdf5` now has an answer too. The same
  for musl's `Error loading shared library libhdf5.so`: on Alpine it had named `hdf5`.
- `proj executable not found` (pyproj) names the `proj` program.
- `mpi.h` (mpi4py) where the MPI compilers land on the PATH: `mpi-default-dev` on Debian and
  Ubuntu, `openmpi-dev` on Alpine, `openmpi` on Arch.
- From Epic-Drytu's gem run on Fedora 45 ([#19](https://github.com/lucas-gonzales-dev/pkgpls/pull/19)),
  which also makes `tests/e2e/gem-source.sh` run on Fedora and Alpine: `cannot read spec file
  '/usr/lib/rpm/redhat/redhat-hardened-cc1'` names `redhat-rpm-config` (`amazon-rpm-config` on
  Amazon Linux), which `--setopt=install_weak_deps=False` leaves out and every C extension then
  needs; and Ruby's `No such file or directory - which (Errno::ENOENT)` names `which`.
- `dpkg-architecture: command not found` is left out outside Debian and Ubuntu. pygame runs it to
  learn where Debian keeps libraries and goes on without it, and on Fedora pkgpls had named `dpkg-dev`.

A wider run of `tests/e2e/npm-source.sh` as well: 17 more npm packages with native code (mdns,
node-hid, pcap, authenticate-pam, sd-notify, gphoto2, krb5, pcsclite, midi, dbus and others) on
Debian 13 and Fedora 45. Jev put 3 of the Debian failures down to a missing package that pkgpls
had no answer for; with these fixes all three get past it: gphoto2 and pcsclite build, and taglib3 gets its
cmake, git, Boost and zlib before it stops on a C++ error of its own. The rest
are the packages' own: libxslt does not build with today's Node, imagemagick-native wants the
ImageMagick 6 that Debian 13 no longer has, and taglib3 is too old for Fedora's CMake 4.
On Alpine 3.25 9 of the 17 build and pkgpls names the right package for every one of them; Jev
found nothing more for it there (mdns and authenticate-pam do not build with Node 26;
sd-notify links `-lsystemd` by hand, where Alpine has elogind's libsystemd.pc).

- `winscard.h` without its `PCSC/` directory (pcsclite), as a build that has pcsc-lite's `-I`
  includes it, names pcsc-lite's development package.
- cmake-js's `CMake executable is not found` names `cmake`, and CMake's `could not find git for
  clone of` names `git` (taglib3).
- `ERROR: libgphoto2 seems not to be installed.`, which gphoto2's install script prints after
  asking pkg-config quietly, names libgphoto2's development package.
- In a whole log with no error pkgpls knows, a header that CMake or configure says it found
  (`-- Looking for stdint.h - found`) is no longer taken for a missing one. taglib3, stopping on
  its own C++ error on Debian, had been told to install `libc6-dev`.

And of `tests/e2e/cargo-source.sh`: 19 more `-sys` crates (GStreamer, Cairo, Pango, GPGME,
pcsc, libmagic, systemd, TPM2, FFmpeg, Tesseract, HDF5 and others) on Fedora 45 and Alpine 3.25.
Jev put 3 of the Fedora failures down to a missing package; libheif-sys only wants one of its
features chosen. With these fixes ffmpeg-sys-next (which had given up after five rounds) and
tesseract-sys build; hdf5-sys gets HDF5 and then refuses Fedora's 2.1, which it is too old for.

- `FFmpeg not found` (ffmpeg-sys-next) names all seven FFmpeg development packages at once. The
  crate asks pkg-config for one library at a time, so on Fedora, where each is its own package,
  it took a round per library and ran out of rounds.
- hdf5-sys's `Unable to locate HDF5 root directory and/or headers` names HDF5's development
  package.
- bindgen's `ClangDiagnostic(... fatal error: 'stddef.h' file not found` (tesseract-sys) names
  `clang`: libclang finds the headers it ships through the clang program, so with `clang-libs`
  alone (or `clang23-libclang` on Alpine) they stay missing. The same for `'limits.h'`, which
  glibc's own limits.h goes on to (ffmpeg-sys-next), and which had named glibc's headers.

From Epic-Drytu's R run on Fedora 45 ([#23](https://github.com/lucas-gonzales-dev/pkgpls/pull/23)),
which also makes `tests/e2e/r-packages.sh` run on Fedora and Alpine (24 of its 25 CRAN packages
built on Fedora): `libudunits2.so was not found` (units) names udunits2's development package on
Fedora, RHEL (EPEL), openSUSE and Alpine, where only its runtime library was known.

And of `tests/e2e/go-source.sh`: 20 more cgo packages (PortAudio, libvirt, libusb, seccomp,
OpenGL, ImageMagick, libvips, Tesseract, CZMQ, LXC, MuPDF, FFmpeg, ODBC, PAM and others) on
Fedora 45 and Debian 13. pkgpls named the right packages for every one that needed them but
go-ceph, which Jev agreed was a missing package:

- Ceph's client headers, `rados/librados.h`, `rbd/librbd.h` and `cephfs/libcephfs.h`, name
  their development packages on Debian, Ubuntu, Fedora and openSUSE, where only the runtime
  libraries were known.

And of `tests/e2e/gem-source.sh`: 18 more gems with native code (libxml-ruby, ruby-libvirt,
pcaprub, ruby-augeas, tiny_tds, gdbm, psych, readline-ext, ruby-odbc, taglib-ruby, cairo and
others) on Fedora 45 and Debian 13. Jev put 4 of the Fedora failures and 5 of the Debian ones down
to a missing package that pkgpls had no answer for; with these fixes all five gems build on both
(libxslt-ruby wants a libxml2 function that 2.14 removed, and ruby-jq clones and builds its own jq).

- ruby-gnome's `checking for cairo version (>= 1.2.0)... no (nonexistent)` (cairo, and glib2,
  gtk3 and the rest of them) names the module.
- mkmf's `checking for pkg-config for augeas... not found` also names `pkg-config`: mkmf says the
  same when the program is missing, as it is next to Debian's ruby-dev, and then it went on asking
  for a library that was already there (ruby-augeas, ruby-libvirt).
- `-lgdbm`, which has no pkg-config module, names the package with `gdbm.h`. A library with no
  other answer gets the package of the header with its name.
- FreeTDS's `sybfront.h` (tiny_tds).
- Less to install for what a build only tried: readline-ext takes GNU readline or libedit, and
  one terminal library, and had been told to install all of them; mkmf's checks for Solaris's
  `-lnsl` and `-lsocket`, which every extension runs (openssl), no longer name `libnsl2-devel`.

The logs of all those failed builds, 222 of them, read again for 14 releases: of the 105 names that
at least two releases have, the larger distros answered 102 to 105, but Void and Wolfi only 89. Now
Void answers 100 and Wolfi 93.

- Void's index lists no programs, and Wolfi's versioned packages (`clang-23`, `go-1.27`) do not
  list theirs under the plain name. 24 more programs have an answer on Void (`pkg-config`, `clang`,
  `cargo`, `go`, `meson`, `m4`, `pg_config` and others), and 5 on Wolfi (`pkg-config`, `clang`,
  `go`, `npm`, `protoc`). Each name was checked against the distro's own repository.
- Void's index declares pkg-config modules only for some packages. The map builder now reads the
  list of files at the start of the other development packages: of the 1963 modules that Debian,
  Ubuntu, Fedora, Tumbleweed, Arch and Alpine all have, Void went from 1203 to 1907. Among the new
  ones are `libcrypto`, `jansson`, `libssh2`, `fmt` and `gtest`, and what has no development
  package of its own: `nlohmann_json`, `pybind11`, `rapidjson`, `asio`, the X11 protocol headers.
- Void's programs: from 48 to 17148. The index declares most of them, which the map builder did
  not read; the rest come from the lists of files. Of the 8491 programs that Debian, Fedora,
  Tumbleweed, Arch and Alpine all have, Void now has an answer for 7347.
- The agent hook no longer offers to install on this machine what was missing inside `bwrap`,
  `chroot`, `systemd-nspawn`, `unshare`, `proot`, `flatpak-builder`, `pbuilder` or `sbuild`. As
  with Docker, it asks for the distro of that system.
- On Void, the development packages for augeas, Avahi's `dns_sd.h`, libgpg-error, czmq, libedit,
  libmagic and libseccomp. On Wolfi, FreeTDS and udunits2.

Amazon Linux 2023 now includes SPAL, Amazon's supplementary repository of packages built from EPEL,
with half as many pkg-config modules again (1405 to 2112): FFmpeg, PortAudio, Tesseract, HDF5,
libvips, libgphoto2 and others. They are marked `(SPAL)`, the install command adds the repository
first (`dnf install -y spal-release && dnf install -y portaudio-devel`), and `pkgpls verify` knows
its key. With the headers from that command, pyaudio and h5py build on Amazon Linux. FreeTDS,
udunits2 and `ruby`, from the main repository, have an answer too.

And of `tests/e2e/pip-source.sh` on Ubuntu 22.04 and 24.04, 42 packages with native code: 35 build
on 22.04 and 36 on 24.04. The rest want a newer library than Ubuntu has (pygit2, gdal, pillow-heif,
confluent-kafka, and on 22.04 pyproj and PyGObject), a header that Python 3.11 removed (sasl), or
a header that the installed TagLib lacks (pytaglib).

- Meson with no pkg-config program (`Dependency lookup for geos with method 'pkg-config' failed:
  Pkg-config for machine host machine not found`, shapely) names `pkg-config` and the module.
- pyproj's `Minimum supported PROJ version is 9.2.0, installed version is 8.2.1` and pygit2's
  `You need a compatible libgit2 version (1.9.x)`: pkgpls says that the installed library has the
  wrong version, instead of nothing. The same for GDAL's `require at least libgdal 3.13.4, but
  3.4.1 was found`. For pillow-heif's `requires libheif >= 1.23.4` it no longer
  says to install the package that is already there.

Modules that a distro has the library for, but does not declare: on RHEL and Amazon Linux the
development packages of LAME, SuiteSparse, double-conversion, qhull, OpenCL, jq, FastCGI, pybind11
and others now have an answer, each checked in the distro's repositories. And headers that had none
anywhere: `CL/cl.h` (OpenCL), `umfpack.h` and `cholmod.h` (SuiteSparse), `libqhull_r/`.

@adjenk ran the same script on openSUSE Tumbleweed (#26), where 13 of the default 15 packages build,
and found that `pg_config` is not in `postgresql-devel` there: psycopg2 now gets
`postgresql-server-devel`, which has it and requires the headers.

From the seventeenth trial, of projects that pip alone does not build on openSUSE: a project whose
`setup.py` calls CMake for its modules is no longer asked to build two of them at the same time, for
they share a folder (spt3g); the Rust compiler that setuptools-rust asks for in words is installed;
Open MPI is installed on openSUSE and Fedora, and its compilers, that are in no folder of PATH there,
are given to the build; a project that tries the compiler with code that SUSE's Python makes an error
of is built without that error (galsim); and numpy, pandas, polars or scipy is brought when a project
says that it does not load without it (pyreadr). When a build puts a library of its own in
`/usr/local` and the loader was not told, `ldconfig` is run (spt3g).

More builds that no package helps are made in another way, each told on screen. A project that asks
PyPI for a part of Python or of setuptools gets setuptools itself (eqcorrscan); one that reads its
version with `exec()` in a function gets the `exec()` from before Python 3.13 for its build (mmcv);
one that asks for a pybind11 older than this Python gets a later one (pp-sketchlib); and where pip
leaves what a build needs in two folders, `lib` and `lib64`, it is brought to one (coal). CMake's
request for a package is also read when its name is on the next line (Boost.Program_options).
`jni.h` and `javac` have their JDK on openSUSE Leap, Fedora, RHEL, Amazon Linux and Arch, and a
build that talks to Java gets `JAVA_HOME`. A project that does not load without something that it
calls optional gets that, in the version that it asks for (Apache Sedona, PySpark). Libraries that
a module names one at a time are all installed (OpenCV), an MPI out of the loader's folders is
linked in the virtual environment, where mpi4py looks first, and modules that a project left out
for want of PyTorch are built with it. On x86_64 with no NVIDIA card, `pkgpls run --install` takes
the PyTorch that a project asks for from PyTorch's own index for processors: 0.2 GB in the place of
3, and no build asks for CUDA for having found it. It says so, and `PIP_INDEX_URL` or an index in
the command keeps the choice. Doxygen, Sphinx and LaTeX are no longer installed because CMake said
that it went on without them, when it is another thing that failed. A build that lacks scipy or
says in its own words that it requires torch gets it, one that writes a version as `>=3.6.*`, which
no tool takes now, is read without the asterisk, and CMake's GD has its package. A module that does
not load is built again with the path to the MPI that it is linked with, and with the CBLAS that
openSUSE's GSL leaves out. A source written in the Cython of before 3 is built with the rules of
that one, where the new ones stop it. More than one thing that a project forgot to declare is
brought, pybind11 too, and so is FFTW for OpenMP. A build that looks for its libraries only in
conda's folder gets the system's. C++ that an older Cython wrote is made again too, as C was. On
Alpine, 44 headers of glibc that musl does not have were answered with musl's package: now with the
one that has them, or with none. A header that a source forgot is read also in the lines that CMake
cuts.

## 0.5.7 (2026-12-21)

Fewer tool calls for agents. In the Gemini runs of [docs/benchmark.md](docs/benchmark.md), most
of the calls with pkgpls were not answers: reading the tools' schemas, asking `find_package`
again with the distro, one call per library, `scan_files` once per release, then `dpkg -l`.

- `find_package` over MCP answers for this machine's release when no distro is given, as
  `scan_files` did; `"distro": "all"` gives every release.
- `verify_packages` says which packages are installed already (apt for now).
- The tool descriptions and the instructions ask for the whole output in one call, one
  `verify_packages`, and `where_runs` instead of `scan_files` for each release.
- `GEMINI.md` lists each tool's arguments, so Antigravity need not read the schema files first.
- The agent hook can ask a fast classifier (TypeSafe's Jev, or a model served on this machine)
  whether a command hit the error it shows or only read it, and stay quiet on the second
  (`pkgpls.gate`). Off unless `PKGPLS_GATE_URL` is set. On 63 real firings, 24 of them noise, it
  silenced 13 of the noise and none of the 39 that helped, for 0.2 s when the hook would speak.

## 0.5.6 (2026-12-21)

- `-lstdc++` (a cgo package wrapping C++, such as grocksdb) is `gcc-c++` on Fedora, RHEL, Amazon
  Linux and openSUSE: their `libstdc++-devel` has the headers, but `libstdc++.so` comes with
  `gcc-c++`. Found by rerunning Epic-Drytu's Go test on Fedora 45
  ([#16](https://github.com/lucas-gonzales-dev/pkgpls/pull/16)).
- pkgconf's short error, `Package 'gdk-3.0' not found` with nothing else, names the module. gotk3's
  build log on Fedora had only that, and pkgpls read nothing in it.
- `tools/triage.py` sorts the builds an e2e run could not finish by why they failed (a missing
  package, a version too old, a bug in the package, the environment) with TypeSafe's Jev, and shows
  what pkgpls reads in the logs of the missing ones. On 18 hand-labelled logs (`tests/triage/`) it
  agrees on 17, in about 0.2 s each, and the one it missed it gave 0.19 confidence. Optional: it
  needs a TypeSafe key, and does nothing without one. The short pkgconf error above is the first
  rule it found.
- `find --distro` answers from that release's map alone when it has the name. It read all 22
  maps first, which made the first error of a session wait 1.3 to 1.7 s on a cold disk; the
  profile goes from 1.7 s to 0.25 s.
- [docs/benchmark.md](docs/benchmark.md): five models, two families, with and without pkgpls.
- `tests/agents/run-agy.sh` runs the agent battery on Antigravity's CLI, with Gemini models.
- The Gemini extension and the Claude Code plugin start the MCP server the same way: `pkgpls` if
  it is installed, else `uvx`, else `pipx run`. Installed into Antigravity (`agy plugin install`)
  on a machine without uv, the extension's `uvx` started nothing, and nothing said so.
- `tests/e2e/npm-source.sh` runs on Fedora and Alpine, by Epic-Drytu
  ([#18](https://github.com/lucas-gonzales-dev/pkgpls/pull/18)). Testing it on Alpine 3.25
  showed that npm 12 runs no install script unless `package.json` allows it, so the script
  passed without building anything; it now allows the package under test.
- `tests/agents`: the tasks and the grader of the agent battery in the README, to run with any
  agent CLI.

## 0.5.5 (2026-12-21)

Most of this release comes from one pull request: adjenk ran the PyPI build test on Fedora 45
([#17](https://github.com/lucas-gonzales-dev/pkgpls/pull/17)) and wrote down, for each package
that did not build, what pkgpls said and what was right. Each of the four rows is fixed here.

- `cairo-gobject.h` and `-lcairo-gobject` are `cairo-gobject-devel` on Fedora, not `cairo-devel`.
  A header named after a sub-module of its package's module (`cairo-gobject` of `cairo`) now
  takes that module's package where the release has one. PyGObject builds.
- `-lltdl` has an answer: libltdl has no pkg-config module, and the indexes list `libltdl.so.7`,
  not the `libltdl.so` the linker wants. `-lfoo` is also looked up as `libfoo.so` where an index
  has it. xmlsec builds.
- Names a build tries one after another (`mysqlclient`, `mariadb`, `mysql_config`) give one
  package, not one each: on Fedora, `mysql-devel` and `mariadb-connector-c-devel` conflict and
  dnf refused all three together.
- M2Crypto's `RuntimeError: gcc -E ended with return code 1`, which hides gcc's own message, is
  read as missing OpenSSL headers.
- A package name the package manager does not know, as in `E: Unable to locate package
  libasound2`, gets the package with the same files in this release (`libasound2t64`), from
  apt, dnf, yum, zypper, apk, pacman and xbps. When this release only has another version
  (`libtiff5`, `libtiff6`), it says so instead of naming one that a program built for the old one
  would not run with. A name no release has is said to be unknown, without a link to report it.
- The agent hook cries wolf less: a command that starts with `R=/some/dir; cd $R; ...` counts as
  reading code like any other, and so does `gh`, which shows issues and pull requests that quote
  build logs. Its answers no longer show the internal `bin:` and `package:` prefixes.
- `tests/e2e/pip-source.sh` runs on Fedora and Alpine too, by adjenk
  ([#17](https://github.com/lucas-gonzales-dev/pkgpls/pull/17)).

## 0.5.4 (2026-12-21)

- The Claude Code plugin finds pkgpls in `~/.local/bin`, where pipx puts it, also when the PATH
  lacks it. In a desktop app opened before that directory existed, the MCP server failed to start
  and the hook did nothing, without a word.
- Reads a header that was looked for and is not there: `ls: cannot access '/usr/include/gdbm.h'`.
  Agents look before they compile, and in the first test with a real session the hook saw that
  output and said nothing.
- Reads the message that Ubuntu's interactive shell prints for a missing program, in any
  language: `Command 'pipx' not found, but can be installed with:`. A typo (`did you mean`) is
  not taken for one.
- Reads a missing program, compiler or library in the words of 20 more tools, among them make,
  zsh, fish, BusyBox, CMake, Meson, autoconf, node-gyp, npm, rustc, Java, Ruby, Cabal, Zig, mold
  and .NET. Of 62 errors collected from such tools, 17 got the right package before and 52 do now.
- The agent hook cries wolf less: it ignores an error that a command only quotes from source code
  (`grep`, `git diff`), and a program that is installed on this machine.
- The hook also reads the output that Codex, Gemini CLI and Qwen Code hand to a hook. This was
  tested with payloads written from their documentation, not yet inside those programs.
- The MCP server takes the arguments that smaller models tend to send: a list written as text,
  arguments as a JSON string, and a distro called `Ubuntu 24.04 LTS`, `noble` or
  `debian:trixie-slim`.
- `tests/e2e/go-source.sh` runs on Fedora and Alpine too, by Harshil Srivastava
  ([#16](https://github.com/lucas-gonzales-dev/pkgpls/pull/16)).

## 0.5.3 (2026-12-21)

- Faster when a release lacks some of the libraries: each map is opened once, not once per missing
  library, and a library is looked up by its name instead of reading the whole map. `check` on
  PyQt6 (255 native files) went from 2.7 s to 1.0 s, with the same output.
- The README, the package description, the plugin, the extension and the registry entry say what
  pkgpls does today. The speed table was measured again: `find` takes about 0.35 s, not the 0.15 s
  that it said, and the package takes about 8 MB, not 3.
- A test keeps the version that every page names, and some of the README's examples, in step.

## 0.5.2 (2026-12-21)

- The README, and so the page on PyPI, says what is new.

- Tells a library that is missing from one that is there with a version the build does not take.
  pkgconf's `Package 'glib-2.0' has version '2.84.4', required version is '>= 2.990'` got no
  answer, and CMake's `Could NOT find ZLIB: Found unsuitable version` got the package that was
  already installed. `find`, the MCP server and the agent hook now say which version is needed,
  which one is there, and that installing it again changes nothing. Reads pkgconf, pkg-config,
  Meson, CMake and confluent-kafka-go. The hook says it only when the command failed, as an
  optional dependency may be too old without harm.

## 0.5.1 (2026-12-20)

- `_dbm` and `_gdbm` of a Python built from source get their package on every release
  ([#1](https://github.com/lucas-gonzales-dev/pkgpls/issues/1)): `gdbm.h` and `ndbm.h` are in
  the tables, as gdbm has no pkg-config module. On RHEL 9 and 10, `gdbm-devel` is in CRB, and
  the command enables it.
- Rust crates on Fedora 45 and Alpine 3.25 ([#10](https://github.com/lucas-gonzales-dev/pkgpls/issues/10)):
  all 12 of `tests/e2e/cargo-source.sh` build on both, and the script now runs on Debian,
  Fedora and Alpine. On Alpine, `mysqlclient.pc` gives `mariadb-connector-c-dev`, whose
  `mysql_config` mysqlclient-sys and Python's mysqlclient use.
- Go with cgo ([#11](https://github.com/lucas-gonzales-dev/pkgpls/issues/11)). Go's own error for
  a missing program, `exec: "pkg-config": executable file not found in $PATH`, is read: cgo runs
  pkg-config, and without it 9 of 15 packages got no answer. Now 12 of the 15 build in a clean
  Debian 13 (`tests/e2e/go-source.sh`); the other 3 need newer RocksDB or librdkafka than
  Debian has, or fail in their own code.
- `CXXABI` and `GCC` symbol versions are compared too, besides GLIBC and GLIBCXX
  ([#2](https://github.com/lucas-gonzales-dev/pkgpls/issues/2)). A program built with a newer
  GCC can need `CXXABI_1.3.15` from libstdc++ or `GCC_14.0.0` from libgcc_s: `scan`, `check` and
  `where` say which releases lack them, and `find` and the agent hook explain them, as for glibc,
  instead of offering a package. Each release's values were read from its own libstdc++ and
  libgcc_s. Checked against `ldd` on six clean systems: 5280 verdicts out of 5280 the same,
  `tools/loader_agreement.py`.
- Fedora 44 and 45 and openSUSE Leap 15.6 are read with their update repositories. A clean
  openSUSE 15.6 has GCC 15's libstdc++, not the release day's, and pkgpls said a GCC 14 program
  would not run there when it does. Leap 15.6's index is also no longer mixed with other CPUs'
  packages (453 entries such as `ld64.so.1`).
- `scan` follows `dlopen` in native files ([#3](https://github.com/lucas-gonzales-dev/pkgpls/issues/3)).
  A native file that imports `dlopen` is read for the library names written in it, which are
  listed apart, as possibly opened, like those of Python code. A library the wheel already
  bundles, under the name auditwheel gives it, is left out. On five real wheels: pygame 16
  names that SDL loads (X11, Wayland, OpenGL, EGL), OpenCV `libOpenCL.so.1`, and nothing false.
  The search starts with a literal `lib`, so a 343 MB wheel takes 1.2 s, not 10.
- ARM64 ([#4](https://github.com/lucas-gonzales-dev/pkgpls/issues/4)). On an aarch64 machine, and
  with `--arch aarch64` for `scan` and `where`, the answers come from each release's ARM64 index:
  21 releases (Arch Linux has no official port). Only what differs from x86-64 is shipped, 324 KB
  in all: on Debian 13, 244 entries that exist only on ARM64 or differ, such as the ARM64 loader
  and Arm NN, and 1,742 x86-64 ones, such as libquadmath, that are no longer suggested there.
  `tools/build_index.py --arch aarch64` builds them, and openSUSE Leap's RPMs, one repository
  for every CPU, are now read for the CPU asked for.
- A pre-commit hook, `pkgpls-check`, that runs `pkgpls check` on the paths in its `args`
  ([#7](https://github.com/lucas-gonzales-dev/pkgpls/issues/7)).
- When no release packages a library, `find` prints a link to a "wrong or missing package" issue
  with the distro and the library already filled in. Nothing is sent: the link is only printed.
- One-click install in Cursor and VS Code (buttons in the README, running `uvx pkgpls mcp`), and
  a Gemini CLI extension: `gemini extensions install https://github.com/lucas-gonzales-dev/pkgpls`.
- Reads errors in 19 languages. On a machine set to Portuguese, Spanish, German, Russian, Chinese
  or Japanese, bash, the loader, GCC and ld write their errors in that language
  (`comando não encontrado`, `erro fatal`, `Datei oder Verzeichnis nicht gefunden`); the words
  come from their own catalogs at the Translation Project
  ([tools/build_translations.py](tools/build_translations.py)).
- Names the package for a missing program, as a multi-distro command-not-found:
  `bash: protoc: command not found` gives protobuf-compiler on Debian and Fedora, protoc on
  Alpine, protobuf on Arch. Programs come from the same indexes as libraries, for 21 releases
  (Void's index has no file lists), and are read only when a program is missing, so library
  lookups stay as fast ([#9](https://github.com/lucas-gonzales-dev/pkgpls/issues/9)).
- Reads the failures of R packages built from source: a missing library file
  (`Configuration failed because libudunits2.so was not found`), `pkg-config knows about X... no`
  and autoconf's `checking for f in -lX... no`. Measured on 25 CRAN packages in a clean Debian 13:
  all 25 build and load ([tests/e2e/r-packages.sh](tests/e2e/r-packages.sh)).
- Reads the failures of Python packages built from source: Meson's two newer wordings
  (`Dependency "cairo" not found (tried pkg-config)`, `is required but not found`), lxml, Pillow,
  xmlsec, mysqlclient and pycurl. Measured with pip on 15 PyPI packages in a clean Debian 13:
  14 build, up from 5 ([tests/e2e/pip-source.sh](tests/e2e/pip-source.sh)).
- Measured with npm on 12 packages with native code in a clean Debian 13: 10 build; the other two
  need a newer curl and a fix for GCC 14 ([tests/e2e/npm-source.sh](tests/e2e/npm-source.sh)).
  On Debian and Ubuntu, `gssapi/gssapi.h` (the `krb5-gssapi` module) now gives libkrb5-dev, MIT
  Kerberos, not heimdal-dev, which keeps its headers where compilers don't look.
- Reads Ruby gem failures (mkmf): `checking for -lX... no`, `checking for f() in -lX... no`,
  `checking for pkg-config for X... not found`, and rmagick's `Can't find the ImageMagick library`.
  When the output points to an `mkmf.log`, the last check in it, the one that stopped the build,
  is read first: from the command line, the MCP server and the Claude Code hook. Only regular
  files are read, and only their last megabyte. Measured on 11 gems in a clean Debian 13: all 11
  build, up from 6 ([tests/e2e/gem-source.sh](tests/e2e/gem-source.sh)).
- Reads Rust build scripts better. When pkg-config itself is missing, the module it was asked
  for is named too (`pkg-config --libs --cflags alsa` gives pkg-config and libasound2-dev at
  once). mysqlclient-sys's `Did not find a compatible version of libmysqlclient` and clang-sys's
  (and bindgen's) `couldn't find any valid shared libraries matching: ['libclang.so'` are read,
  and on Debian and Ubuntu `libclang.so` gives libclang-dev. Measured with cargo on 12 crates in
  a clean Debian 13: the 7 that need a system library all build after one install
  ([tests/e2e/cargo-source.sh](tests/e2e/cargo-source.sh)).
- A library asked for without a version is the newest one even when its version has dots:
  `libclang.so` gives Fedora's clang-libs (libclang.so.21.1), not the clang17-libs compat package.
- `checking for brew... no` and other package managers a build looks for are not missing
  programs, and `-lgit2...` is not a library name.
- A log that is not UTF-8 (from a Latin-1 machine, or with binary in it) is read, where it
  stopped with a traceback.
- Any missing `*-config` program is read, and 91 of them lead to a package (gsl-config,
  gdal-config, geos-config, krb5-config, sdl2-config, mysql_config...), mapped from Debian's file
  index.
- Maps refreshed on 19 December 2026: 11 of the 22 changed since 0.5.0, mostly new library
  versions (Arch rebuilt its Haskell packages).
- A log that names both `Magick++.h` and the `Magick++` module gives one package, not two that
  conflict.

## 0.5.0

- A Claude Code plugin. After each shell command, its hook reads the output; when the command
  failed for a missing library, header or module, it names the package for this machine's
  release, checks where the package manager would take it from, and gives Claude the install
  command. Nobody has to paste the error. Normal output costs about 0.08 s.
- `pkgpls verify` and the MCP tool `verify_packages` tell, for each package, which repository
  this machine would install it from and whether that repository's signatures are checked:
  official, third-party, unsigned or not found. They read apt, dnf (4 and 5), apk, pacman,
  zypper and xbps, without root and without changing anything.
- The MCP server tells agents to call `find_package` themselves when a command fails, to install
  only official packages and to ask the user before any other.
## 0.4.0

- Renamed from sysneeds to pkgpls: the package, the command, the module and the repository.
  The old command name is gone; `pip install sysneeds` now installs pkgpls.
- Package names are checked each time a map is read, not only when it is built, so a tampered map
  cannot put a shell command into an install line.
- The MCP server refuses requests over 4 MiB of text or 256 paths, and survives messages nested
  too deeply to parse.
- The build backend is pinned and builds are reproducible. Workflow checkouts no longer keep the
  GitHub token. SECURITY.md lists the threats and the defence against each.

## 0.3.0

- `pkgpls mcp` serves `find`, `scan` and `where` to coding agents over the Model Context
  Protocol, in its stateless 2026-07-28 version and the earlier ones. The tools only read.
- `find` reads build errors: missing C headers from GCC and Clang, `-lfoo` from the linker,
  pkg-config modules from pkg-config, Meson and Cargo, and `pg_config` and other `*-config`
  programs. A header leads to the package with its development files on every distro.
- `find` takes a whole build log on stdin and keeps only what its errors name.
- `find` reads CMake (`Could NOT find ZLIB`, missing `Qt6Config.cmake`) and autoconf
  (`checking for zlib.h... no`) errors. 1,078 CMake package names lead to their packages.
- `find` reads Rust's `openssl-sys`, R's configure scripts, cffi's names such as `gobject-2.0-0`,
  and the ways build tools say that `pkg-config` itself is missing.
- CUDA libraries such as `libcudnn.so.9` lead to NVIDIA's wheels on PyPI, one per CUDA release, read
  from the wheels themselves. Libraries of the NVIDIA driver, such as `libcuda.so.1`, are never
  matched to a distro package: pkgpls explains where they come from.
- `find` reads what a Python built from source lacks: pyenv's warnings, CPython's `configure`
  lines and `No module named '_lzma'`. `No module named '_tkinter'` alone gets no answer, because
  the system Python packages tkinter apart.
- In a whole configure log, probes such as `checking for bluetooth.h... no` are used only when
  nothing else names what is missing, since configure scripts probe for many optional headers.
- When a release lacks a library that others ship, such as `libssl.so.1.1` on Ubuntu 24.04,
  `find` and `scan` say which version the release has, that the program was built for an older or
  newer release, and which releases ship it, instead of "not found".
- `scan` and `check` list libraries that Python code opens by name with `ctypes` or `cffi`, apart
  from the others, because they can be optional.
- RHEL family: packages that are only in CRB or EPEL are marked, and the install command enables
  the repository.
- `find --format packages` prints only package names, and `find --format json` adds the install
  command for each distro.
- Answers come about twice as fast: the maps are searched as text instead of being parsed.
- openSUSE: packages cut down for building the distro (`-mini`) and 32-bit packages are no longer
  suggested.

## 0.2.0

- `pkgpls find` names the package behind a library or a pasted error, on every distro.
- `pkgpls where` tells which distros can run a program, and why not.
- `scan` and `check` fail when a file needs a newer GLIBC or GLIBCXX than the system has.
- New distros: RHEL, Rocky, AlmaLinux and CentOS Stream 8 to 10, Amazon Linux 2023, openSUSE Leap
  and Tumbleweed, Void, Wolfi, Debian 11 and Ubuntu 20.04. Derivatives such as Linux Mint are
  recognised by the base they declare.

- Files that change, shrink or vanish during a scan no longer stop it.
- Forbidden paths, system files that are not UTF-8, narrow terminal encodings, closed pipes, full
  disks and Ctrl+C end with a clear result instead of a traceback.
- A crafted file can no longer use more than a few megabytes of memory.
- Kernel files that block their reader, such as `/proc/kmsg`, are skipped.
- The Action no longer imports Python modules from the project it scans.
- Library names can no longer imitate GitHub Actions log commands or break the job summary.
- Install commands for the current machine leave out `-y`.
- `libjack.so.0` maps to the default `libjack-jackd2-0`. `libjack0` would make apt remove it. The
  same goes for `libappindicator3.so.1`, `libc++.so.1` and `libomp.so.5`.
- Maps no longer name a fixed version of the NVIDIA driver.
- Unattended apt commands include `--no-remove`.
- Packages that Ubuntu no longer publishes are left out of the maps.

## 0.1.0

First release: `scan` and `check` for Debian, Ubuntu, Fedora, Alpine and Arch, and a GitHub Action.
