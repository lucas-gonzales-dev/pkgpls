import shutil
import subprocess
import time

import pytest

from pkgpls import tried


@pytest.mark.parametrize(
    ("said", "told"),
    [
        ("noise\npkgpls-ran its own example watcher \n", "its own example watcher ran"),
        (
            "pkgpls-without geographiclib \n\npkgpls-ran its own example densify \n",
            "its own example densify ran, but for a part that works only with geographiclib,"
            " which it suggests: if you use it, pkgpls get cran:geographiclib",
        ),
        (
            "pkgpls-not plot: x must be positive \n",
            "its own example stops, plot: x must be positive",
        ),
        ("pkgpls-not plot: there is no package called 'ggplot2'\n", ""),
        ("", ""),
    ],
)
def test_the_example_of_a_project_of_r_says_how_it_ended(monkeypatch, said, told):
    monkeypatch.setattr(tried, "_said", lambda argv, name, folder: (0, said))
    assert tried.tried("cran", "watcher") == told


@pytest.mark.parametrize(
    ("ends", "told"),
    [
        (
            [(0, "1..2\nok"), (0, "1..0 # SKIP"), (0, "ok")],
            "2 of the 3 files of its own tests ran and pass, none failed (1 skip themselves)",
        ),
        (
            [
                (0, "ok"),
                (0, "1..0 # SKIP DBD::SQLite required"),
                (0, "1..0 # Skipped: Author tests"),
            ],
            "1 of the 3 files of its own tests ran and pass, none failed"
            ' (2 skip themselves, 1 for "DBD::SQLite required")',
        ),
        (
            [(0, "ok"), (124, ""), (124, "")],
            "1 of the 3 files of its own tests ran and pass, none failed"
            " (2 not run, for the limit of 4 s; all of them: cd {} && prove -j4 -b t)",
        ),
        ([(0, "ok"), (1, "not ok"), (0, "ok")], "t/2.t of its own tests fails"),
        ([(124, "")] * 3, ""),
    ],
)
def test_the_tests_of_a_perl_module_are_run_where_it_was_built(monkeypatch, tmp_path, ends, told):
    monkeypatch.setattr(tried.Path, "home", lambda: tmp_path)
    of = {f"t/{n}.t": end for n, end in enumerate(ends, 1)}
    monkeypatch.setattr(tried, "_said", lambda argv, *more: of[argv[-1]])
    assert tried.tried("cpan", "Game::Brandubh") == ""  # it came from the distribution
    built = tmp_path / ".cpanm/work/1/Game-Brandubh-0.03"
    (built / "blib/lib/Game").mkdir(parents=True)
    (built / "blib/lib/Game/Brandubh.pm").touch()
    (built / "t").mkdir()
    for name in "123":
        (built / f"t/{name}.t").touch()
    assert tried.tried("cpan", "Game::Brandubh") == told.format(built)


# The whole of t/pEFL.t of pEFL 0.79, as h2xs writes it
LOADS = """# Before 'make install' is performed this script should be runnable with
# 'make test'. After 'make install' it should work as 'perl pEFL.t'
use strict;
use warnings;

use Test::More tests => 1;
BEGIN { use_ok('pEFL') };

#########################
# Insert your test code below, the Test::More module is use()ed here so read
"""


def test_a_test_that_only_loads_is_not_its_own_work(monkeypatch, tmp_path):
    monkeypatch.setattr(tried, "_said", lambda argv, *more: (0, "1..1\nok 1 - use pEFL;\n"))
    monkeypatch.delenv("DISPLAY", raising=False)
    (tmp_path / "t").mkdir()
    (tmp_path / "t/pEFL.t").write_text(LOADS)
    assert tried._tested(tmp_path, "pEFL") == ""
    assert "ELM_ENGINE=buffer" in tried.of_screen("cpan", "pEFL", ["use pEFL::Elm;"])
    (tmp_path / "t/2.t").write_text("use Test::More;\nuse_ok('pEFL');\nis(pEFL::two(), 2);\n")
    assert tried._tested(tmp_path, "pEFL").startswith("2 of the 2 files")


