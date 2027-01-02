"""What a project does, by what it brings itself: an example of its help, or its own tests.

That it loads is not that it works, and agents know it: after `pkgpls get` each model read manuals
to write a small use of each project, up to 13 commands of them. R's examples and Perl's t/ are
made to be run, by CRAN and by CPAN. What Ruby's README shows is not, and is not run here.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TESTS_AT_ONCE = 4
MAX_TESTS = 4  # seconds: tests that take minutes are not for here
MAX_SAID = 1 << 20
MAX_LINES, MAX_WIDE = 12, 110  # of a manual
_NAME = "PKGPLS_NAME"
_CODE_OF: dict[str, list[str]] = {}  # of the example that ran, for each package of R
_GAVE: dict[str, list[str]] = {}  # the last lines that an example printed

# The help that has the name of the package comes first, and then those that use most of it, until
# one runs: of glpsol it was glpk_version(), and no agent took that for its work. What it prints is
# shown, for Haiku 5.5 tried by hand all that was only said to have run. What their authors say
# not to run, \\dontrun, is not run here either. \\donttest is of what can be slow, and CRAN's own
# check runs it: two of those are tried after the others, for QF has no other. They run
# where R runs them, in the global environment, and what is ours is in another: what Rserve's
# defined was not found by Rserve, and that error was shown as its result
_R_TRIES = """local({
p <- Sys.getenv("PKGPLS_NAME"); suppressPackageStartupMessages(library(p, character.only = TRUE))
grDevices::pdf(NULL); why <- NULL; tries <- late <- 0
db <- tools::Rd_db(p); names(db) <- sub("[.]Rd$", "", names(db))
codes <- list(); much <- numeric(); slow <- character()
for (donttest in c(FALSE, TRUE)) for (one in setdiff(names(db), names(codes))) {
  code <- tempfile()
  tools::Rd2ex(db[[one]], code, commentDontrun = TRUE, commentDonttest = !donttest)
  if (!file.exists(code)) next
  lines <- tryCatch(parse(code), error = function(e) NULL)
  uses <- intersect(all.names(lines), getNamespaceExports(p))
  if (!length(uses)) next
  codes[[one]] <- code; much[[one]] <- (one == p) * 1000 + length(uses) + min(length(lines), 9) / 10
  if (donttest) { slow <- c(slow, one); much[[one]] <- much[[one]] - 1e6 }
}
gives <- character()
run <- function(code, shows) tryCatch({ setTimeLimit(elapsed = 6, transient = TRUE)
  rm(list = ls(globalenv()), envir = globalenv())
  gives <<- capture.output(suppressWarnings(suppressMessages(
    source(code, globalenv(), print.eval = shows))))
  NULL }, error = conditionMessage)
# Eleven examples of RMySQL are `if (mysqlHasDefault()) {...}`. Without a server they do
# nothing, and it was said that one of them ran
waits <- function(code) {
  lines <- Filter(function(e) !(is.call(e) && as.character(e[[1]])[1] %in% c("library", "require")),
    as.list(parse(code)))
  if (!length(lines)) return(NULL)
  no <- function(e) identical(tryCatch(eval(e, globalenv()), error = function(x) NA), FALSE)
  idle <- vapply(lines, function(e) is.call(e) && identical(e[[1]], as.name("if")) &&
    length(e) == 3 && no(e[[2]]), NA)
  if (all(idle)) paste(deparse(lines[[1]][[2]]), collapse = " ")
}
# Of ordmonoreg it was shown how its data are made, and the call was cut. Haiku 5.5 took ten tries
# to find how it is called. So where the call comes late: it, and only what it is made from
makes <- function(e, deep) if (is.call(e)) {
  does <- as.character(e[[1]])[1]
  if (does %in% c("<-", "=", "<<-")) all.vars(e[[2]])[1]
  else if (deep || does %in% c("for", "if", "while", "{"))
    unlist(lapply(Filter(is.call, as.list(e)[-1]), makes, TRUE))
}
shown <- function(code, one) tryCatch({
  lines <- parse(text = code, keep.source = TRUE); own <- getNamespaceExports(p)
  texts <- lapply(attr(lines, "srcref"), as.character)
  has <- function(names) which(vapply(lines, function(e) any(names %in% all.names(e)), NA))
  call <- c(if (one %in% own) has(one), has(own))[1]
  if (is.na(call) || sum(lengths(texts[seq_len(call)])) < 12) return(head(code, 11))
  wants <- all.names(lines[[call]]); keep <- call
  for (i in rev(seq_len(call - 1))) {
    e <- lines[[i]]; does <- if (is.call(e)) as.character(e[[1]])[1] else ""
    wanted <- any(makes(e, FALSE) %in% wants)
    if (wanted) wants <- c(wants, all.names(e))
    if (wanted || does %in% c("set.seed", "data", "attach")) keep <- c(i, keep)
  }
  if (sum(lengths(texts[keep])) < 20) return(unlist(texts[keep]))
  # The data of ordmonoreg take 40 lines. Its call says what it takes, and R runs the rest
  c(sprintf('# all of it, with its data: example(%s, package = "%s")', one, p), texts[[call]])
}, error = function(e) head(code, 11))
waiting <- character()
for (one in names(sort(-much))) {
  code <- codes[[one]]
  if (!is.null(wait <- suppressWarnings(waits(code)))) { waiting <- c(waiting, wait); next }
  if ((tries <- tries + 1) > 5) break
  if (one %in% slow && (late <- late + 1) > 2) break
  failed <- run(code, TRUE)
  if (!is.null(failed)) failed <- run(code, FALSE)  # what prints it can be only suggested
  setTimeLimit()
  if (is.null(failed)) {
    code <- readLines(code, warn = FALSE); code <- code[!grepl("^(###|[[:space:]]*#|$)", code)]
    code <- code[trimws(code) != sprintf("library(%s)", p)]  # it is said before them
    cat("\\n", paste0("pkgpls-code ", shown(code, one), "\\n"), sep = "")
    gives <- substr(gives[nzchar(trimws(gives))], 1, 90)
    cat("\\n", paste0("pkgpls-gives ", utils::tail(gives, 3), "\\n")[length(gives) > 0], sep = "")
    asks <- unlist(regmatches(code, gregexpr("requireNamespace[(][\\"'][A-Za-z0-9.]+", code)))
    for (other in unique(gsub("^.*[\\"']", "", asks)))
      if (!nzchar(system.file(package = other))) cat("\\npkgpls-without", other, "\\n")
    if (length(waiting)) cat("\\npkgpls-waits", length(waiting), waiting[1], "\\n")
    cat("\\npkgpls-ran its own example", one, "\\n"); quit(status = 0)
  }
  if (is.null(why)) why <- paste0(one, ": ", failed)
}
if (!is.null(why)) cat("\\npkgpls-not", gsub("\\n", " ", why), "\\n")
# Of RcppRedis nothing can be run without a server, and gpt-6-luna gave eleven commands to finding
# how its object is made. So what it says of its classes of C++, and the code that is not run
for (one in getNamespaceExports(p)) {
  made <- get(one, asNamespace(p)); if (!inherits(made, "C++Class")) next
  ways <- vapply(made@constructors, function(w) c(w$signature, w$docstring), c("", ""))
  ways <- gsub("std::(__cxx11::)?basic_string<char, std::char_traits<char>, std::allocator<char> >",
    "string", ways)
  ways[1, ] <- sub("[(]", ", ", sub("[)]$", "", ways[1, ])); ways[1, ] <- sub(", $", "", ways[1, ])
  cat("\\n", paste0("pkgpls-code new(", ways[1, ], ")  # ", ways[2, ], "\\n"), sep = "")
  cat("pkgpls-code # its methods: print(", one, ")\\n", sep = "")
}
most <- 0; best <- NULL
for (one in names(db)) {
  code <- tempfile()
  tools::Rd2ex(db[[one]], code, commentDontrun = FALSE, commentDonttest = FALSE)
  if (!file.exists(code)) next
  lines <- tryCatch(parse(code), error = function(e) NULL)
  uses <- length(intersect(all.names(lines), getNamespaceExports(p))) + (one == p) * 1000
  if (uses > most) { most <- uses; best <- c(one, code) }
}
if (!is.null(best)) {
  code <- readLines(best[2], warn = FALSE); code <- code[!grepl("^(###|[[:space:]]*#|$)", code)]
  code <- code[trimws(code) != sprintf("library(%s)", p)]
  cat("\\n", paste0("pkgpls-code ", shown(code, best[1]), "\\n"), sep = "")
}
})"""
_PERL_SAYS = """
my $m = $ENV{PKGPLS_NAME}; (my $f = "$m.pm") =~ s{::}{/}g; require $f;
(my $pod = $INC{$f}) =~ s/pm$/pod/; print -e $pod ? $pod : $INC{$f}
"""
_RUBY_SAYS = """
s = Gem::Specification.find_all_by_name(ENV["PKGPLS_NAME"]).max_by(&:version)
print Dir[s.gem_dir + "/README*"].min_by { |f|
  [f.end_with?(".html") ? 1 : 0, f =~ /README[._-](?!md|en|rd)[a-z]{2}([._-]|$)/ ? 1 : 0, f] } if s
"""

# The file of a gem has its name, or one with / or _ for -, or else is one that its folder has, or
# is deeper: rcee_packaged_tarball is rcee/packaged_tarball. The
# gems of Debian are not in the folder that they say, so each name is tried
RUBY_LOADS = """n = "{0}"
s = Gem::Specification.find_all_by_name(n).max_by(&:version)
abort "the gem #{{n}} is not installed" unless s
own = s.full_require_paths.flat_map {{ |d| Dir[d + "/*.{{rb,so}}"] }}
own = own.map {{ |f| File.basename(f, ".*") }}.sort
deep = s.full_require_paths.flat_map {{ |d| Dir[d + "/*/**/*.rb"].map {{ |f| f[d.size + 1..-4] }} }}
deep = deep.select {{ |f| f.tr("/-", "__") == n.tr("-", "_") }}
names = [n, n.tr("-", "/"), n.tr("-", "_"), n.delete_prefix("ruby-"), *own, *deep].uniq
why = nil
found = names.find do |f|
  require f
  true
rescue LoadError => e
  why = e if why.nil? || e.path != f
  raise if e.path != f
end
raise why unless found
puts "version #{{s.version}}"
"""
# After it: the files that call `blank?`, that only ActiveSupport gives, where nothing loaded it
_RUBY_LACKS = r"""
code = s.full_require_paths.flat_map do |d|
  Dir[d + "/**/*.rb"].map { |f| [f[d.size + 1..], File.binread(f)] }
end
has = /def (self\.)?blank\?|^\s*require\s*\(?["']active_support/n
calls = code.select { |_, text| text =~ /^[^#\n]*[\w\])]\.blank\?/n }.map(&:first).sort
calls = [] if "".respond_to?(:blank?) || code.any? { |_, text| text =~ has }
puts "pkgpls-calls #{calls.size} #{calls.first}" if calls.any?
{Logger: "logger", Open3: "open3", OpenStruct: "ostruct", Tempfile: "tempfile", CSV: "csv",
 FileUtils: "fileutils", SecureRandom: "securerandom", Shellwords: "shellwords", ERB: "erb",
 BigDecimal: "bigdecimal", Benchmark: "benchmark", YAML: "yaml", JSON: "json"}.each do |one, file|
  next if Object.const_defined?(one)
  said = /(require|autoload|defined\?|class|module)\b.*\b(#{file}|#{one})\b/n
  next if code.any? { |_, text| text =~ said }
  where = code.find { |_, text| text =~ /^[^#\n"']*(?<![\w:])#{one}(\.[a-z]|::[A-Z])/n }
  puts "pkgpls-unloaded #{one} #{file} #{where[0]}" if where
end
code.each do |path, text|
  call = /(?:`|\b(?:system|exec|spawn|shell|capture2e?|capture3|popen)\s*\(?\s*["'])([a-z]+) /n
  text.gsub(/^\s*#.*$/n, "").scan(call) do  # rugged speaks of `git diff` in a comment
    puts "pkgpls-runs #{$1} #{path}"
  end
end
"""
# What it adds to Ruby, for a README that shows no use: the methods of its modules, four levels down
_RUBY_HAS = """
seen = []
kinds = {req: "%s", opt: "[%s]", rest: "*%s", keyreq: "%s:", key: "[%s:]"}
asks = lambda do |mod, name|
  all = mod.method(name).parameters.map { |kind, one| kinds[kind] && kinds[kind] % (one || "...") }
  all.compact.any? ? "#{name}(#{all.compact.join(", ")})" : name.to_s
end
walk = lambda do |mod, deep|
  return if deep > 4 || seen.size > 11
  own = mod.singleton_methods(false).reject { |name| name.end_with?("=") }
  # What takes something does the work: of ruby-magic it showed version_array, and not buffer
  own = own.partition { |name| mod.method(name).parameters.any? { |kind, _| kind == :req } }.flatten
  seen << "#{mod}.#{own.first(6).map { |name| asks.(mod, name) }.join(", .")}" if own.any?
  mod.constants(false).sort.each do |c|
    one = mod.const_get(c) rescue next
    walk.(one, deep + 1) if one.is_a?(Module) && one.name.to_s.start_with?("#{mod}::")
  end
end
new = (Object.constants - before).sort.map { |c| Object.const_get(c) }
new.each { |one| walk.(one, 1) if one.is_a?(Module) }
puts "pkgpls-require #{found}", seen.uniq.map { |one| "pkgpls-has #{one}" }
"""


def _said(argv: Sequence[str], name: str, folder: str | Path, most: float = 15) -> tuple[int, str]:
    """Its status and output. What it leaves running is stopped with it."""
    env = {**os.environ, _NAME: name, "NONINTERACTIVE_TESTING": "1"}
    with tempfile.TemporaryFile() as out:
        try:
            process = subprocess.Popen(  # noqa: S603  # fixed words, and a name that was checked
                argv,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                cwd=folder,
                env=env,
                start_new_session=True,
            )
        except OSError:
            return 127, ""
        try:
            code = process.wait(most)
        except subprocess.TimeoutExpired:
            code = 124
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        out.seek(max(0, out.seek(0, os.SEEK_END) - MAX_SAID))
        return code, out.read().decode(errors="replace")


def tried(kind: str, name: str) -> str:
    """What was run and how it ended, or nothing if it brings nothing to run in a short time."""
    if kind == "gem":
        return _tested_gem(name) or _of_readme(name)
    if kind == "cran":
        with tempfile.TemporaryDirectory(prefix="pkgpls-try-") as folder:
            _, said = _said(["Rscript", "-e", _R_TRIES], name, folder)
        if ran := re.search(r"^pkgpls-ran (.{1,80}?) *$", said, re.M):
            _CODE_OF[name] = re.findall(r"^ ?pkgpls-code (.*)$", said, re.M)
            _GAVE[name] = re.findall(r"^ ?pkgpls-gives (.*)$", said, re.M)
            without = re.findall(r"^pkgpls-without ([\w.]+)", said, re.M)
            idle = re.search(r"^pkgpls-waits (\d+) (.{1,80}?) *$", said, re.M)
            rest = (
                f"; {idle[1]} more did nothing, for they want `{idle[2]}`, and here it is not so"
                if idle
                else ""
            )
            return f"{ran[1]} ran{rest}" + (
                f", but for a part that works only with {' and '.join(without)}, which it suggests:"
                f" if you use it, pkgpls get {' '.join(f'cran:{other}' for other in without)}"
                if without
                else ""
            )
        if code := re.findall(r"^ ?pkgpls-code (.*)$", said, re.M):
            _CODE_OF[name] = [*code, "# of this, nothing was run here"]
        stops = re.search(r"^pkgpls-not (.{1,160})", said, re.M)
        # It wants another package, that it only suggests: this says nothing of it
        if stops and not re.search(r"no package called|elapsed time limit|required", stops[1]):
            return f"its own example stops, {stops[1].strip()}"
    if kind == "cpan" and (built := _built_at(name)):
        return _tested(built, name)
    return ""


_WANTED_BY: dict[str, list[str]] = {}
_MODULE = re.compile(r"\b(?:[A-Z]\w*(?:::\w+)+|DBI)\b")
MAX_WANTED = 4


# The first code of a README is run if all it does is to call the gem: nothing of files, of other
# programs, of the network or of what stays running. http3's begins a server
_REACHES_OUT = re.compile(
    r"`|%x|\$|\.\.\.|://|[\"'][^\"'\n]*/[^\"'\n]*[\"']|\b(?:File|IO|Dir|Pathname|FileUtils|Tempfile"
    r"|Kernel|Process|Net|URI|ENV|ARGV|Thread|Signal|Rails|ActiveRecord|system|exec|spawn|fork|open"
    r"|eval|load|require_relative|gets|sleep|loop|at_exit|exit|abort|trap|\w*(?i:http|tcp|udp|socket"
    r"|server|client|connect|listen|bind|delete|remove|unlink|write|save|start|run|path|host)\w*)\b"
)
_RUNS_README = """x = TOPLEVEL_BINDING.eval(ENV["PKGPLS_CODE"])
puts "", "pkgpls-ran", "pkgpls-gives #{x.inspect[0, 90].tr("\\n", " ")}"
"""


def _of_readme(name: str) -> str:
    code: list[str] = []
    if path := manual("gem", name):
        with contextlib.suppress(OSError):
            code = _example(Path(path).read_text(errors="replace"))
    names = {name, name.replace("-", "/"), name.replace("-", "_"), name.removeprefix("ruby-")}
    asked = {word for line in code for word in re.findall(r"^\s*require\s+[\"']([^\"']+)", line)}
    rest = "\n".join(line for line in code if not re.match(r"\s*(?:require\b|#)", line))
    if not rest.strip() or not asked <= names or _REACHES_OUT.search(rest):
        return ""
    with tempfile.TemporaryDirectory(prefix="pkgpls-try-") as folder:
        run = ["env", "PKGPLS_CODE=" + "\n".join(code), "ruby", "-e", _RUNS_README]
        status, said = _said(run, name, folder, MAX_TESTS)
    if status or not re.search(r"^pkgpls-ran$", said, re.M):
        return ""  # it is not known whose fault it is, and the code is shown
    _GAVE[name] = re.findall(r"^pkgpls-gives (.*)$", said, re.M)
    return "the example of its README ran"


def skipped_for(name: str) -> list[str]:
    """The modules without which some of its tests skipped, as they say it."""
    return _WANTED_BY.get(name, [])[:MAX_WANTED]


_TAINT = re.compile(rb"#!.*\bperl.*\s-\w*([Tt])")


# t/all_tests.t of Net::WebSocket::EVx wants Net::EmptyPort: `get` said that it fails, and three
# models looked for the fault. With the module brought for it, it ran into the limit, for 10 s more
_LACKS = re.compile(
    r"^Can't locate \S+ in @INC \(you may need to install the ([\w:]+) module\)(?=.*? at t/)", re.M
)


def _perl_for(built: Path, file: str) -> list[str]:
    """As prove does: Perl stops at a first line with -T that its command does not have too. Four
    models looked for what was wrong with the t/1.t of PDL::Opt::GLPK, and it was this."""
    with contextlib.suppress(OSError), (built / "t" / file).open("rb") as said:
        if asks := _TAINT.match(said.readline(200)):
            return ["perl", f"-{asks[1].decode()}", "-Iblib/lib", "-Iblib/arch", f"t/{file}"]
    return ["perl", "-Mblib", f"t/{file}"]


_LOADS = re.compile(r"\b(?:use|require|can)_ok\b")
_ASKS_MORE = re.compile(
    r"\b(?:\w+_ok|ok|is|isnt|is_\w+|like|unlike|subtest|pass|fail|eq_\w+|test_\w+|cmp_\w+)\b"
)


def _only_loads(test: Path) -> bool:
    """Whether all it asks is that modules load. The one file of pEFL does only that, and the
    report said that it did its own work: two models saw it, and wrote a trial of their own."""
    try:
        text = test.read_text(errors="replace")[:100_000]
    except OSError:
        return False
    code = re.sub(r"^=\w.*?^=cut\b|^__(?:END|DATA)__.*|^\s*#.*?$|\s#.*?$", "", text, flags=re.M)
    return bool(_LOADS.search(code)) and not _ASKS_MORE.search(_LOADS.sub("", code))


# They look at how the manual is written. It was brought for Prima::Cairo, and all its tests ran
# once more, in 6 s, which told nobody whether it works
_OF_MANUALS = re.compile(r"(?:Test::)?Pod(?:::|$)|Test::(?:Spelling|CPAN|Kwalitee|Perl::Critic)\b")


# t/00prepare.t of URPM makes a package with rpmbuild. `get` said that it fails, and all eight runs
# of set 31 looked for the fault, which was not in URPM
_NO_PROGRAM = re.compile(
    r"Can't exec \"([\w.+-]{1,40})\": (?!Permission)"  # and why, in the language of its user
    r"|^(?:/bin/)?(?:ba|da)?sh: (?:line )?\d+: ([\w.+-]{1,40}): (?:command )?not found$",
    re.M,
)


def _tested(built: Path, name: str) -> str:
    """Those of its tests that end in a few seconds in all: Game::Brandubh has 37 files, and some
    of them take ten."""
    files = sorted(file.name for file in (built / "t").glob("*.t"))
    passed, works, skipped, start = 0, False, 0, time.monotonic()
    reasons: list[str] = []
    late = 0
    lacking: list[str] = []
    programs: list[str] = []
    fails: list[str] = []

    def run(file: str) -> tuple[int, str]:
        left = MAX_TESTS - (time.monotonic() - start)
        return _said(_perl_for(built, file), name, built, left) if left > 0 else (124, "")

    with ThreadPoolExecutor(TESTS_AT_ONCE) as pool:
        ran = list(zip(files, pool.map(run, files), strict=True))
    for file, (code, said) in ran:
        lacks = _LACKS.search(said) if code else None
        if lacks:
            lacking.append(lacks[1])
            continue
        if code not in (0, 124):  # beside others it may want the same port or file: now alone
            code, said = _said(_perl_for(built, file), name, built, MAX_TESTS)
        if code == 124:
            late += 1
            continue
        if code:
            programs += [one or other for one, other in _NO_PROGRAM.findall(said)]
            fails.append(file)
            continue
        skips = re.search(r"^1\.\.0\b(?: *# *skip\w*:? *(.*))?", said, re.M | re.I)  # all it has
        passed, skipped = passed + (not skips), skipped + bool(skips)
        works = works or not (skips or _only_loads(built / "t" / file))
        if skips and skips[1] and not re.search(r"\bauthor|\brelease", skips[1], re.I):
            reasons.append(skips[1].strip()[:80])
    if fails and not programs:
        return f"t/{fails[0]} of its own tests fails"
    programs = list(dict.fromkeys(programs))
    wanted = dict.fromkeys(m for said in reasons for m in _MODULE.findall(said))
    _WANTED_BY[name] = [f"bin:{program}" for program in programs]
    _WANTED_BY[name] += [module for module in wanted if not _OF_MANUALS.match(module)]
    if not works:
        return ""
    # Opus 5.6 read the log to know why 14 of 48 had not run
    why = [f"{skipped} skip themselves"] * bool(skipped)
    if reasons:  # and looked for the reason of the ten that skipped, to install what they want
        most = max(reasons, key=reasons.count)
        why[0] += f', {reasons.count(most)} for "{most}"'
    if lacking:
        wants = ", ".join(dict.fromkeys(lacking))
        why.append(f"{len(lacking)} not run, for want of {wants}, that only the tests load")
    if fails:  # one prepares what the others read
        calls = " and ".join(programs)
        why.append(f"{len(fails)} stop for want of {calls}, which they call")
    if late > passed:  # Sonnet 5.6 built it again with `cpanm --test-only` for them, 49 s
        everything = f"cd {built} && prove -j{TESTS_AT_ONCE} -b t"
        why.append(f"{late} not run, for the limit of {MAX_TESTS} s; all of them: {everything}")
    elif late:  # where the command was shown for one of 18, four runs of eight gave it 25 to 45 s
        why.append(f"{late} took more than the {MAX_TESTS} s that they have here")
    rest = f"{'' if fails else ', none failed'} ({', '.join(why)})" if why else ""
    return f"{passed} of the {len(files)} files of its own tests ran and pass{rest}"


_GEM_AT = """s = Gem::Specification.find_all_by_name(ENV["PKGPLS_NAME"]).max_by(&:version)
print s.gem_dir if s"""
# What measures how much of the code is tested, and the Gemfile of its authors, are not for here
_NOT_HERE = ("simplecov", "simplecov-cobertura", "coveralls", "codecov", "bundler/setup")
_QUIET = """module SimpleCov
  def self.method_missing(*) = self
  def self.respond_to_missing?(*) = true
  def self.start(*) = nil
  def self.const_missing(_) = self
  const_set(:Formatter, Module.new { def self.const_missing(_) = Class.new })
end
Coveralls = SimpleCov unless defined?(Coveralls)
"""
_RUNS_TEST = """gem ENV["PKGPLS_NAME"]
file = ARGV.shift
if file.end_with?("_spec.rb")
  begin require "rspec/core"; rescue LoadError; abort "pkgpls-wants rspec"; end
  exit RSpec::Core::Runner.run([file])
end
load file
"""
# rspec: 41 examples, 2 failures, 1 pending. minitest: 9 runs, 20 assertions, 0 failures, 1 errors
_COUNTS = re.compile(
    r"^(\d+) (?:examples?|runs|tests), (?:\d+ assertions, )?(\d+) failures?(?:, (\d+) errors)?"
    r"(?:, (\d+) (?:pending|pendings|skips))?",
    re.M,
)
# rspec: "  1) Id128 is one\n     Failure/Error: raise ...\n\n     JournalError:\n  No such file".
# minitest: "  1) Error:\nTestIOU#test_x:\nErrno::ENOSYS: Function not implemented"
_FAILS = re.compile(
    r"^ +1\) (?:(?:Failure|Error):\n(?P<test>\S+?)(?: \[[^\]\n]*\])?:\n(?P<says>[^\n]+)"
    r"|(?P<spec>[^\n]+)\n +Failure/Error:.*?\n\s*\n(?P<why>(?: {5}[^\n#]+\n){1,3}))",
    re.M | re.S,
)
MAX_GEM = 20 << 20


def _tested_gem(name: str) -> str:
    """The tests that a gem brings, in a copy of it. Haiku and Sonnet 5.6 made a journal by hand for
    systemd-journal, that brings one with its tests."""
    _, at = _said(["ruby", "-e", _GEM_AT], name, "/")
    gem = Path(at.strip() or "/nowhere")
    files = [*gem.glob("spec/**/*_spec.rb"), *gem.glob("test/**/test_*.rb")]
    files = sorted({*files, *gem.glob("test/**/*_test.rb")} - {gem / "test/test_helper.rb"})
    if not files or sum(one.stat().st_size for one in gem.rglob("*") if one.is_file()) > MAX_GEM:
        return ""
    with tempfile.TemporaryDirectory(prefix="pkgpls-try-") as folder:
        copy, quiet = Path(folder, gem.name), Path(folder, "quiet")
        shutil.copytree(gem, copy, symlinks=True)
        for one in _NOT_HERE:
            (quiet / one).parent.mkdir(parents=True, exist_ok=True)
            (quiet / f"{one}.rb").write_text("" if one == "bundler/setup" else _QUIET)
        begins = [
            "env",
            f"HOME={folder}",
            "ruby",
            f"-I{quiet}",
            "-Ispec",
            "-Itest",
            "-e",
            _RUNS_TEST,
        ]
        start = time.monotonic()

        def run(file: Path) -> tuple[int, str]:
            left = MAX_TESTS - (time.monotonic() - start)
            argv = [*begins, str(copy / file.relative_to(gem))]
            return _said(argv, name, copy, left) if left > 0 else (124, "")

        with ThreadPoolExecutor(TESTS_AT_ONCE) as pool:
            ran = list(pool.map(run, files))
    if any("pkgpls-wants rspec" in said for _, said in ran):
        _WANTED_BY[name] = ["rspec"]
    counts = [[int(n or 0) for n in one] for _, said in ran for one in _COUNTS.findall(said)]
    whole, failed, broken, skipped = (
        (sum(one) for one in zip(*counts, strict=True)) if counts else [0] * 4
    )
    passed = whole - failed - broken - skipped
    if passed < 1 or failed + broken > passed:
        return ""  # it is not known whose fault it is
    lost = sum(code == 124 or not _COUNTS.search(said) for code, said in ran)
    why = [f"{failed + broken} fail here"] * bool(failed + broken)
    if why and (first := next(filter(None, (_FAILS.search(said) for _, said in ran)), None)):
        says = " ".join((first["says"] or first["why"]).split())
        first_of_them = f"{(first['test'] or first['spec'])[:80]}: {says[:110]}"
        # "Systemd::JournalError:" would come out of cli._safe with a mark in it
        why[0] += f", the first is {first_of_them.replace('::', '.')}"
    why += [f"{skipped} skip themselves"] * bool(skipped)
    why += [f"{lost} of its {len(files)} files of them did not run"] * bool(lost)
    return f"{passed} of its own tests ran and pass" + (f" ({', '.join(why)})" if why else "")


def _built_at(module: str, *, with_tests: bool = True) -> Path | None:
    """Where cpanm built it just now."""
    file = f"{module.replace('::', '/')}.pm"
    for folder in sorted((Path.home() / ".cpanm/work").glob("*/*/"), reverse=True):
        if (folder / "blib/lib" / file).exists() and (not with_tests or (folder / "t").is_dir()):
            return folder
    return None


_LOADS_EACH = """for my $file (@ARGV) { eval { local $SIG{ALRM} = sub { die "slow\n" };
alarm 5; require $file; 1 } or print "pkgpls-stops $file: $@\n"; alarm 0 }"""
_NOT_THERE = re.compile(
    r"^(?:pkgpls-stops \S+: )?Can't locate \S+ in @INC "
    r"\(you may need to install the ([\w:]+) module\).*?"
    # `use parent qw( X::Tiny );`: it is parent.pm that did not find it, for the one after it
    r" at (?:\S+/(?:parent|base)\.pm line \d+\.\nBEGIN failed--compilation aborted at )?"
    r"(\S+\.pm) line \d+\.$",
    re.M,
)
MAX_PARTS = 80


def parts_lack(name: str) -> tuple[list[str], dict[str, str]]:
    """What the other modules of a distribution of CPAN want, and is not here. Net::Libwebsockets
    loads, and its client does not: it wants X::Tiny, declared nowhere. First what they cannot do
    without, and then what is a choice, with the module for it: Loop/AnyEvent.pm wants AnyEvent."""
    if not (built := _built_at(name, with_tests=False)):  # Net::Libwebsockets brings no test
        return [], {}
    at = built / "blib/lib"
    files = sorted(str(file.relative_to(at)) for file in at.rglob("*.pm"))[:MAX_PARTS]
    _, said = _said(["perl", "-e", _LOADS_EACH, *files], name, "/", MAX_TESTS)
    wanted: dict[str, None] = {}
    choices: dict[str, str] = {}
    for module, file in _NOT_THERE.findall(said):
        own = next((one for one in files if file.endswith("/" + one)), "")
        if not own or module.startswith(("Win32", "Mac::")):
            continue  # another project wants it, or another system has it
        # Loop/IOAsync.pm wants IO::Async::Handle
        squeezed, part = module.replace("::", "").lower(), Path(own).stem.lower()
        named = len(part) >= 4 and squeezed.startswith(part)
        if named or squeezed in own.replace("/", "").lower():
            choices[module] = own.removesuffix(".pm").replace("/", "::")
        else:
            wanted[module] = None
    return [module for module in wanted if module not in choices], choices


def manual(kind: str, name: str) -> str:
    """The file or the command that says how it is used."""
    if kind == "cran":
        return f"Rscript -e 'help(package = \"{name}\")'"
    programs = {"cpan": ["perl", "-e", _PERL_SAYS], "gem": ["ruby", "-e", _RUBY_SAYS]}
    if kind not in programs:
        return ""
    code, said = _said(programs[kind], name, "/")
    path = said.strip()
    return path if not code and "\n" not in path and path[:1] == "/" else ""


def how_to_use(kind: str, name: str) -> str:
    """Where to read it. The README of ruby-magic has no line of code, and gpt-6-luna, that was
    sent to it, then read three files of the source."""
    path = manual(kind, name)
    if kind == "gem" and path:
        with contextlib.suppress(OSError):
            if not re.search(
                r"^(?:```|~~~| {4}\S|\t\S)", said := Path(path).read_text(errors="replace"), re.M
            ) and not _example(said):
                return "the methods below, for its README shows no use"
            if not _example(said) and (found := _of_examples(Path(path).parent)):
                return f"{found[0]}, an example that it brings, not run here"
    return path


def usage(kind: str, name: str) -> list[str]:
    """The first lines of code that its own manual shows, so that no agent opens it to find them:
    after `get` gpt-6-luna read the manuals of two Perl modules in six commands, and Haiku 5.5 took
    ten to learn three packages of R. Of those it is the example that ran."""
    if kind == "cran" and (code := _CODE_OF.get(name)):
        most = max(MAX_LINES, len(code) + 1)  # the call is the last of them, see _R_TRIES
        return [*_short([f"library({name})", *code], most), *_gave(name)]
    if kind == "cpan" and (path := manual(kind, name)):
        with contextlib.suppress(OSError):
            return _short(_synopsis(Path(path).read_text(errors="replace")))
    if kind == "gem":
        if path := manual(kind, name):
            with contextlib.suppress(OSError):
                if shown := _example(Path(path).read_text(errors="replace")):
                    return [*_short(shown), *_gave(name)]
            if found := _of_examples(Path(path).parent):
                return _short(found[1])
        script = "before = Object.constants\n" + RUBY_LOADS.format(name) + _RUBY_HAS
        _, said = _said(["ruby", "-e", script], name, "/")
        needs = re.findall(r"^pkgpls-require (\S+)$", said, re.M)
        return _short([f'require "{needs[0]}"', *_has(said)]) if needs else []
    return []


# What a client talks to, and how it is tried in one command that leaves nothing running. Each was
# run on a clean Debian 13. In set 13 agents took two to five commands to do this for Redis.
_INSTALLS = "apt-get install -y --no-install-recommends"
_TALKS_TO = (
    (
        re.compile(r"redis(?!.?lite)", re.I),
        "redis-server",
        f"{_INSTALLS} redis-server; redis-server --port 6390 --save '' --daemonize yes;"
        " YOUR TEST at 127.0.0.1:6390; redis-cli -p 6390 shutdown nosave",
    ),
    (
        re.compile(r"memcache", re.I),
        "memcached",
        f"{_INSTALLS} memcached; timeout 60 memcached -u nobody -l 127.0.0.1 -p 11290"
        " >/dev/null 2>&1 & sleep 5; YOUR TEST at 127.0.0.1:11290",
    ),
    (
        re.compile(r"(?:^|::)pg$|postgres", re.I),
        "postgresql",
        f"{_INSTALLS} postgresql; pg_virtualenv YOUR TEST, which finds it in PGHOST and PGPORT",
    ),
)
_IS_SERVER = re.compile(r"(?<!ob)(?<!re)(?<!pre)(?:serve|server|httpd|daemon)$", re.I)


def of_server(name: str, *, was_tried: bool) -> str:
    """What to know before trying what is a server or talks to one. Haiku 5.5 began Rserve in the
    command that tried it, and waited 600 s for the limit of its own tool."""
    if _IS_SERVER.search(name):
        return (
            "is a server: a command that begins one waits for it. Begin it with"
            " `timeout 60 COMMAND >LOG 2>&1 </dev/null &`, which also ends it"
        )
    if was_tried or not shutil.which("apt-get"):
        return ""
    for pattern, server, how in _TALKS_TO:
        if pattern.search(name):
            return (
                f"talks to {server}, which nobody asked for and was not installed for it."
                f" If it is to be tried with one, in a single command: {how}"
            )
    return ""


_OF_WINDOWS = re.compile(r"(?:Gtk[23]?|Gnome2|Tk|Wx|X11)(?:::|$)")
_OPENS = re.compile(r"\bGtk\d?(?:->|\.)init\b|\bMainWindow->new|\bTkRoot\.new|\bXOpenDisplay\b")


def without_screen(module: str) -> bool:
    """Prima::Cairo was there, and did not load: "Can't open display ''". Each run of set 30 gave
    it 3 to 8 commands, and seven of eight installed a screen. Prima brings a way without one."""
    return module.partition("::")[0] == "Prima" and not os.environ.get("DISPLAY")


def of_screen(kind: str, name: str, usage: Sequence[str]) -> str:
    """What opens a window, where there is no screen. In set 19 each of eight agents installed a
    virtual one for Gtk2::TrayIcon, and wrote its own test, in one to four commands."""
    if kind == "cpan" and name.partition("::")[0] == "pEFL" and not os.environ.get("DISPLAY"):
        return "opens a window, and there is no screen here. ELM_ENGINE=buffer draws it in memory"
    if kind == "cpan" and without_screen(name):
        return (
            "dies where there is no screen, as here, if `use Prima::noX11;` is not before it."
            " With that it loaded, and it draws on images"
        )
    opens = (kind == "cpan" and _OF_WINDOWS.match(name)) or _OPENS.search("\n".join(usage))
    if not opens or os.environ.get("DISPLAY") or not shutil.which("apt-get"):
        return ""
    built = _built_at(name) if kind == "cpan" else None
    own = built and not all(map(_only_loads, (built / "t").glob("*.t")))
    return (
        "opens a window, and there is no screen here. To try it on a virtual one"
        + (", with its own tests" if own else "")
        + f", in a single command: {_INSTALLS} xvfb xauth >/dev/null; "
        + (f"cd {built} && xvfb-run -a prove -b t" if own else "xvfb-run -a YOUR TEST")
    )


# What a gem runs, and the package of Debian that has it
_PROGRAMS = {
    "convert": "imagemagick",
    "dot": "graphviz",
    "ffmpeg": "ffmpeg",
    "git": "git",
    "gpg": "gnupg",
    "gs": "ghostscript",
    "pdftotext": "poppler-utils",
    "svn": "subversion",
}


def _unloaded(said: str) -> str:
    """git_miner 0.2.4 uses Logger and never loads it, and runs git. In set 20 Haiku and Sonnet
    found both by hand, looked for other releases, and changed the files of the gem."""
    told = []
    if found := re.findall(r"^pkgpls-unloaded (\w+) (\w+) (\S+)$", said, re.M):
        names, files = " and ".join(f[0] for f in found), " ".join(f"-r{f[1]}" for f in found)
        told.append(
            f"uses {names} of Ruby in {found[0][2]} and does not load it: no file of it has to be"
            f" changed, `ruby {files}` does, and for its programs `RUBYOPT='{files}'`"
        )
    runs = {m[0]: m[1] for m in re.findall(r"^pkgpls-runs (\w+) (\S+)$", said, re.M)}
    for program, path in runs.items():
        if program in _PROGRAMS and not shutil.which(program) and shutil.which("apt-get"):
            told.append(
                f"runs `{program}` in {path}, which is not here: {_INSTALLS} {_PROGRAMS[program]}"
            )
    return "; it ".join(told)


def undeclared(name: str) -> str:
    """scout_apm 7.1.1 loads, and stops in plain Ruby when it is used. In set 18 five models found
    that out by hand, and two of them looked for an older release for minutes."""
    _, said = _said(["ruby", "-e", RUBY_LOADS.format(name) + _RUBY_LACKS], name, "/")
    if not (found := re.search(r"^pkgpls-calls (\d+) (\S+)$", said, re.M)):
        return _unloaded(said)
    return (
        f"calls `blank?` of ActiveSupport, in {found[2]}"
        + (f" and {int(found[1]) - 1} more files" if int(found[1]) > 1 else "")
        + ", and neither loads nor declares it: it stops there outside Rails. For plain Ruby,"
        " `pkgpls get gem:activesupport`, and"
        ' `require "active_support/core_ext/object/blank"` before it'
    )


def _gave(name: str) -> list[str]:
    return [f"#=> {line}" for line in _GAVE.get(name, [])]


def _has(said: str) -> list[str]:
    return [f"# it has {one}" for one in re.findall(r"^pkgpls-has (.+)$", said, re.M)]


def _synopsis(pod: str) -> list[str]:
    found = re.search(r"^=head1 +SYNOPSIS\s*\n(.*?)(?=^=|\Z)", pod, re.M | re.S)
    # Code is what is indented. The rest is text for people
    return [line for line in found[1].splitlines() if line[:1] in " \t"] if found else []


def _example(readme: str) -> list[str]:
    """The first Ruby in it that requires something. What has no require is often its Gemfile."""
    for block in re.findall(r"^``` *ruby *\n(.*?)^```", readme, re.M | re.S):
        if re.search(r"^\s*require ", block, re.M):
            return str(block).splitlines()
    # The README.txt of Hoe: `== SYNOPSIS:`, and the code after one space or more
    if found := re.search(r"^=+ *SYNOPSIS:? *\n(.*?)(?=^=|\Z)", readme, re.M | re.S | re.I):
        return [line for line in found[1].splitlines() if line[:1] in " \t" and line.strip()]
    return []


# rroonga, curses, cairo and ffi-rzmq show no use in the README and bring a folder of examples.
# luna took 13 commands to find how rroonga makes a table, and its example/bookmark.rb has it
_OF_RUBY = (
    "Array|Class|Dir|ERB|File|FileUtils|Hash|IO|Logger|Module|Mutex|OptionParser|Pathname|Process"
    "|Queue|Regexp|Set|String|StringIO|Struct|Tempfile|Thread|Time|URI"
)
_BEGINS = re.compile(
    rf"(?<![\w:])(?!(?:{_OF_RUBY})\b)[A-Z]\w*(?:::[A-Z]\w*)*\.(?:create|new|open|init\w*)\b"
)
_USES = re.compile(rf"(?<![\w:])(?!(?:{_OF_RUBY})\b)[A-Z]\w*(?:::[A-Z]\w*|\.\w+|\[)")
_REQUIRES = re.compile(r"require\s+[\"']([\w/-]+)[\"']\s*$")
MAX_EXAMPLES = 400


def _of_examples(folder: Path) -> tuple[Path, list[str]] | None:
    """Of the examples that a gem brings the one that uses most of it, from where it first makes
    something: what is before that is mostly paths and options."""
    best: tuple[int, Path, list[str]] | None = None
    paths = (
        path
        for kind in ("example", "examples", "sample", "samples")
        for path in folder.glob(f"{kind}/**/*.rb")
    )
    for path in sorted(paths)[:MAX_EXAMPLES]:
        try:
            lines = path.read_text(errors="replace")[:MAX_SAID].splitlines()
        except OSError:
            continue
        lines = [line for line in lines if line.strip() and not line.lstrip().startswith("#")]
        asks = [
            line  # an example of cairo is one of gtk2 first
            for line in lines
            if (asked := _REQUIRES.match(line)) and (folder / f"lib/{asked[1]}.rb").exists()
        ]
        first = next((i for i, line in enumerate(lines) if _BEGINS.search(line)), None)
        if first is None or not asks:
            continue
        much = len(set(_USES.findall("\n".join(lines[first:]))))
        if best is None or much > best[0]:
            best = much, path, [asks[0], *lines[first:]]
    return best[1:] if best else None


def _short(lines: Sequence[str], most: int = MAX_LINES) -> list[str]:
    """It is text of others that an agent will read: a few lines, and nothing but printable."""
    clean = ["".join(c for c in line.expandtabs(4) if c.isprintable()) for line in lines]
    kept = [line.rstrip()[:MAX_WIDE] for line in clean if line.strip()][:most]
    margin = min((len(line) - len(line.lstrip()) for line in kept), default=0)
    return [line[margin:] for line in kept]