def test_a_test_that_fails_beside_the_others_is_run_again_alone(monkeypatch, tmp_path):
    ends = {"t/1.t": [(0, "ok")], "t/2.t": [(1, "address in use"), (0, "ok")]}
    monkeypatch.setattr(tried, "_said", lambda argv, *more: ends[argv[-1]].pop(0))
    (tmp_path / "t").mkdir()
    for name in "12":
        (tmp_path / f"t/{name}.t").touch()
    assert tried._tested(tmp_path, "X").startswith("2 of the 2 files")


@pytest.mark.skipif(not shutil.which("perl"), reason="it runs Perl")
def test_a_test_that_asks_for_taint_is_run_with_it(tmp_path):
    (tmp_path / "t").mkdir()
    (tmp_path / "blib/lib").mkdir(parents=True)
    (tmp_path / "blib/arch").mkdir()
    (tmp_path / "blib/lib/Own.pm").write_text("package Own; 1;\n")
    # The first lines of PDL::Opt::GLPK's
    says = "use Own;\nprint qq{1..1\\n}, ${^TAINT} == 1 ? q{} : q{not }, qq{ok 1\\n};\n"
    (tmp_path / "t/1.t").write_text("#!perl -T\n" + says + "exit(${^TAINT} != 1);\n")
    (tmp_path / "t/2.t").write_text("#!/usr/bin/perl -w\nuse Own;\nprint qq{1..1\\nok 1\\n};\n")
    assert tried._tested(tmp_path, "X").startswith("2 of the 2 files")


def test_a_test_that_wants_a_module_that_is_not_there_has_not_failed(tmp_path):
    # t/all_tests.t of Net::WebSocket::EVx wants Net::EmptyPort, and nothing else of it does
    (tmp_path / "t").mkdir()
    (tmp_path / "blib/lib").mkdir(parents=True)
    (tmp_path / "blib/arch").mkdir()
    (tmp_path / "t/1.t").write_text("use No::Such::EmptyPort;\nprint qq{1..1\\nok 1\\n};\n")
    (tmp_path / "t/2.t").write_text("print qq{1..1\\nok 1\\n};\n")
    said = tried._tested(tmp_path, "X")
    assert (
        said.startswith("1 of the 2 files") and "1 not run, for want of No::Such::EmptyPort" in said
    )
    assert "fails" not in said and not tried.skipped_for("X")  # and nothing is installed for it
    (tmp_path / "t/3.t").write_text("print qq{1..1\\nnot ok 1\\n}; exit 1;\n")
    assert tried._tested(tmp_path, "X") == "t/3.t of its own tests fails"


@pytest.mark.skipif(not shutil.which("perl"), reason="it runs Perl")
def test_a_test_that_calls_a_program_that_is_not_there_has_not_failed(tmp_path):
    # Of URPM: t/00prepare.t makes a package with rpmbuild, and t/01setter-getter.t reads it
    (tmp_path / "t").mkdir()
    (tmp_path / "blib/lib").mkdir(parents=True)
    (tmp_path / "blib/arch").mkdir()
    fine = "print qq{1..1\\nok 1\\n};\n"
    makes = "use warnings; system('no-such-rpmbuild', '-ba') and exit 1;\n"
    (tmp_path / "t/00prepare.t").write_text(makes)
    (tmp_path / "t/01reads.t").write_text("print qq{1..1\\nnot ok 1\\n}; exit 1;\n")
    (tmp_path / "t/02packs.t").write_text("system('echo a | no-such-xz -9') and exit 1;\n")
    (tmp_path / "t/03fine.t").write_text(fine)
    said = tried._tested(tmp_path, "URPM")
    assert said.startswith("1 of the 4 files of its own tests ran and pass (3 stop for")
    assert "want of no-such-rpmbuild and no-such-xz, which" in said and "fails" not in said
    assert tried.skipped_for("URPM") == ["bin:no-such-rpmbuild", "bin:no-such-xz"]


def test_for_one_slow_test_no_command_for_all_of_them_is_given(tmp_path, monkeypatch):
    (tmp_path / "t").mkdir()
    for name in "123":
        (tmp_path / f"t/{name}.t").touch()
    monkeypatch.setattr(
        tried, "_said", lambda argv, *more: (124, "") if argv[-1] == "t/2.t" else (0, "ok")
    )
    said = tried._tested(tmp_path, "Grpc::XS")
    assert "none failed (1 took more than the 4 s" in said and "prove" not in said


def test_how_an_object_is_made_is_shown_where_nothing_could_run(monkeypatch):
    said = (
        "\npkgpls-code new(Redis, string, int)  # constructor with host and port\n"
        "pkgpls-code # its methods: print(Redis)\n\npkgpls-code x <- new(Redis)\n"
    )
    monkeypatch.setattr(tried, "_said", lambda argv, name, folder: (0, said))
    assert tried.tried("cran", "RcppRedis") == ""
    assert tried.usage("cran", "RcppRedis") == [
        "library(RcppRedis)",
        "new(Redis, string, int)  # constructor with host and port",
        "# its methods: print(Redis)",
        "x <- new(Redis)",
        "# of this, nothing was run here",
    ]


def test_what_takes_long_is_stopped_with_what_it_started(tmp_path):
    start = time.monotonic()
    code, _ = tried._said(["sh", "-c", "sleep 30 & sleep 30"], "x", tmp_path, 0.3)
    assert code == 124 and time.monotonic() - start < 5


def test_nothing_is_said_of_what_brings_nothing_to_run():
    assert tried.tried("gem", "pg") == ""
    assert "watcher" in tried.manual("cran", "watcher")


@pytest.mark.skipif(not shutil.which("perl"), reason="it runs perl")
def test_the_manual_of_a_perl_module_is_found():
    if subprocess.run(["perl", "-MFile::Spec", "-e", "1"], check=False).returncode:
        pytest.skip("this perl has no modules")
    assert "File/Spec.p" in tried.manual("cpan", "File::Spec")
    assert tried.manual("cpan", "No::Such::Module") == ""


def test_the_manual_is_shown_in_a_few_lines(monkeypatch, tmp_path):
    pod = tmp_path / "Simple.pm"
    many = "".join(f"  line({n});\n" for n in range(30))
    pod.write_text(f"=head1 SYNOPSIS\n\nText.\n\n  use X;\n\n    f(\x1b[1);\n{many}\n=head1 MORE\n")
    monkeypatch.setattr(tried, "manual", lambda kind, name: str(pod))
    shown = tried.usage("cpan", "X")
    assert shown[:3] == ["use X;", "  f([1);", "line(0);"] and len(shown) == tried.MAX_LINES
    pod.write_text("``` ruby\ngem 'x'\n```\n\n```ruby\nrequire 'x'\nX.go\n```\n")
    assert tried.usage("gem", "x") == ["require 'x'", "X.go"]
    pod.write_text("No code")
    said = "pkgpls-require a/b\npkgpls-has A::B.go\n"
    monkeypatch.setattr(tried, "_said", lambda argv, name, folder: (0, said))
    assert tried.usage("gem", "a_b") == ['require "a/b"', "# it has A::B.go"]
    assert tried.usage("cran", "x") == []


def test_the_example_of_r_that_ran_is_shown(monkeypatch):
    code = "\n pkgpls-code Tz <- Toeplitz$new(acf = acf)\npkgpls-code dim(Tz)\n"
    said = f"{code}pkgpls-ran its own example T \n"
    monkeypatch.setattr(tried, "_said", lambda argv, name, folder: (0, said))
    monkeypatch.setattr(tried, "_CODE_OF", {})
    assert tried.usage("cran", "SuperGauss") == []
    assert tried.tried("cran", "SuperGauss") == "its own example T ran"
    lines = ["library(SuperGauss)", "Tz <- Toeplitz$new(acf = acf)", "dim(Tz)"]
    assert tried.usage("cran", "SuperGauss") == lines


@pytest.mark.parametrize(
    ("code", "runs"),
    [
        ("require 'deflate'\nz = Deflate.pack('Hello, World!')\nDeflate.unpack(z)", True),
        ("require 'deflate'\nrequire 'rack'\nDeflate.pack('a')", False),  # another project
        ("require 'deflate'\nFile.open('x')", False),
        ("require 'deflate'\nDeflate.read('/etc/passwd')", False),
        ("require 'deflate'\nDeflate::Server.new.run", False),
        ("require 'deflate'\nputs `ls`", False),
        ("require 'deflate'\nDeflate.fetch 'https://a.example'", False),
        ("require 'deflate'", False),  # that it loads is known
    ],
)
def test_the_code_of_a_readme_is_run_only_if_it_calls_nothing_but_the_gem(
    monkeypatch, tmp_path, code, runs
):
    readme, ran = tmp_path / "README.md", []
    readme.write_text(f"```ruby\n{code}\n```\n")
    monkeypatch.setattr(tried, "manual", lambda kind, name: str(readme))

    def said(argv, *more):
        ran.append(argv)
        return 0, '\npkgpls-ran\npkgpls-gives "Hello, World!"\n'

    monkeypatch.setattr(tried, "_tested_gem", lambda name: "")
    monkeypatch.setattr(tried, "_said", said)
    assert tried.tried("gem", "deflate") == ("the example of its README ran" if runs else "")
    assert bool(ran) is runs
    if runs:
        assert tried.usage("gem", "deflate")[-1] == '#=> "Hello, World!"'


def test_what_the_example_of_r_printed_is_shown(monkeypatch):
    said = "pkgpls-code jq(x)\n\npkgpls-gives [1] 7\n\npkgpls-ran its own example jq\n"
    monkeypatch.setattr(tried, "_said", lambda argv, name, folder: (0, said))
    assert tried.tried("cran", "jqx") == "its own example jq ran"
    assert tried.usage("cran", "jqx") == ["library(jqx)", "jq(x)", "#=> [1] 7"]


@pytest.mark.skipif(not shutil.which("Rscript"), reason="it runs R")
def test_r_reads_the_script_that_tries_a_package(tmp_path):
    (tmp_path / "t.R").write_text(tried._R_TRIES)  # with an error in it, `get` only said less
    subprocess.run(["Rscript", "-e", "invisible(parse('t.R'))"], cwd=tmp_path, check=True)


def test_the_call_at_the_end_of_a_long_example_of_r_is_not_cut(monkeypatch):
    made = [f"x{i} <- {i}" for i in range(18)]
    call = ["fit <- ordmonoreg(niter=15000,", "  outcome=y)"]
    said = "".join(f"pkgpls-code {line}\n" for line in [*made, *call])
    said += "pkgpls-ran its own example ordmonoreg\n"
    monkeypatch.setattr(tried, "_said", lambda argv, name, folder: (0, said))
    tried.tried("cran", "monoreg")
    assert tried.usage("cran", "monoreg") == ["library(monoreg)", *made, *call]


def test_an_example_of_r_that_waits_for_a_server_proves_nothing(monkeypatch):
    said = "pkgpls-waits 5 mysqlHasDefault() \n\npkgpls-ran its own example dbDataType\n"
    monkeypatch.setattr(tried, "_said", lambda argv, name, folder: (0, said))
    assert tried.tried("cran", "RMySQL") == (
        "its own example dbDataType ran; 5 more did nothing, for they want `mysqlHasDefault()`,"
        " and here it is not so"
    )


def _gem(tmp_path, monkeypatch, files, outputs):
    gem = tmp_path / "gem-1.0"
    for file in files:
        (gem / file).parent.mkdir(parents=True, exist_ok=True)
        (gem / file).write_text("")
    runs = []

    def said(argv, name, folder, most=15):
        if argv[:2] == ["ruby", "-e"]:
            return 0, str(gem)
        runs.append((argv[-1], folder))
        return 0, next(out for file, out in outputs.items() if argv[-1].endswith(file))

    monkeypatch.setattr(tried, "_said", said)
    return gem, runs


def test_the_tests_that_a_gem_brings_are_run_in_a_copy_of_it(monkeypatch, tmp_path):
    outputs = {
        "journal_spec.rb": (
            "Failures:\n\n  1) Id128 machine_id is one\n"
            "     Failure/Error: raise JournalError if rc < 0\n\n"
            "     Systemd::JournalError:\n       No such file or directory\n     # ./lib/a.rb\n\n"
            "41 examples, 2 failures, 1 pending\n"
        ),
        "test_iou.rb": "9 runs, 20 assertions, 0 failures, 1 errors, 0 skips\n",
    }
    files = ["spec/x/journal_spec.rb", "test/test_iou.rb", "test/test_helper.rb"]
    gem, runs = _gem(tmp_path, monkeypatch, files, outputs)
    assert tried._tested_gem("iou") == (
        "46 of its own tests ran and pass (3 fail here, the first is Id128 machine_id is one:"
        " Systemd.JournalError: No such file or directory, 1 skip themselves)"
    )
    assert len(runs) == 2 and not any(str(gem) in str(one) for one in runs)


def test_a_gem_whose_tests_want_rspec_says_so(monkeypatch, tmp_path):
    _gem(tmp_path, monkeypatch, ["spec/a_spec.rb"], {"a_spec.rb": "pkgpls-wants rspec\n"})
    assert tried._tested_gem("journal") == "" and tried.skipped_for("journal") == ["rspec"]


@pytest.mark.skipif(not shutil.which("ruby"), reason="it runs Ruby")
def test_what_measures_coverage_is_there_in_name_only():
    # spec/helpers.rb of convolver-light 0.3.3, whose tests did not run for it
    asks = "Coveralls.wear!; SimpleCov.formatter = Coveralls::SimpleCov::Formatter; print 'fine'"
    done = subprocess.run(["ruby", "-e", tried._QUIET + asks], capture_output=True, text=True)
    assert done.stdout == "fine", done.stderr


@pytest.mark.parametrize(
    ("module", "of_manuals"),
    [
        ("Test::Pod", True),
        ("Test::Pod::Coverage", True),
        ("Pod::Coverage", True),
        ("Test::CPAN::Changes", True),
        ("DBD::SQLite", False),
        ("Test::Exception", False),
        ("Podcast", False),
    ],
)
def test_what_looks_at_manuals_is_not_brought_for_tests(module, of_manuals):
    assert bool(tried._OF_MANUALS.match(module)) is of_manuals


def test_a_readme_with_no_code_is_not_what_an_agent_is_sent_to(monkeypatch, tmp_path):
    readme = tmp_path / "README.md"
    monkeypatch.setattr(tried, "manual", lambda kind, name: str(readme))
    readme.write_text("# File Magic\n\nSee the [LICENSE](LICENSE).\n")
    assert tried.how_to_use("gem", "magic").startswith("the methods below")
    readme.write_text("# Three\n\n```ruby\nThree.new\n```\n")
    assert tried.how_to_use("gem", "three") == str(readme)


@pytest.mark.parametrize(
    ("name", "tried_already", "says"),
    [
        ("Redis::Fast", False, "redis-cli -p 6390 shutdown"),
        ("Cache::Memcached::Fast", False, "timeout 60 memcached"),
        ("DBD::Pg", False, "pg_virtualenv"),
        ("RPostgres", False, "pg_virtualenv"),
        ("Redis::Fast", True, ""),  # its own tests ran
        ("Rserve", True, "</dev/null &"),  # and still it was begun, and waited for
        ("pg_query", False, ""),  # reads SQL, and talks to nobody
        ("redislite", False, ""),  # brings its own
        ("Punk::Observe", False, ""),  # the word is another
        ("xmlhash", False, ""),
    ],
)
def test_it_says_how_to_try_what_wants_a_server(monkeypatch, name, tried_already, says):
    monkeypatch.setattr("shutil.which", lambda program: f"/usr/bin/{program}")
    said = tried.of_server(name, was_tried=tried_already)
    assert (says in said) if says else not said


def test_the_way_to_a_server_is_of_debian_only(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda program: None)
    assert not tried.of_server("Redis::Fast", was_tried=False)


def test_the_synopsis_of_a_readme_of_hoe_is_shown(monkeypatch, tmp_path):
    # The README.txt of xmlhash 1.3.9. luna guessed what `parse` gives, in five commands
    readme = tmp_path / "README.txt"
    readme.write_text(
        "= xmlhash\n\n== FEATURES/PROBLEMS:\n\n* only one function: parse(xml) -> hash\n\n"
        "== SYNOPSIS:\n\n ret = parse(\"<hello who='world'/>\")\n"
        " assert_equal ret, { 'who' => 'world' }\n\n== REQUIREMENTS:\n\n* libxml2 >= 2.6\n"
    )
    monkeypatch.setattr(tried, "manual", lambda kind, name: str(readme))
    assert tried.how_to_use("gem", "xmlhash") == str(readme)
    shown = "\n".join(tried.usage("gem", "xmlhash"))
    assert "ret = parse(" in shown and "'who' => 'world'" in shown
    assert "libxml2" not in shown


def test_the_example_that_a_gem_brings_is_shown_when_its_readme_has_none(monkeypatch, tmp_path):
    # As rroonga 16.1.8: the README shows how to install it, and example/bookmark.rb how to use it
    (tmp_path / "README.md").write_text("# rroonga\n\n```console\nsudo gem install rroonga\n```\n")
    (tmp_path / "example").mkdir()
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib/groonga.rb").write_text("")
    (tmp_path / "example/bookmark.rb").write_text(
        """#!/usr/bin/env ruby
$LOAD_PATH.unshift(File.join(File.dirname(__FILE__), "..", "lib"))
require "groonga"
require "time"
Groonga::Context.default_options = {:encoding => :utf8}
path = File.new("db").path
p Groonga::Database.create(:path => path)
# a comment
p Groonga::Schema.create_table("Items", :type => :hash)
p(items = Groonga["Items"])
"""
    )
    (tmp_path / "example/other.rb").write_text('require "groonga"\nGroonga::Logger.new\n')
    (tmp_path / "example/window.rb").write_text(
        'require "gtk2"\nw = Gtk::Window.new\nGtk::Label.new\nGtk::Box.new\nGtk.main\n'
    )
    (tmp_path / "example/none.rb").write_text('puts "nothing"\n')
    monkeypatch.setattr(tried, "manual", lambda kind, name: str(tmp_path / "README.md"))
    assert tried.usage("gem", "rroonga") == [
        'require "groonga"',
        "p Groonga::Database.create(:path => path)",
        'p Groonga::Schema.create_table("Items", :type => :hash)',
        'p(items = Groonga["Items"])',
    ]
    how = tried.how_to_use("gem", "rroonga")
    assert how == f"{tmp_path}/example/bookmark.rb, an example that it brings, not run here"


@pytest.mark.skipif(not shutil.which("ruby"), reason="ruby is not here")
def test_of_several_readmes_it_is_not_the_one_in_html(tmp_path):
    # HDLRuby 3.9.10 has both, and gpt-6-luna was sent to the HTML
    for name in ("README.html", "README.md"):
        (tmp_path / name).write_text("x")
    found = (
        "Gem::Specification.define_singleton_method(:find_all_by_name) { |_| [S.new(1, ARGV[0])] }"
    )
    code = f"S = Struct.new(:version, :gem_dir); {found}; {tried._RUBY_SAYS}"
    said = subprocess.run(["ruby", "-e", code, str(tmp_path)], capture_output=True, text=True)
    assert said.stdout == str(tmp_path / "README.md"), said.stderr


@pytest.mark.parametrize(
    ("said", "told"),
    [
        ("version 7.1.1\npkgpls-calls 1 scout_apm/sampling.rb\n", "in scout_apm/sampling.rb, and"),
        ("pkgpls-calls 3 a.rb\n", "in a.rb and 2 more files, and"),
        ("version 7.1.1\n", ""),
    ],
)
def test_what_a_gem_uses_of_activesupport_and_does_not_declare_is_said(monkeypatch, said, told):
    monkeypatch.setattr(tried, "_said", lambda argv, name, folder: (0, said))
    got = tried.undeclared("scout_apm")
    assert (told in got and "pkgpls get gem:activesupport" in got) if told else got == ""


def test_what_opens_a_window_is_said_with_the_command_that_tries_it(tmp_path, monkeypatch):
    monkeypatch.setattr(tried.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(tried, "_built_at", lambda module: tmp_path)
    monkeypatch.delenv("DISPLAY", raising=False)
    said = tried.of_screen("cpan", "Gtk2::TrayIcon", ["Gtk2->init;"])
    assert said.endswith("xvfb xauth >/dev/null; xvfb-run -a YOUR TEST")
    (tmp_path / "t").mkdir()
    (tmp_path / "t/load.t").write_text("")
    said = tried.of_screen("cpan", "Gtk2::TrayIcon", [])
    assert said.endswith(f"cd {tmp_path} && xvfb-run -a prove -b t")
    assert "YOUR TEST" in tried.of_screen("gem", "gtk2", ["Gtk.init"])
    assert not tried.of_screen("cpan", "Context::Vars", ["use Context::Vars;"])
    assert "use Prima::noX11;" in tried.of_screen("cpan", "Prima::Cairo", [])
    monkeypatch.setenv("DISPLAY", ":0")
    assert not tried.of_screen("cpan", "Gtk2::TrayIcon", ["Gtk2->init;"])
    assert not tried.of_screen("cpan", "Prima::Cairo", [])


def test_what_a_gem_uses_of_ruby_and_never_loads_is_said(monkeypatch):
    said = (
        "version 0.2.4\npkgpls-unloaded Logger logger git_miner.rb\n"
        "pkgpls-runs git git_miner/git_util.rb\npkgpls-runs echo git_miner/git_util.rb\n"
    )
    monkeypatch.setattr(tried, "_said", lambda argv, name, folder: (0, said))
    monkeypatch.setattr(
        tried.shutil, "which", lambda name: "/usr/bin/apt-get" if name == "apt-get" else None
    )
    got = tried.undeclared("git_miner")
    assert got.startswith("uses Logger of Ruby in git_miner.rb") and "RUBYOPT='-rlogger'" in got
    assert got.endswith("--no-install-recommends git") and "echo" not in got


def test_every_module_of_a_distribution_is_loaded(monkeypatch, tmp_path):
    built = tmp_path / ".cpanm/work/1/Net-Libwebsockets-0.02"
    own = built / "blib/lib/Net/Libwebsockets"
    (own / "Loop").mkdir(parents=True)
    (own / "X.pm").write_text(
        "package Net::Libwebsockets::X;\nuse parent qw( X::NotThere::Tiny );\n1;\n"
    )
    (own / "Client.pm").write_text(
        "package Net::Libwebsockets::Client;\nuse Net::Libwebsockets::X;\n1;\n"
    )
    (own / "Loop/NotThereEvent.pm").write_text("use NotThere::Event;\n1;\n")
    (own / "Loop/NotThereIO.pm").write_text("use NotThere::IO::Handle;\n1;\n")
    own.with_suffix(".pm").write_text("package Net::Libwebsockets;\n1;\n")
    monkeypatch.setattr(tried.Path, "home", lambda: tmp_path)
    monkeypatch.setenv("PERL5LIB", str(built / "blib/lib"))
    assert tried.parts_lack("Net::Libwebsockets") == (
        ["X::NotThere::Tiny"],
        {
            "NotThere::Event": "Net::Libwebsockets::Loop::NotThereEvent",
            "NotThere::IO::Handle": "Net::Libwebsockets::Loop::NotThereIO",
        },
    )
