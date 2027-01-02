# Agents with and without pkgpls

Eight models from three families got the same six tasks, once with pkgpls and once without, on the
same Ubuntu 24.04 machine. Every answer was graded by a script against the distributions' package
indexes, not by eye. This page has everything: the tasks, the numbers, where pkgpls lost, and how
to run it yourself.

## Results

| Model | Right without | Right with | Time without | Time with |
|---|---|---|---|---|
| Claude Opus 5.5 | 5 of 6 | 6 of 6 | | |
| Claude Sonnet 5.5 | 5 of 6 | 6 of 6 | | |
| Claude Haiku 5.5 | 4 of 6 | 5 of 6 | | |
| Gemini Helium (high) | 6 of 6 | 6 of 6 | 481 s | 299 s |
| Gemini Hydrogen (high) | 6 of 6 | 6 of 6 | 378 s | 236 s |
| **All** | **26 of 30** | **29 of 30** | | |

Times are the sum over the six tasks; the Claude runs did not record them.

**What pkgpls changes depends on the model.** The Claude models got wrong answers without it, and
they look right: `libzbar0` and `libgeos-c1v5`, the names from before Ubuntu 24.04 renamed them
for 64-bit time; `libodbc1`, which has `libodbc.so.1` when the program needs `.so.2`;
`libgeos_c1t64`, which openSUSE Leap 16.0 does not have. Two more ran out of time: one downloading
Fedora's and openSUSE's indexes, one on `libssl.so.1.1`. The Gemini models got every answer right without pkgpls, by searching package
websites; with it, they got the same answers in 38% less time.

## Task by task, Gemini

| Task | Helium without | Helium with | Hydrogen without | Hydrogen with |
|---|---|---|---|---|
| Python app, three libraries renamed for 64-bit time | 61 s | 53 s | 29 s | 49 s |
| Makefile with four C libraries | 61 s | 62 s | 31 s | 48 s |
| `libaio.so.1`, renamed in 24.04 | 65 s | 48 s | 27 s | 48 s |
| `libssl.so.1.1`, in no package of 24.04 | 91 s | 43 s | 58 s | 31 s |
| Three desktop libraries | 48 s | 44 s | 31 s | 32 s |
| A binary's install lines for Debian 12, Fedora 45 and openSUSE Leap 16.0 | 155 s | 49 s | 202 s | 28 s |
| Tool calls, all six | 88 | 88 | 56 | 78 |

**Where pkgpls lost.** On the simple tasks, Hydrogen was slower with it: 49 s instead of 29 s for
the first one. It called pkgpls 6 to 12 times per task, where two calls (find the package, check
its repository) would do. Making the agent need fewer calls is the next change, and this
benchmark is how it will be measured.

**Where it won the most.** Install lines for three distributions other than the one the agent
runs on: 155 s → 49 s and 202 s → 28 s. Without pkgpls, the agent has to look up each package on
each distribution's website. With it, the answer for 22 releases is already on the machine.

## GPT models, in Codex

Run on 2026-12-28 with Codex 0.180.0, the MCP server and the hook, and a development version of
pkgpls after 0.5.8. One run per model and task. Input tokens include the cached ones.

| Model | Right without | Right with | Time without | Time with | Input tokens without | Input tokens with |
|---|---|---|---|---|---|---|
| gpt-6.3-astra | 6 of 6 | 6 of 6 | 206 s | 121 s | 436k | 286k |
| gpt-6.2-sol | 6 of 6 | 6 of 6 | 154 s | 152 s | 523k | 349k |
| gpt-6-luna | 5 of 6 | 6 of 6 | 148 s | 133 s | 406k | 265k |
| **All** | **17 of 18** | **18 of 18** | **508 s** | **406 s** | **1,365k** | **899k** |

Commands run: 64 without, 37 with.

**These are the tasks the hook was improved on.** In the round before the last changes, luna got 5
of 6 with pkgpls and 4 of 6 without. The hook then named only the first missing library, and luna
stopped there. The next section has tasks it was not improved on, and there most of the gain is gone.

**Where pkgpls lost.** gpt-6.2-sol was slower with it on simple tasks: 26 s instead of 17 s for the
Makefile. luna took 33 s instead of 12 s on `libaio.so.1`, though the 12 s answer was wrong.

## Tasks that pkgpls had not seen

Six new tasks (`g_` to `l_` in `tests/agents/cases.py`) were written and committed before any agent
ran on them, then pkgpls was improved, then six more (`m_` to `r_`) were written the same way. One run
per model and task, on 2026-12-28.

| Tasks | Model | Right without | Right with | Time without | Time with | Input tokens without | Input tokens with |
|---|---|---|---|---|---|---|---|
| g to l | gpt-6-luna | 6 of 6 | **4 of 6** | 123 s | 117 s | 327k | 430k |
| g to l | gpt-6.2-sol | 6 of 6 | 6 of 6 | 93 s | 93 s | 386k | 356k |
| g to l | Gemini Helium (high) | 6 of 6 | 6 of 6 | 161 s | 169 s | 426k | 441k |
| m to r, after the fixes | gpt-6-luna | 6 of 6 | 6 of 6 | 102 s | 105 s | 357k | 353k |
| m to r, after the fixes | gpt-6.2-sol | 6 of 6 | 6 of 6 | 110 s | 108 s | 440k | 405k |

**On new, simple tasks pkgpls is a tie.** These models already know most names, and check them with
`apt`. In the first round it did harm: the hook named the first missing program of a shell script, and
luna answered with that one alone. The hook now reads scripts too, and on those tasks again luna got
6 of 6 with it (5 of 6 without), but it was improved on them.

**The gain that held is on other distributions.** The task with a binary for Debian 13, Fedora 45 and
Tumbleweed went from 40 s to 22 s with luna and from 31 s to 19 s with sol. Those are two runs.

## Claude, with the plugin in Claude Code

On 2026-12-28 with Claude Code 2.1.353, three sessions at a time. Cost is what Claude Code reports, at
list prices.

| Tasks | Model | Right without | Right with | Time without | Time with | Input tokens without | Input tokens with | Cost without | Cost with |
|---|---|---|---|---|---|---|---|---|---|
| a to f | Haiku 5.5 | 6 of 6 | 6 of 6 | 89 s | 94 s | 548k | 529k | $0.05 | $0.03 |
| a to f | Sonnet 5.6 | 6 of 6 | 6 of 6 | 253 s | 337 s | 538k | 417k | $0.37 | $0.16 |
| a to f | Opus 5.6 | 6 of 6 | 6 of 6 | 418 s | 150 s | 439k | 305k | $0.85 | $0.72 |
| m to r, not seen | Haiku 5.5 | 4 of 6 | 5 of 6 | 106 s | 105 s | 441k | 717k | $0.09 | $0.03 |
| m to r, not seen | Sonnet 5.6 | 6 of 6 | 6 of 6 | 190 s | 103 s | 322k | 445k | $0.33 | $0.38 |
| m to r, not seen | Opus 5.6 | 6 of 6 | 6 of 6 | 101 s | 92 s | 321k | 390k | $0.67 | $0.76 |

**On tasks it had not seen, pkgpls cost Claude more input tokens** (21% to 63%), and Sonnet and Opus
about 15% more money. The time fell most in the task with three distributions: 52 s to 18 s, 112 s to
16 s and 40 s to 14 s. In the others it is mostly a tie or a loss. Haiku's wrong answer with pkgpls added
two libraries that the binary does not need.

## Gemini, with the hook in Antigravity

The first six tasks again, on 2026-12-28 with agy 1.6.4, which has hooks now. All answers were right.

| Model | Time without | Time with | Input tokens without | Input tokens with |
|---|---|---|---|---|
| Gemini Helium (high) | 294 s | 154 s | 982k | 403k |
| Gemini Hydrogen (high) | 281 s | 227 s | 676k | 407k |

Most of Helium's gain is one task, the install lines for three distributions: 118 s to 27 s. Hydrogen's
runs with pkgpls shared the machine with a test suite, so its times are not clean.

On the tasks `m_` to `r_`, which pkgpls had not seen, Helium got 6 of 6 both ways, in 146 s instead of
325 s and with 407k input tokens instead of 843k. It searches the web when it does not have pkgpls, and
that is what it saves: five of the six tasks were faster.

## After the hook answered for the release in the request, and for Python imports

Claude spent its extra tokens in two places: asking again for the release of a log, and asking about
Python modules, which pkgpls did not know. Both are answered by the hook now. One new task, `s_python`,
was written with that change and committed before any agent ran on it: a script with four imports whose
names are not the ones of their packages. All answers were right, one run each.

| Model | Time without | Time with | Input tokens without | Input tokens with |
|---|---|---|---|---|
| Haiku 5.5 | 15 s | 11 s | 92k | 56k |
| Sonnet 5.6 | 25 s | 17 s | 54k | 55k |
| Opus 5.6 | 16 s | 11 s | 53k | 36k |
| gpt-6-luna | 17 s | 10 s | 37k | 25k |
| gpt-6.2-sol | 16 s | 10 s | 59k | 44k |
| Gemini Helium (high) | 23 s | 14 s | 56k | 28k |
| **All** | **112 s** | **73 s** | **353k** | **244k** |

It is one task, of the kind that the change was made for. The Claude runs before this section did not
keep the session (`--no-session-persistence`), and those of Codex still do not (`--ephemeral`), so there the
hook cannot read which release the request names. The cost in dollars above also depends on what was
in the cache when a session began, which the order of the runs changes.

## Real builds, from nothing

The tasks above ask a question. Here the agent has to finish: a bare Debian 13, with no compiler, in
which every project has to be built from source and load. One run per model and side, on 2026-12-28,
one at a time on a machine with 4 processors and 4.2 to 5.5 GB. The only difference is the `pkgpls`
command in the system and one line of the prompt that says so. The projects were drawn at random among
those that pkgpls's development had never named, and the goal was committed before the first run: with
pkgpls, every model builds as many projects, for less money and fewer tokens.

**Set 1, four Python projects** (pilk, pyedflib, imgui, redislite). Missed: GPT lost a project.

| Model | Built | Time | Input tokens | Cost |
|---|---|---|---|---|
| Claude Haiku 5.5 | 4 → 4 | 1,219 → 727 s | 1.41 → 1.06 M | $0.034 → $0.034 |
| gpt-6-luna | 4 → **3** | 397 → **1,462 s** | 1.80 → **13.47 M** | |
| Gemini Helium (high) | 4 → 4 | 376 → **536 s** | 1.09 → 0.57 M | |

imgui has C made by a Cython that knew nothing of Python 3.13, and pkgpls gave up on it. What it does
to compilers also never reached a Python project on Debian or Ubuntu, whose Python calls
`x86_64-linux-gnu-gcc` and not `gcc`. And luna read the log of a running build 17 times.

**Set 2, four Perl modules and a Ruby gem** (Tickit, Sereal::Encoder, Text::Markdown::Discount,
FFI::Platypus, ruby-magic-static), with those faults corrected and never seen before. Missed: Gemini
was slower and dearer with pkgpls.

| Model | Built | Time | Input tokens | Cost |
|---|---|---|---|---|
| Claude Haiku 5.5 | 5 → 5 | 865 → **921 s** | 1.85 → 1.09 M | $0.047 → $0.027 |
| gpt-6-luna | 5 → 5 | 526 → 222 s | 1.16 → 0.78 M | |
| Gemini Helium (high) | 5 → 5 | 323 → **490 s** | 0.84 → **1.21 M** | |

pkgpls solved little of this by itself. It did not read the log that `cpanm` points to, did not know
Debian's `libtool-bin` from "unable to find GNU libtool", and showed the agent the modules that had been
built and not the one that had not.

**Set 1 again**, after its corrections. It is the set they were made on, so this says that they work and
not what to expect of another project.

| Model | Built | Time | Input tokens | Cost |
|---|---|---|---|---|
| Claude Haiku 5.5 | 4 → 4 | 536 → 389 s | 1.23 → 0.18 M | $0.039 → $0.006 |
| gpt-6-luna | 4 → 4 | 513 → 233 s | 2.45 → 0.32 M | |
| Gemini Helium (high) | 4 → 4 | 878 → 239 s | 0.73 → 0.12 M | |

**Set 2 again**, after its corrections: like set 1 again, it says that they work and not what to expect.

| Model | Built | Time | Input tokens | Cost |
|---|---|---|---|---|
| Claude Haiku 5.5 | 5 → 5 | 878 → 342 s | 1.21 → 0.59 M | $0.032 → $0.022 |
| gpt-6-luna | 5 → 5 | 212 → **226 s** | 0.75 → **0.81 M** | |
| Gemini Helium (high) | 5 → 5 | 479 → 200 s | 1.09 → 0.32 M | |

luna was slightly behind with pkgpls: most of its commands read the log of a build that was still running.
pkgpls asked it not to only for Python projects, and now asks for Perl and Ruby too. That is not measured.

**Set 3, four Perl modules** (Graphics::Libplot, DBD::Sybase, Audio::Scan, ZMQ::FFI), after what set 2
taught and never seen before. **Met, by all three**, though by little with Gemini: 10% in one run can be luck.

| Model | Built | Time | Input tokens | Cost |
|---|---|---|---|---|
| Claude Haiku 5.5 | 4 → 4 | 1,182 → 587 s | 1.18 → 0.41 M | $0.027 → $0.011 |
| gpt-6-luna | 4 → 4 | 386 → 230 s | 0.75 → 0.26 M | |
| Gemini Helium (high) | 4 → 4 | 451 → 410 s | 0.63 → 0.57 M | |

Without pkgpls, Haiku chose to compile libzmq and OpenSSL too, which the prompt did not ask for, and that is
part of its time. With it, all three had to find out alone that DBD::Sybase wants `SYBASE=/usr`. Only Gemini
ran the modules' own tests; three failed, pkgpls showed one, and it took some ten commands to find the others.

**Set 4, four R packages and two Ruby gems** (RCurl, RcppParallel, ncdf4, eaf, rdiscount, fcgi), never seen
before, in two rounds with the same version of pkgpls. It was drawn and committed before pkgpls did anything
of its own for R. In all twelve runs, all six were built. **Met by Claude and Gemini in both rounds; GPT
missed it in the first**, by 5% of tokens.

| Model | Round | Time | Input tokens | Cost |
|---|---|---|---|---|
| Claude Haiku 5.5 | 1 | 878 → 279 s | 0.56 → 0.25 M | $0.016 → $0.008 |
| | 2 | 647 → 267 s | 0.37 → 0.25 M | $0.012 → $0.008 |
| gpt-6-luna | 1 | 320 → 248 s | 0.41 → **0.43 M** | |
| | 2 | 299 → 248 s | 1.40 → 0.20 M | |
| Gemini Helium (high) | 1 | 241 → **253 s** | 0.38 → 0.22 M | |
| | 2 | 264 → 248 s | 0.42 → 0.18 M | |
| **All** | both | **2,649 → 1,543 s** | **3.55 → 1.52 M** | |

57% fewer input tokens and 42% less time in all. Claude's time is where most of the seconds are: Gemini took as
long with pkgpls as without. In every run with it, pkgpls stopped at RcppParallel, which said "requires cmake
(>= 3.5); cmake was not found", and in both of
Claude's it even said that all had worked. Both faults are corrected after these runs:
one command now installs the four R packages and one the two gems, with no agent.

Without pkgpls, the same model on the same set took up to 2.5 times as long in one run as in the other: one
run says little about seconds. Tokens differ less, but by up to 1.5 times too.

**A fault of the box, until here.** In sets 1 to 4 each command of the agent ran in a system of its own: it did
not see the processes of the others, so an agent could not look at an install that it had left running. That
is worse for whoever uses more commands, and those are the runs without pkgpls. In none of the 42 runs whose
records were kept did a command find the package manager locked by one that it could not see. In the first runs
of set 5 it happened: one of GPT without pkgpls stopped there with nothing installed, and another went on for
23 minutes. Those runs are not counted, though they favoured pkgpls. From here on all the commands of a run
share one system, as on any machine.

**Set 5, two R packages, three Perl modules and a Ruby gem** (bigmemory, fftwtools, Imager, Authen::Krb5,
Punk::Queue, pf2), from the distribution or from source as the agent prefers: three of them are in Debian,
compiled. It was frozen before `pkgpls get`, which is made for this, was written. Six models of three levels, one
run each, on 2026-12-29. The goal: each model gets as many projects, in less time and with fewer input tokens.
**Missed**: the two strongest models were faster alone, and Sonnet used as many tokens. In all twelve runs all
six loaded.

| Model | Time | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| Claude Haiku 5.5 | 896 → 735 s | 0.33 → 0.18 M | 4,112 → 2,744 | $0.008 → $0.005 |
| Claude Sonnet 5.6 | 748 → 158 s | 0.12 → **0.12 M** | 1,923 → 1,075 | $0.115 → $0.058 |
| Claude Opus 5.6 | 154 → **161 s** | 0.15 → 0.08 M | 2,641 → 991 | $0.274 → $0.120 |
| gpt-6-luna | 792 → 179 s | 0.85 → 0.25 M | 3,756 → 1,814 | |
| gpt-6.2-sol | 492 → 164 s | 1.58 → 0.27 M | 3,204 → 913 | |
| gpt-6.3-astra | 136 → **164 s** | 0.36 → 0.24 M | 1,978 → 943 | |
| **All** | **3,218 → 1,561 s** | **3.37 → 1.13 M** | **17,614 → 8,480** | |

Most of the seconds are one choice. Haiku, Sonnet and luna alone let apt bring the packages that Debian only
recommends: 1,536 packages with luna, and eleven minutes for each of the three. The other three asked for none, as
pkgpls does. pkgpls does not compile faster than an agent that knows this. With it, Haiku lost eight minutes in a
`sleep 600` beside a command that had ended after two, and every model had to install `patch` by hand.

**Set 6, the same mix** (Rsymphony, sacRebleu, Search::Xapian, Net::Libdnet, QR::Code, ds9), drawn and frozen
before pkgpls was tried with any of them, after what set 5 taught: `patch` comes from the start, and the help says
how long it takes. It can also build the languages at the same time now, but in these runs it did not: it asks
for 1.5 GB for each build, and the box has 2.3 GB in all. The same six models and goal, one run each. **Missed by one of six**: astra was
faster alone. In all twelve runs all six loaded.

| Model | Time | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| Claude Haiku 5.5 | 236 → 151 s | 0.33 → 0.27 M | 7,663 → 6,071 | $0.013 → $0.009 |
| Claude Sonnet 5.6 | 840 → 160 s | 0.23 → 0.21 M | 3,736 → **3,894** | $0.182 → $0.127 |
| Claude Opus 5.6 | 191 → 157 s | 0.23 → 0.14 M | 4,716 → 2,496 | $0.313 → $0.208 |
| gpt-6-luna | 285 → 192 s | 0.53 → 0.38 M | 3,264 → **3,624** | |
| gpt-6.2-sol | 178 → 147 s | 1.03 → 0.46 M | 3,421 → 1,932 | |
| gpt-6.3-astra | 143 → **153 s** | 0.32 → 0.24 M | 1,663 → 1,140 | |
| **All** | **1,873 → 960 s** | **2.67 → 1.69 M** | **24,463 → 19,157** | |

49% less time and 37% fewer input tokens in all, and a third less money for the Claude models. But Sonnet alone,
with the recommended packages again, is most of the time: the other five took 23% less. In each run pkgpls got five of
the six in one command and left Rsymphony to the agent. Debian's own does not load, and to build it the library
SYMPHONY asks for zlib, which its package in Debian does not say.

**Set 7, the same mix** (s2, nanonext, Net::Pcap, Graph::Nauty, File::Raw::Hash, geoip2_c), drawn and frozen before
pkgpls was tried with any of them, after what set 6 taught: pkgpls asks pkg-config what each new library is linked
with. The same six models and goal, for the sum of two rounds. **Missed by one of six**: astra was faster alone. In
all 24 runs all six loaded, and in the 12 with pkgpls one command of it got the six.

| Model | Time, round 1 | Time, round 2 | Input tokens, both | Cost, both |
|---|---|---|---|---|
| Claude Haiku 5.5 | 1,089 → 108 s | 1,075 → 115 s | 1.07 → 0.20 M | $0.028 → $0.007 |
| Claude Sonnet 5.6 | 769 → 119 s | 141 → 120 s | 0.31 → 0.17 M | $0.233 → $0.094 |
| Claude Opus 5.6 | 176 → 120 s | 160 → 121 s | 0.24 → 0.15 M | $0.411 → $0.207 |
| gpt-6-luna | 612 → 118 s | 768 → 116 s | 5.46 → 0.39 M | |
| gpt-6.2-sol | 131 → 118 s | 125 → **127 s** | 0.93 → 0.59 M | |
| gpt-6.3-astra | 113 → **132 s** | 243 → **251 s** | 0.64 → 0.45 M | |
| **All** | **2,890 → 715 s** | **2,512 → 850 s** | **8.66 → 1.95 M** | |

71% less time and 78% fewer input tokens in all, and 54% less money for the Claude models. Read it with this:

- Five of the twelve runs without pkgpls took ten minutes or more, and they are most of both sums. In the other seven
  pairs pkgpls took 9% less time and 37% fewer input tokens.
- Four of those five installed Debian's recommended packages, and luna in round 1 compiled s2, which Debian has
  ready. It is not a rule: Sonnet did it in three of its four
  runs of sets 5 to 7. In the other one it made no mistake, and pkgpls was 15% faster for a third of the money.
- luna's 4.55 M tokens without pkgpls in round 1 are mostly one question, whether a build had ended, asked again and
  again. In round 2 it used 0.90 M.
- Both runs of astra in round 2 took twice as long as in round 1, also inside one command of pkgpls (101 and 223 s).
  Why is not known.
- The languages were not built at the same time here either, for the reason given in set 6.

**Set 8, the same mix** (rgrpc, kza, Sys::Virt, Compress::Raw::Bzip2, Enum::Declare, alexandria-zoom), with the
languages built at the same time within the memory of the box. The same models and goal, for the sum of two rounds.
**Missed, and in half of the runs pkgpls made the result worse.** All six load in all 24 runs, which is the rule that was
frozen. But rgrpc without gRPC is a stub: it loads, and each of its functions fails.

| Model | Time, round 1 | Time, round 2 | Input tokens, both | Cost, both | Complete rgrpc |
|---|---|---|---|---|---|
| Claude Haiku 5.5 | 446 → 106 s | 400 → 104 s | 0.74 → 0.33 M | $0.020 → $0.009 | 2 → **0** of 2 |
| Claude Sonnet 5.6 | 424 → 137 s | 367 → 208 s | 0.29 → **0.40 M** | $0.253 → $0.245 | 2 → 2 |
| Claude Opus 5.6 | 162 → **188 s** | 201 → 163 s | 0.28 → 0.20 M | $0.436 → $0.275 | 2 → 2 |
| gpt-6-luna | 238 → 103 s | 208 → 110 s | 1.18 → 0.49 M | | 2 → **0** |
| gpt-6.2-sol | 141 → 102 s | 144 → 97 s | 1.19 → 0.50 M | | 2 → **0** |
| gpt-6.3-astra | 146 → **149 s** | 122 → **169 s** | 0.79 → 0.48 M | | 2 → 2 |
| **All** | **1,557 → 785 s** | **1,442 → 851 s** | **4.46 → 2.40 M** | | **12 → 6 of 12** |

45% less time and 46% fewer input tokens, but not for the same result. Read it with this:

- Alone, each model saw that rgrpc was a stub and built it again, or read its source before and brought gRPC. With pkgpls,
  sol, luna and Haiku took our word that it "loads". sol told the person both times, luna once and Haiku never.
- What completing it costs is in the times of the other three, and not in the times of these. It was 26 to 85 s.
- alexandria-zoom failed in each run with pkgpls, for want of `yaz`, and each model repaired that.
- Haiku, Sonnet and luna installed Debian's recommended packages when alone, in both rounds. In the six pairs of the other
  three, pkgpls took 5% less time and 48% fewer input tokens.
- The first run of Opus without pkgpls is a repetition. We had run our own tests during the original one, which took 561 s,
  and it would have been to our advantage. During Sonnet's second run without pkgpls we ran small ones, for some seconds.
- The box gave the output of a command only when it ended, here and in the sets before, so that agents looked at
  processes and logs, or slept, to know how it was going. That happened on both sides, and we do not know which one it cost
  more. The next set has a box that shows it as it comes, and its times are not to be compared with these.

What we do about it is in [improvements.md](improvements.md).

**Set 9, the same mix** (rsvg, watcher, simStateSpace, Compress::Snappy, Game::Brandubh, rbsecp256k1). Here each project
has to **work**, not only load: a small use of each one was written, tried on a system made by hand, and frozen before
the first run, and the task tells the agent that they are going to be used. The box shows what a command says as it runs.
All six work in all 24 runs, on both sides.

| Model | Time, round 1 | Time, round 2 | Time, both | Input tokens, both | Cost, both | Commands after `get` |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 1,029 → 371 s | 1,027 → 473 s | −59% | 2.48 → 1.17 M | $0.063 → $0.033 | 13, 18 |
| Claude Sonnet 5.6 | 1,142 → 190 s | 1,006 → 199 s | −82% | 0.44 → 0.33 M | $0.443 → $0.233 | 4, 3 |
| Claude Opus 5.6 | 528 → 206 s | 517 → 210 s | −60% | 1.10 → 0.24 M | $1.610 → $0.424 | 5, 3 |
| gpt-6-luna | 1,077 → 178 s | 418 → 294 s | −68% | 11.47 → 0.80 M | | 0, 19 |
| gpt-6.2-sol | 254 → 221 s | 279 → 216 s | −18% | 3.03 → 0.82 M | | 6, 7 |
| gpt-6.3-astra | 242 → **244 s** | 262 → 186 s | −15% | 1.70 → 1.25 M | | 2, 1 |
| **All** | **4,272 → 1,410 s** | **3,509 → 1,578 s** | **−62%** | **20.23 → 4.60 M** | | |

62% less time, 77% fewer input tokens and, for the Claude models, 67% less cost. The goal had four parts. Three were
reached in each of the six models: as many projects that work, in less time, with fewer tokens. **The fourth was missed**:
at most one command after `get`, which only luna's first run and astra's second one did. Read it with this:

- Haiku and Sonnet installed Debian's recommended packages when alone, in both rounds, and luna in the first: 631 to 798 s
  each time. In the seven pairs without them, pkgpls took 37% less time and 64% fewer input tokens.
- What the models did after `get` was no repair. They read manuals to write a small use of each project, for up to 162 s, for
  we only said that each one loads.
- astra gains the least. It ran 21 and 25 commands while `get` worked, and sol 13 in one run, although the box now shows
  its output.
- rbsecp256k1 was built twice in all 12 runs, for `get` did not see that it wants autoconf, and simStateSpace in one. R
  compiled one file after another, and that was most of the time of `get`.
- In Haiku's second run `get` took 381 s, in the place of 154 to 220. Each compilation took three times as long, on
  the same box, and we do not know why. The run stays in the sums.
- Two runs of sol without pkgpls were thrown away and repeated. In the first our machine ran out of memory, for we had opened
  a browser beside the measurement. In the second we had started the box in a way that let no command in.
- Two rounds for each model are few: luna alone took 1,077 s and then 418 s.

**Set 10, the same mix** (git2r, RDieHarder, SuperGauss, B::Utils, Markdown::Simple, rcee_packaged_tarball), with the same
rules. All six work in all 24 runs, on both sides.

| Model | Time, round 1 | Time, round 2 | Time, both | Input tokens, both | Cost, both | Commands after `get` |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 405 → 242 s | 540 → 209 s | −52% | 1.36 → 0.86 M | $0.046 → $0.024 | 4, 16 |
| Claude Sonnet 5.6 | 395 → 184 s | 358 → 248 s | −43% | 0.50 → **0.58 M** | $0.396 → $0.343 | 4, 10 |
| Claude Opus 5.6 | 696 → 212 s | 1,491 → 216 s | −80% | 1.15 → 0.33 M | $1.589 → $0.641 | 5, 6 |
| gpt-6-luna | 476 → 223 s | 950 → 176 s | −72% | 7.96 → 0.60 M | | 10, 7 |
| gpt-6.2-sol | 189 → 181 s | 254 → 193 s | −16% | 2.65 → 0.61 M | | 8, 6 |
| gpt-6.3-astra | 198 → 185 s | 165 → **178 s** | **0%** | 0.94 → **1.02 M** | | 1, 4 |
| **All** | **2,359 → 1,227 s** | **3,758 → 1,220 s** | **−60%** | **14.56 → 3.99 M** | | |

60% less time, 73% fewer input tokens and, for the Claude models, 50% less cost. **The goal was missed in three of its
parts.** As many projects work as without pkgpls, but astra was not faster, where the goal was 30%, astra and Sonnet read more
tokens than alone, by 8% and 16%, and only one run of twelve had at most one command after `get`. Read it with this:

- In seven of the twelve runs without pkgpls the model installed Debian's recommended packages, for 113 to 686 s. In the five
  pairs without them, pkgpls took 37% less time and 55% fewer input tokens.
- `get` had two errors in every run. It said that rcee_packaged_tarball does not load, for its file is
  `rcee/packaged_tarball`, and built it again, and most of what the models did afterwards was to look into that. And it did not
  see that RDieHarder asks for `gsl-config`, and built it twice.
- **Alone, Opus delivered more in the second round.** It says that six generators of RDieHarder give wrong numbers with no
  error, found a function that has the name of one of R's, and corrected it. With pkgpls it used the same version and
  noticed nothing. We checked it on a clean system: three of the `R_*` generators give only NaN, with p = 1, which reads as
  a pass, and R and the package both export `unif_rand`. Part of the time that Opus saved with pkgpls was work that it did
  not do.
- astra alone downloads the sources and compiles while Debian's packages are being installed. `get` waits for them.
- Haiku's first run with pkgpls was repeated, and the new one counts. We had run our own tests beside the first, and that was
  decided before the repetition: 322 s, 0.78 M tokens, 18 commands after `get`. With it Haiku would have 44% less time and
  3% more tokens.
- Small checks of ours, of some 13 s, also ran beside Opus's first run without pkgpls, which took 696 s. It was not repeated.

**Set 11, projects never tried before** (xslt, bigcurve, poisbinom, Text::Hunspell, Punk::OAuth2, http3), on the same Debian 13.
A run is stopped at 1,500 s. With pkgpls all six work in all 12 runs. Without it they work in 10 of 12: two runs were stopped, with
five and four projects working.

| Model | Time, round 1 | Time, round 2 | Time, both | Input tokens | Cost | Commands after `get` |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 1,186 → 254 s | 1,100 → 272 s | −77% | 2.08 → 0.38 M | $0.054 → $0.014 | 3, 3 |
| Claude Sonnet 5.6 | 1,183 → 286 s | stopped, 4 of 6 → 356 s | at least −76% | 0.39 → 0.23 M, round 1 | $0.322 → $0.166, round 1 | 5, 7 |
| Claude Opus 5.6 | 1,233 → 280 s | 1,445 → 279 s | −79% | 1.08 → 0.42 M | $1.536 → $0.800 | 8, 9 |
| gpt-6-luna | 519 → 235 s | stopped, 5 of 6 → 229 s | at least −77% | 1.45 → 0.15 M, round 1 | | 0, 0 |
| gpt-6.2-sol | 916 → 276 s | 987 → 280 s | −71% | 7.34 → 1.67 M | | 5, 3 |
| gpt-6.3-astra | 317 → 318 s | 255 → **262 s** | **+1%** | 1.53 → 1.26 M | | 2, 2 |
| **All** | **5,354 → 1,649 s** | **6,791 → 1,678 s** | **at least −73%** | **13.87 → 4.11 M** | | |

A stopped run left no count of its tokens, so its pair is out of the tokens and the cost, and its time is counted as the 1,502 s
at which it was stopped. In the ten pairs that remain, 70% fewer input tokens and, for the Claude models, 49% less cost. **The goal was
missed in two of its parts:** astra was not faster, where the goal was 15%, and only luna had at most one command after `get`.
Read it with this:

- **One project of the six favours us.** Punk::OAuth2 brings many modules. sol and Opus ran the tests of every one, for 863 and
  1,002 s in the second round, and the second run of Sonnet was stopped in the middle of it. `get` runs the tests of
  Punk::OAuth2 itself, and not those of what it brings: **it checks less, and part of the time saved is that.** Haiku, alone,
  did as `get` does in the second round, and that command took 162 s.
- In five of the twelve runs without pkgpls one install took 603 to 649 s, for it brought the packages that Debian only
  recommends. For luna, Sonnet and Haiku that is much of the difference.
- What is left of the time is mostly not ours: `get` took 212 to 230 s in eleven of the runs, and 279 s in the other, on a busy machine.
- astra alone already does most of what `get` does: it builds several at once, while Debian's packages are being installed.
- `get` took two packages of R compiled by Posit, that the request did not name among its sources. Sonnet saw it and left them out
  with `--no-posit`. sol built them again from CRAN.
- **The choice of the six hid a defect of `get`.** After the set we asked for Punk::OAuth2 without the Ruby gem, on the same bare
  Debian, and it did not load: `get` had not seen that a module of CPAN with C wants a compiler. In the set the gem had brought one.
- After `get`, the Claude models installed a dictionary for Text::Hunspell. In the second round Opus and Sonnet also installed
  the module for which some tests of Punk::OAuth2 had skipped, and tried the server of http3. In the next release the
  report names the first two.
- sol and astra do not wait for `get`: in the second round sol ran 18 commands while it worked, and used
  1.21 M tokens against 0.45 M in the first.
- **Our test system had a defect, and we threw away four runs of sol and two unfinished ones of Opus.** It started the
  commands deaf to two signals, and had no other users, so that some tests of what Punk::OAuth2 brings failed or hung there
  and not on a real machine. The four of sol, without and with: 679 → 254 s, and 935 → 515 s; in the last one it did not use `get`. The pairs of astra and luna
  are from before the last corrections of it. astra left the tests of those modules out, and luna's second run was
  still going from module to module when it was stopped.
- The first pair of astra was run while a remote screen used more than a processor, and was repeated: 300 → **757 s**, 0.90 → 1.13 M
  tokens. In the first pair of the table other programs still took a whole processor, on both sides.
- The request had a sentence about a file of our test system, and it made sol, Sonnet and Haiku look into it. The next set has
  a system without it.

**The hook alone.** The same six projects of set 11, by the three models that had installed Debian's recommended packages there. One
side has nothing. The other has only our hook, of which the agent is not told, and nobody names `get`. Debian 13, two rounds in the new
test system, 1,500 s at most. The goal was written before the first run: for each model, as many projects that work, at least 30%
less time and no more input tokens.

| Model | Time, round 1 | Time, round 2 | Time, both | Input tokens | Cost | Projects that work |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 670 → 420 s | 1,087 → 411 s | −53% | 2.02 → 1.74 M | $0.051 → $0.045 | 12 → 12 of 12 |
| Claude Sonnet 5.6 | stopped, 4 of 6 → 1,198 s | 992 → 452 s | at least −34% | 0.47 → 0.40 M, round 2 | $0.265 → **$0.266**, round 2 | 10 → 12 of 12 |
| gpt-6-luna | 475 → **600 s** | 608 → 452 s | **−3%** | 7.32 → 4.28 M | | 12 → 12 of 12 |
| **All** | | | **at least −34%** | | | **34 → 36 of 36** |

**The goal was missed by luna in time**, 3% less where it was 30%, and in the first round it was 26% slower. Haiku met all of it. Sonnet
met the time and the projects, but its tokens are known for one round only, for the run that was stopped left no count. Read it with this:

- Most of the gain is one thing. The first look for R was answered with an install line that leaves the recommended packages out,
  and Haiku and Sonnet went on with the same options: their first install took 51 to 57 s, and 128 to 654 s without the hook.
- The hook stopped only one install, of luna in the second round. It let two of luna's pass, of 122 and 108 s, for it counted the
  packages that are only recommended and not their size.
- In luna's first round it also said to install R while R was being installed, and nothing told luna of `get`: it built the modules
  of CPAN one after another for 331 s.
- In Sonnet's first round 1,008 of the 1,198 s are one `cpanm` that ran the tests of every module. The run without the hook that was
  stopped did the same. In the second round neither did.
- Two rounds are few: alone, Haiku took 670 s and then 1,087 s. The projects were not new to us, but the hook knows nothing of them.
- With `get`, in set 11, the same models took 229 to 356 s. The hook alone is far from that.

**pkgpls installed, and not named.** The same again, with the command and the hook of a newer version in the box, and not a word of either in
the request: the agent hears of `pkgpls get` from the hook. One round, against the runs with nothing of the first round above. The goal,
written before: at least 60% less time over two rounds, fewer input tokens, and `get` used in every run.

| Model | Time | Input tokens | Used `get` |
|---|---|---|---|
| Claude Haiku 5.5 | 670 → 324 s, −52% | 0.84 → 0.72 M | yes |
| Claude Sonnet 5.6 | stopped, 4 of 6 → 1,293 s | not known → 0.57 M | **no** |
| gpt-6-luna | 475 → 300 s, −37% | 3.32 → 0.41 M | yes |

All six work in the three runs. **The goal was missed, and we stopped after one round**, for the cause was known. Sonnet read our command
and its help, saw that `get` can take packages from Posit, which the request does not name as a source, and did it all by hand. It was right:
what the hook offers now takes nothing from Posit, and says each place that it takes from. After `get`, Haiku spent 115 s and luna
some 70 s on what `get` had left out: a dictionary, the modules without which some tests skip, and a server to try http3.

**The same with the corrected version**, two rounds. The goal, as before: for the sum of each model at least 60% less time than with nothing,
fewer input tokens, as many projects that work, and `get` used in every run.

| Model | Time, round 1 | Time, round 2 | Time, both | Input tokens | Cost | Used `get` |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 670 → 315 s | 1,087 → 557 s | −50% | 2.02 → **3.53 M** | $0.051 → **$0.075** | 1 of 2 |
| Claude Sonnet 5.6 | stopped, 4 of 6 → 290 s | 992 → 478 s | at least −69% | 0.47 → **0.63 M**, round 2 | $0.265 → **$0.305**, round 2 | 2 of 2 |
| gpt-6-luna | 475 → 265 s | 608 → 328 s | −45% | 7.32 → 2.66 M | | 2 of 2 |
| **All** | | | **at least −58%** | | | **5 of 6** |

All six work in the six runs, against 34 of 36 with nothing. **The goal was missed.** Only Sonnet met the time, only luna the tokens, and
Haiku did not use `get` in the second round. Read it with this:

- Haiku read the offer twice and kept to `cpanm` and `gem`, for the request names CPAN and rubygems.org. The offer did not say that `get`
  runs those same programs.
- **With pkgpls Haiku read 75% more tokens and cost 45% more.** The most of it is in its second round, 53 commands, that tried http3 with a
  client of its own. In the first round it also gave 24 commands after `get`.
- Sonnet spent 250 s of its second round after `get`, most of them on http3, and it told its user of a fault that it found there.
- luna looked for R with `command -v`, that prints nothing, and so heard of `get` only after it had installed R by hand, in both rounds.
- The runs with nothing are those of the hook alone, above, of the same day and machine. They were not run again.

**The third version**, with the offer of `get` first, saying that it runs `cpanm`, `gem` and R's own installer, and a report that says what is
left to try. The same goal, written before: for the sum of each model at least 60% less time than with nothing, fewer input tokens, as many
projects that work, and `get` used in every run.

| Model | Time, round 1 | Time, round 2 | Time, both | Input tokens | Cost | Used `get` |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 670 → 259 s | 1,087 → 279 s | −69% | 2.02 → 0.72 M | $0.051 → $0.025 | 2 of 2 |
| Claude Sonnet 5.6 | stopped, 4 of 6 → 293 s | 992 → 317 s | at least −76% | 0.47 → 0.30 M, round 2 | $0.265 → $0.234, round 2 | 2 of 2 |
| gpt-6-luna | 475 → 268 s | 608 → 316 s | **−46%** | 7.32 → 1.63 M | | 2 of 2 |
| **All** | | | **at least −67%** | | | **6 of 6** |

All six work in the six runs, against 34 of 36 with nothing. Haiku met every part of the goal, and Sonnet all that can be known: its first
run with nothing was stopped and left no count of tokens. **luna missed the time again**, 46% where 60% was the goal. Read it with this:

- Of luna's 268 s in the first round, 215 are `get` itself. The goal asks for 217 s a run, so that nothing the hook says can reach it.
- In its second round luna heard of `get` only at 81 s. It had looked for R in silence, and the hook saw only another error of the same command.
- In one run Haiku left out the `--no-posit` that the hook offers, and two packages of R came compiled by Posit, that the request does not
  name. It told its user.
- Sonnet ran `get` again for geographiclib in both rounds, 35 and 39 s, for a part of bigcurve that wants it.
- The runs with nothing are the same as above, and the machine was freer in the second round of this version: other programs took 6 to 7% of a
  processor, and 18 to 20% in those.
- This is the third version tried on the same six projects. What was corrected in between was the hook and the report, and not the projects,
  but only new ones will tell how much of it is general.

**Set 12, projects never tried before** (glpsol, jqr, Punk::Observe, Time::Keeper::Recurrence, libdeflate, ruby-magic), on the same Debian 13. The
version after the third, with a faster `get`. It was made on the eleventh set, and these six were drawn and frozen, with the goal, before
pkgpls was tried with any of them. pkgpls is installed and the request does not name it. The goal, for the sum of two rounds in each model: at
least 60% less time than with nothing, fewer input tokens, as many projects that work, and `get` used in every run.

| Model | Time, round 1 | Time, round 2 | Time, both | Input tokens | Cost | Used `get` |
|---|---|---|---|---|---|---|
| Claude Sonnet 5.6 | stopped at 1,501 → 280 s | 1,495 → 293 s | at least −81% | 0.85 → 0.31 M, round 2 | $0.428 → $0.214, round 2 | 2 of 2 |
| gpt-6-luna | 534 → 227 s | 516 → 229 s | **−57%** | 4.10 → 0.43 M | | 2 of 2 |
| Claude Haiku 5.5 | 696 → 317 s | 613 → 292 s | **−53%** | 2.36 → 1.64 M | $0.057 → $0.045 | 2 of 2 |
| **All** | | | **at least −69%** | | | **6 of 6** |

All six work in the twelve runs. **The goal of time was missed by two of three models**, by 36 s in luna and 85 s in Haiku. The gain is there in
projects that nothing was made for. Read it with this:

- `get` took from 158 to 191 s in each run, most of what luna spent. It built libdeflate twice, for it did not see that it wants CMake.
- Haiku read the offer twice in the first round and went on by hand for some 80 s, until its build was stopped.
- After `get` Haiku tried each project itself, in 12 and 20 commands, though the report said which had run their own tests.
- jqr answers without jsonlite, but cannot print the answer. Four of the six runs with pkgpls installed it by hand.
- Sonnet with nothing ran the tests of everything that CPAN brings. With pkgpls it ran all those of the two modules that were asked for, and
  not those of the others: part of the difference is there.
- One run with nothing was stopped by the limit of 1,500 s and left no count of tokens, so its model is compared by the second round there.

**Set 12 again, a version that got worse.** A faster `get` and a better report, and a stop of the hook before the first install by hand. One
round, on the same six projects, and stopped there for its goal was lost: `get` was to be used in every run. All six work in the three runs.

| Model | With nothing | The version before | This version |
|---|---|---|---|
| gpt-6-luna | 534 s | 227 s | 203 s |
| Claude Haiku 5.5 | 696 s | 317 s | **391 s**: it slept for 240 s, and `get` had ended after 31 of them |
| Claude Sonnet 5.6 | stopped at 1,501 s | 280 s | **1,421 s**: it did not use `get` |

The hook had told Sonnet to install nothing before `get`, and in the same answer how to install R and Ruby by hand. The new stop then said that
it may go on by hand, and it did. The stop is taken out, and the answer says one thing.

**And the version after it, two rounds.** The goal was 60% less time in each model and `get` in every run. Two models met it, and Haiku did not.

| Model | With nothing | With pkgpls | Time | Input tokens |
|---|---|---|---|---|
| gpt-6-luna | 534 + 516 s | 198 + 202 s | -62% | -83% |
| Claude Sonnet 5.6 | 1,501 (stopped) + 1,495 s | 214 + 223 s | at least -85% | -82%, second round only |
| Claude Haiku 5.5 | 696 + 613 s | **434 + 577 s** | **-23%** | -37% |

Haiku used `get` after 99 s in the first run, and **not at all** in the second. These are the projects that the corrections were made with, so
this says that they work, and not what to expect of others. In these runs what the hook says is printed with the output of the command, where
an agent has reason not to trust it, and not given by Claude Code as in an installed plugin. That will be changed, and measured again.

**And with the plugin as a user has it.** The same projects again, two rounds, Claude only: what pkgpls says is now the answer of a hook of
Claude Code, and not text in the output of a command. The goal was 60% less time for Haiku, and `get` in every run. Both are met.

| Model | With nothing | With the plugin | Time | Input tokens | Cost |
|---|---|---|---|---|---|
| Claude Haiku 5.5 | 696 + 613 s | 189 + 175 s | -72% | -85% | -79% |
| Claude Sonnet 5.6 | 1,501 (stopped) + 1,495 s | 202 + 194 s | at least -86% | -88%, second round only | -80%, second round only |

Three corrections came with it, so how much is due to each is not known. The projects are still those that the corrections were made with.

**Set 13, projects never tried** (Rserve, spate, gslnls, Redis::Fast, File::Raw::Base64, xmlhash), drawn and frozen, with the goal of 60% less time in
each model and `get` in every run, before pkgpls was tried with any of them. **The first version lost it in the first round**, and was stopped.

| Model | With nothing | With pkgpls | Time | Input tokens |
|---|---|---|---|---|
| gpt-6-luna | 268 s | 147 s | -45% | -77% |
| Claude Haiku 5.5 | 513 s | **1,039 s** | **+103%** | +87% |
| Claude Sonnet 5.6 | 749 s | not run | | |

All six projects work in the five runs. Haiku never used `get`. The first offer did not reach it, for a fault of the test, and then pkgpls did not
know its `install.packages(..., lib=...)` for a build, and offered a module that does not exist. `get` itself brought the six at the first try, in 78 s.

**The second version, on the same projects**, so no longer a first try. How commands are read was corrected, and nothing of these projects. The runs
with nothing of the first round are the ones above. Sums of two rounds:

| Model | With nothing | With pkgpls | Time | Input tokens | Cost | Goal of 60% |
|---|---|---|---|---|---|---|
| gpt-6-luna | 268 + 314 s | 145 + 131 s | -53% | -87% | | **lost** |
| Claude Haiku 5.5 | 513 + 979 s | **736** + 129 s | -42% | -65% | -57% | **lost** |
| Claude Sonnet 5.6 | 749 + 863 s | 135 + 127 s | -84% | -52% | -37% | met |

All six projects work in the twelve runs, and `get` was used in six runs of six. The goal as a whole is lost, for it asked 60% of each model. In
its first round Haiku waited 600 s for a server that it had begun itself, after `get` had ended, and that time is counted. The runs with nothing
differ much, for some of them bring all that Debian recommends beside R, LaTeX included, which takes six to ten minutes.

**With what the report says of servers**, a third version on the same projects, tried to see if agents follow it. gpt-6-luna took 161 + 140 s, **no
less than before**. Claude Haiku 5.5 took 155 s in its first round, where it had 736, and waited for no server. Its second round does not count:
the limit of our account ended it before its first command.

**Set 14, projects never tried** (Rglpk, otelsdk, neojags, Git::Raw, PDL::Opt::GLPK, cmetrics), drawn and frozen on 2026-12-31, on the same Debian 13,
with the goal of 60% less time in the sum of two rounds. pkgpls is installed and nobody names it; Claude has the plugin. **Lost by all three.**

| Model | With nothing | With pkgpls | Time | Input tokens | Cost | Goal of 60% |
|---|---|---|---|---|---|---|
| gpt-6-luna | 758 + 736 s | 695 + 471 s | -22% | 8.03 → 3.45 M, see below | | **lost** |
| Claude Haiku 5.5 | 982 + 787 s | 625 + 606 s | -30% | 4.70 → 2.87 M, -39% | $0.103 → $0.072 | **lost** |
| Claude Sonnet 5.6 | 861 + 860 s | 717 + 521 s | -28% | 0.94 → **1.13 M**, +20% | $0.621 → $0.582 | **lost** |

- All six projects work in the twelve runs, and `get` was used in the six with pkgpls.
- `get` brought four of the six in some 110 s. otelsdk lacked the program `protoc`, and what CMake said of it was not read. neojags wanted an older
  rjags, and `get` went back only on neojags itself. Each model then did both by hand.
- otelsdk is most of what is left: it compiles one file at a time unless it is told of more processors, and took each agent 5 to 8 minutes.
- luna without pkgpls read 6.10 M tokens in one round and 1.93 M in the other, so no gain in tokens is claimed for it.
- Corrected after the set, and tried once with no agent on a clean Debian 13: one `get` brought the six, each passed its check, in 256 s. The projects are
  no longer unseen, so this says that the lacks were repaired, and nothing of the goal.
- With nothing, gpt-6.3-astra did the six in 239 s in its first run: less than `get`, that took 256 to 278 s. The request only takes CRAN itself. Without that
  rule `get` takes what Posit has compiled, and took 134 s, one run.

**Set 14 repeated** on the same day with pkgpls at 7515a89, after what it lacked was corrected, with the same goal, and with gpt-6.3-astra, that was not in
it. The runs with nothing are the same, and astra's are new. **It cannot win the set, for these projects were corrected for: it says whether the correction reaches
the agents. Lost by all four, Sonnet and Haiku by less than one point.**

| Model | With nothing | With pkgpls | Time | Input tokens | Cost | Goal of 60% |
|---|---|---|---|---|---|---|
| Claude Sonnet 5.6 | 861 + 860 s | 349 + 345 s | **-59.7%** | 0.94 → 0.56 M, -41% | $0.621 → $0.369, -41% | **lost** |
| Claude Haiku 5.5 | 982 + 787 s | 372 + 348 s | **-59.3%** | 4.70 → 1.23 M, -74% | $0.103 → $0.035, -66% | **lost** |
| gpt-6-luna | 758 + 736 s | 372 + 371 s | -50% | 8.03 → 1.76 M, see above | | **lost** |
| gpt-6.3-astra | 239 + 223 s | 324 + 393 s | **+55%, worse** | 1.51 → 1.43 M | | **lost** |

- All six projects work in the sixteen runs. `get` was used in seven of the eight with pkgpls: in its second one astra read what the command is, did all by hand, and
  took 393 s, for it built otelsdk with two processors.
- `get` took 271 to 312 s of each run, and otelsdk most of it. By hand astra takes less than that for all: it asks the compiler for less (`-O1`).
- One run before these, of luna at 0b1de65, is not in the table: 480 s. `get` stopped two compilers of its own (demand 117), and that was corrected.
- `get` said that a test of PDL::Opt::GLPK fails, and it does not (demand 119). In the first round the four looked for the cause.

**Set 15, projects never tried** (janssonr, image.CannyEdges, r2sbml, Compress::Raw::Lzma, POSIX::RT::Spawn, rroonga), drawn with seed 15 and frozen on
2026-12-31, before pkgpls was tried with any of them, on the same Debian 13. The request is that of a user: it does not say where from, so with pkgpls and
without it an agent can take what is compiled. pkgpls is installed and nobody names it; Claude has the plugin. The goal, for the sum of two rounds with one version:
as many projects that work, and 60% less time for Claude Haiku 5.5, Claude Sonnet 5.6 and gpt-6-luna; and for gpt-6.3-astra, less time than alone.

The result, on 2026-12-31, two rounds, seconds until the agent said that it had ended. All six worked in each of the 16 runs. **The goal was met by Haiku and lost by the other three.**

| Model | Without pkgpls | With it | Time | Tokens read | Cost | Goal |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 714 + 482 | 230 + 228 | -61.7% | -32% | $0.051 to $0.042 | met |
| Claude Sonnet 5.6 | 582 + 415 | 162 + 304 | -53.3% | -73% | $0.498 to $0.166 | lost |
| gpt-6-luna | 563 + 437 | 293 + 389 | -31.8% | -78% | not measured | lost |
| gpt-6.3-astra | 134 + 124 | 118 + 303 | +63.2% | -29% | not measured | lost |

- Much of what was lost is our own fault: the hook offered `pkgpls get --no-posit`, though nobody had asked for CRAN's own source. The four runs that wrote it so waited 268 to 274 s for `get`; the three that left it out, 120 to 128 s (demand 121).
- gpt-6.3-astra did not use pkgpls in the first round: its 118 s are its own work. In the second it used the command that the hook gave it and took more than twice its time alone. Alone, it changes r2sbml's build to link Debian's libsbml; `get` changes no project's files.
- In all seven runs that used `get`, rroonga failed at the first try and was repaired (demand 122).

**Set 16, projects never tried** (RcppGSL, sysfonts, cmtkr, Net::WebSocket::EVx, Time::Keeper::Zone, rb-libsvm), drawn with seed 16 and frozen on
2026-12-31, before pkgpls was tried with any of them, after what set 15 taught. The lists of the draw are longer than before, for they were running out. The same Debian 13,
the same kind of request and the same goal: for the sum of two rounds with one version, as many projects that work, and 60% less time for Claude Haiku 5.5,
Claude Sonnet 5.6 and gpt-6-luna; and for gpt-6.3-astra, less time than alone.

The result, on 2026-12-31, two rounds, seconds until the agent said that it had ended. All six worked in each of the 16 runs. **By the numbers the goal was met by Haiku and Sonnet and
lost by the other two. That of Sonnet rests on one slow run, whose cause is below.**

| Model | Without pkgpls | With it | Time | Tokens read | Cost | Goal |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 592 + 396 | 136 + 128 | -73.3% | -75% | $0.046 to $0.015 | met |
| Claude Sonnet 5.6 | 248 + 826 | 153 + 146 | -72.2% | -46% | $0.627 to $0.294 | met, by one slow run |
| gpt-6-luna | 339 + 275 | 126 + 132 | -58.0% | -87% | not measured | lost |
| gpt-6.3-astra | 144 + 134 | 117 + 217 | +20.1% | +37% | not measured | lost, `get` never used |

- Of the 826 s of Sonnet, 598 were one command. Its `apt-get install` of seven packages left out `--no-install-recommends`: asked again later on the same Debian, it brings some 1,100 packages, and 13 with the option, that it did give in the first round. `get` always gives it. Against its first round alone, Sonnet took 38% less.
- In its first round without pkgpls, Haiku lost some 125 s to a script of its own that hung. Without them it is some -69%.
- gpt-6.3-astra was never told of `get`: its first command also called curl, that was not there, and the hook answered only about curl (demand 125). Its four runs are its own work, and say nothing of `get` against it.
- `get` took 77 to 87 s in the six runs that used it. In all six it said that a test of Net::WebSocket::EVx fails, when the test only wanted a module that was not there, and the agent looked for the cause (demand 124).
- RcppGSL came ready from Debian without what it needs to compile for its user, and Sonnet installed that by hand in both rounds (demand 126).

**Set 17, projects never tried** (RProtoBuf, RcppBigIntAlgos, chebpol, Net::LibAsyncNS, Time::Keeper::Business, HDLRuby), drawn with seed 17 from the same lists and
frozen on 2026-12-31, before pkgpls was tried with any of them, after what set 16 taught. Rhpc was drawn too, and passed over: its releases since 0.26 want R 4.6, that Debian 13
does not have, and the last before them does not compile with R 4.5. The same Debian 13, the same kind of request and the same goal: for the sum of two rounds with one
version, as many projects that work, and 60% less time for Claude Haiku 5.5, Claude Sonnet 5.6 and gpt-6-luna; and for gpt-6.3-astra, less time than alone.

The result, on 2026-12-31, two rounds, seconds until the agent said that it had ended. All six worked in each of the 16 runs. **The goal was met by the four, for the first time; by gpt-6.3-astra only just.**

| Model | Without pkgpls | With it | Time | Tokens read | Cost | Goal |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 522 + 646 | 149 + 175 | -72.3% | -66% | $0.066 to $0.028 | met |
| Claude Sonnet 5.6 | 909 + 1489 | 219 + 210 | -82.1% | -31% | $0.648 to $0.429 | met |
| gpt-6-luna | 428 + 494 | 144 + 171 | -65.8% | -87% | not measured | met |
| gpt-6.3-astra | 125 + 159 | 141 + 128 | -5.3% | -43% | not measured | met, only just |

- gpt-6.3-astra used `get` in one round of the two: 128 s and 6 commands, where alone it took 159 s and 27. In the other it was offered `get` by its first answer, did all by hand, and took 16 s more than alone. One run is a sign, and no proof.
- Much of Sonnet's time alone is two things that it did itself. In the second round a simulation of its own hung for some 600 s; without them it is still some -76%. And in both it let apt bring what packages recommend: in the second, four packages were 1,096, with 1.2 GB to download, and are 11 with `--no-install-recommends`. `get` always gives that option, and gpt-6.3-astra does too.
- `get` took 92 to 108 s in the seven runs that used it, half of them or more for the package manager (demand 127).
- HDLRuby cost most of what came after `get`: the report pointed to its README.html, and the examples are in its README.md (demand 128).

**Set 18, projects never tried** (RcppAlgos, dicomr, LCMCR, X11::Xlib, Conf::Libconfig, scout_apm), drawn with seed 18 from the same lists and frozen on 2026-12-31, before
pkgpls was tried with any of them, after what set 17 taught. The draw gave none of R that Debian 13 has compiled, so there are three that it has not. The same Debian 13, the
same kind of request and the same goal: for the sum of two rounds with one version, as many projects that work, and 60% less time for Claude Haiku 5.5, Claude Sonnet 5.6 and
gpt-6-luna; and for gpt-6.3-astra, less time than alone. X11::Xlib is checked without a screen, and scout_apm only in what it compiles, for the rest wants Rails and the account of its service.

The result, on 2026-12-31 and 2027-01-01, two rounds, seconds until the agent said that it had ended. All six worked in each of the 16 runs. **The goal was met by the two of Claude and lost by the two of GPT.**

| Model | Without pkgpls | With it | Time | Tokens read | Cost | Goal |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 623 + 854 | 226 + 232 | -69.0% | -55% | $0.072 to $0.035 | met |
| Claude Sonnet 5.6 | 1206 + 913 | 422 + 319 | -65.0% | -32% | $0.734 to $0.465 | met |
| gpt-6-luna | 364 + 408 | 144 + 231 | -51.4% | -68% | not measured | lost |
| gpt-6.3-astra | 177 + 180 | 184 + 213 | +11.2% | +19% | not measured | lost |

- `get` left X11::Xlib out in every run that used it, and each agent brought libx11-dev and libxtst-dev by hand (demand 131). In three of them, both of gpt-6-luna and one of Haiku, our hook then stopped the right command, to offer the `get` that had just failed (demand 132). In the second round of gpt-6-luna that led to some 80 s of steps for this one module.
- gpt-6.3-astra was offered `get` in both rounds and never used it. What it gained in set 17 did not come again.
- RcppAlgos takes some three minutes to compile, and `get` takes it compiled from Posit. The agents alone compiled it.
- scout_apm 7.1.1 loads, and fails in plain Ruby when it times something, for it calls a method of ActiveSupport that it does not declare. Our check does not see that, for we believed that this part wanted Rails. Each model did the same with pkgpls and without: Haiku, Sonnet and gpt-6.3-astra found it and said it, or went round it, and gpt-6-luna said only that it loads. Sonnet alone spent a large part of its time there, some 700 s in the first round and 480 in the second.
- The network of the machine fell for some 20 minutes in the first round. Five runs that met it, three without pkgpls and two with it, were made again, whatever they had given, and the others are as they were.

**Set 19, projects never tried** (PoissonBinomial, ieeeround, vcfppR, Context::Vars, Gtk2::TrayIcon, rapidyaml_rb), drawn with seed 19 from the same lists and frozen on
2027-01-01, before pkgpls was tried with any of them, after what set 18 taught. Two were passed over, both of Perl: Curl::Impersonate, whose library is cloned from GitHub and
built, and is neither in the distribution nor on CPAN; and Gnome2::Wnck, for Debian 13 does not have the library that it wants. The same Debian 13, the same kind of request and
the same goal: for the sum of two rounds with one version, as many projects that work, and 60% less time for Claude Haiku 5.5, Claude Sonnet 5.6 and gpt-6-luna; and for
gpt-6.3-astra, less time than alone. Gtk2::TrayIcon is checked without a screen, and
rubygems.org has rapidyaml_rb compiled, so it is an easy one for both sides.

The result, on 2027-01-01, two rounds, seconds until the agent said that it had ended. All six worked in each of the 16 runs. **The goal, that is of time, was met by Claude Sonnet 5.6 and lost by the other three. All four spent less, for the same work.**

| Model | Without pkgpls | With it | Time | Tokens read | Cost | Goal |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 652 + 556 | 288 + 276 | -53.3% | -69% | $0.052 to $0.022 (-58%) | lost |
| Claude Sonnet 5.6 | 1501, stopped + 489 | 253 + 275 | -73.5% | -63%, second round | $0.269 to $0.115 (-57%), second round | met |
| gpt-6-luna | 507 + 642 | 331 + 305 | -44.6% | -92% | $0.129 to $0.016 (-88%) | lost |
| gpt-6.3-astra | 254 + 232 | 248 + 255 | +3.5% | -56% | $1.376 to $0.660 (-52%) | lost |

- The cost of Claude is what Claude Code says. That of the GPT models is worked out from their tokens and the standard prices of OpenAI for a short context, read on 2027-01-01, with what came from the cache at its own price. In the same way, in set 18 gpt-6-luna spent 63% less, $0.044 to $0.016, and gpt-6.3-astra 12% more, $1.27 to $1.43.
- Sonnet alone met the limit of 1500 s in the first round. All six worked by then, and it was still trying the tray icon on a virtual screen. It was stopped before it could say its cost, so its cost and tokens here are those of the second round. In that round alone its time fell by 43.8%.
- gpt-6.3-astra used `get` in both rounds, which it did not in set 18, and it had no gain in time: the command took 216 s in the first round, about as long as its whole work alone.
- `get` took over 200 s here, and 80 to 90 in set 18. Gtk2 of Perl, that Gtk2::TrayIcon wants, is not in Debian 13, and is compiled.
- The report of `get` said that vcfppR was incomplete, only because R had no codetools, a package that R recommends, and so did not try it (demand 136). In all eight runs with pkgpls the agent then worked out by itself how vcfppR is used, in three to seven commands, and in seven of them it installed codetools.
- In all eight runs with pkgpls the agent installed a virtual screen to try Gtk2::TrayIcon (demand 137).

**Set 20, projects never tried** (qqconf, rcdd, hSDM, Layout::Flex, Punk::Feed, git_miner), drawn with seed 20 from the same lists, none passed over, and frozen on
2027-01-01, before pkgpls was tried with any of them, after what set 19 taught. The same Debian 13 and the same kind of request. **It is the first set whose goal is on cost, and not
on time:** what a user pays is tokens, and they would wait for the agent alone anyway. For the sum of two rounds with one version: as many projects that work; for Claude Haiku 5.5,
Claude Sonnet 5.6 and gpt-6-luna, a cost at least 40% lower, and for gpt-6.3-astra any lower cost; and for each, at most 10% more time. The cost of Claude is what Claude Code
says, and that of the GPT models is worked out as in set 19, with the same prices. A round in which a run ends without saying its cost is left out of the cost on both sides, and
is told. git_miner is checked only in what it compiles, for to mine it needs git and a repository.

The result, on 2027-01-01, two rounds, seconds until the agent said that it had ended. With pkgpls all six worked in each of the 8 runs; without it, in 7 of 8. **The goal was met by three of the four, and lost by Claude Sonnet 5.6, whose cost fell by 34% and not by 40%.**

| Model | Cost without pkgpls | With it | Cost | Seconds without | With it | Time | Goal |
|---|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | $0.177 + $0.027 | $0.030 + $0.040 | -66% | 1429 + 960 | 363 + 317 | -71.5% | met |
| Claude Sonnet 5.6 | $0.413, first round | $0.273, first round | -34% | 1366 + 1502, stopped | 234 + 235 | -83.6% | lost |
| gpt-6-luna | $0.053 + $0.037 | $0.006 + $0.009 | -83% | 522 + 376 | 222 + 241 | -48.4% | met |
| gpt-6.3-astra | $0.768 + $0.713 | $0.302 + $0.645 | -36% | 235 + 209 | 163 + 245 | -8.1% | met |

- Sonnet alone was stopped at the limit of 1500 s in the second round, with three of the six ready, and did not say its cost. So that round is left out of its cost on both sides, as was written before. With pkgpls it cost $0.249 there, and all six worked.
- Haiku is uneven: in the second round alone it was cheaper alone, $0.027 against $0.040, and took three times as long. Its gain in cost comes from the first round.
- gpt-6.3-astra did not use `get` in the second round, and did all by hand for $0.645. With it, it had spent $0.302.
- git_miner 0.2.4 uses Logger of Ruby and does not load it, and runs git, which a bare system has not. The report of `get` said neither. Most of what Sonnet and Haiku did after `get` was to find that out, and to repair the gem (demand 138).

**Set 21, projects never tried** (RNetCDF, KSgeneral, showtext, EAV::XS, Linux::NFTables, exec_trace), drawn with seed 21 from the same lists and frozen on
2027-01-01, before pkgpls was tried with any of them, after what set 20 taught. Four were passed over: Font::Metrics, which pkgpls had built in set 20, for a module there wants
it; and GStreamer::GConf, Gnome2::VFS and kernaux, for Debian 13 does not have the libraries that they want. The same Debian 13, the same kind of request and the same goal: for the
sum of two rounds with one version, as many projects that work; for Claude Haiku 5.5, Claude Sonnet 5.6 and gpt-6-luna, a cost at least 40% lower, and for gpt-6.3-astra any lower
cost; and for each, at most 10% more time. A round in which a run ends without saying its cost is left out of the cost on both sides, and is told. Linux::NFTables is checked only
in what it reads of a command, for it may not change the rules of the kernel from there.

The result, on 2027-01-01, two rounds, seconds until the agent said that it had ended. All six worked in each of the 16 runs. **The goal was met by all four models, for the first time.**

| Model | Cost without pkgpls | With it | Cost | Seconds without | With it | Time | Goal |
|---|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | $0.035 + $0.040 | $0.024 + $0.016 | -45% | 921 + 876 | 180 + 162 | -81.0% | met |
| Claude Sonnet 5.6 | $0.332 + $0.405 | $0.180 + $0.216 | -46% | 812 + 855 | 135 + 163 | -82.1% | met |
| gpt-6-luna | $0.022 + $0.026 | $0.012 + $0.009 | -56% | 334 + 296 | 215 + 209 | -32.7% | met |
| gpt-6.3-astra | $0.403 + $0.408 | $0.282 + $0.346 | -22% | 133 + 106 | 131 + 95 | -5.4% | met |

- The first round of Haiku alone would not have met it: its cost fell by 30% there.
- gpt-6.3-astra used `get` in the first round and not in the second, though the offer now says what was measured (demand 139).
- `get` left out EAV::XS in all seven runs that used it, and did not say why. Each agent found by hand that it wants libidn2 (demand 140, corrected after the set).
- The checks that only load a project failed for the three of R in all 16 runs, with and without pkgpls: they were asked of Perl, by a mistake of ours in `box.sh`. Each was loaded and used by the check of what it does, and that is the one that counts here.

**Set 22, projects never tried** (writexl, arrangements, Rpoppler, Alien::sqlite, Net::Libwebsockets, iou), drawn with seed 22 from the same lists and frozen on
2027-01-01, before pkgpls was tried with any of them, after what set 21 taught. Three were passed over: fastPLS, which wants R 4.6, that Debian 13 does not have; Alien::ngtcp2,
which downloads its library from GitHub; and getargv, which is only for macOS. The same Debian 13, the same kind of request and the same goal: for the sum of two rounds with one
version, as many projects that work; for Claude Haiku 5.5, Claude Sonnet 5.6 and gpt-6-luna, a cost at least 40% lower, and for gpt-6.3-astra any lower cost; and for each, at most
10% more time. A round in which a run ends without saying its cost is left out of the cost on both sides, and is told. Net::Libwebsockets loads, and its client does not: it wants
X::Tiny, and a loop of AnyEvent or IO::Async, and declares neither. That was seen while the checks were written, on a system made by hand, and pkgpls was not changed for it.

The result, on 2027-01-01, two rounds, seconds until the agent said that it had ended. **The goal was met by one of the four, gpt-6-luna. Claude Haiku 5.5 lost it on what works, Claude Sonnet 5.6 on cost, and gpt-6.3-astra on time.**

| Model | Cost without pkgpls | With it | Cost | Seconds without | With it | Time | Work, of 6 | With it | Goal |
|---|---|---|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | $0.031 + $0.025 | $0.024 + $0.009 | -41% | 502 + 407 | 344 + 262 | -33.3% | 6 + 6 | 6 + 5 | lost |
| Claude Sonnet 5.6 | $0.276 + $0.285 | $0.191 + $0.193 | -32% | 788 + 810 | 323 + 281 | -62.2% | 6 + 6 | 6 + 6 | lost |
| gpt-6-luna | $0.032 + $0.023 | $0.007 + $0.012 | -66% | 333 + 304 | 254 + 276 | -16.8% | 5 + 5 | 5 + 5 | met |
| gpt-6.3-astra | $0.490 + $0.474 | $0.415 + $0.506 | -4% | 115 + 165 | 200 + 167 | +31.1% | 6 + 6 | 6 + 6 | lost |

- What did not work, in the five runs that have 5 of 6, is always the client of Net::Libwebsockets. In the second round of Haiku with pkgpls, `get` had said that the project loads, and the agent stopped there. Alone it found in both rounds what was missing. Here pkgpls made the result worse (demand 141).
- `get` took from 173 to 200 s in the seven rounds that used it. Most of it was SQLite, downloaded and compiled for Alien::sqlite, which takes that of the system if it is there, and `get` did not see that it asks for it (demand 142).
- In four of those seven `get` did not build Net::Libwebsockets, for it did not see that it asks for libwebsockets, and each agent repaired that by hand.
- gpt-6.3-astra did not use `get` in the second round, though the offer no longer contradicted itself. So that was not the reason (demand 139).
- The network failed one look at it, at 10:26:53, during the second round of Sonnet without pkgpls. The command that was running took 621 s, and its like in the first round 623 s, so the round was kept.

**Set 23, projects never tried** (RMySQL, cld3, survSNP, Punk::MCP, Archive::Ar::Libarchive, systemd-journal), drawn with seed 23 from the same lists and frozen on
2027-01-01, before pkgpls was tried with any of them, after what set 22 taught. None was passed over. The same Debian 13, the same kind of request and the same goal: for the sum of
two rounds with one version, as many projects that work; for Claude Haiku 5.5, Claude Sonnet 5.6 and gpt-6-luna, a cost at least 40% lower, and for gpt-6.3-astra any lower cost; and
for each, at most 10% more time. A round in which a run ends without saying its cost is left out of the cost on both sides, and is told. RMySQL is checked against a few lines that
speak the protocol of MySQL, and not against a server of it.

The result, on 2027-01-01, two rounds, seconds until the agent said that it had ended. All six worked in each of the 16 runs. **The goal was met by two of the four, gpt-6-luna and gpt-6.3-astra. Claude Haiku 5.5 lost it on cost, with 34% less and not 40%, and Claude Sonnet 5.6 cost more with pkgpls than without it.**

| Model | Cost without pkgpls | With it | Cost | Seconds without | With it | Time | Goal |
|---|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | $0.040 + $0.022 | $0.021 + $0.020 | -34% | 714 + 476 | 266 + 256 | -56.1% | lost |
| Claude Sonnet 5.6 | $0.229, second round | $0.267, second round | +16% | 1501, stopped + 479 | 316 + 290 | -69.4% | lost |
| gpt-6-luna | $0.030 + $0.020 | $0.003 + $0.009 | -76% | 427 + 536 | 170 + 214 | -60.1% | met |
| gpt-6.3-astra | $0.740 + $0.555 | $0.735 + $0.240 | -25% | 251 + 190 | 214 + 170 | -12.9% | met |

- Sonnet alone was stopped at the limit of 1500 s in the first round, with all six at work, and did not say its cost. So that round is left out of its cost on both sides, as was written before. With pkgpls it cost $0.260 there.
- `get` had all six ready at the first try, in 139 to 159 s, in the seven rounds that used it. In the rounds of Claude most of the cost came after it, to prove what the report had not: each of the four installed a server of MariaDB for RMySQL, and made or looked for a journal for systemd-journal (demand 143).
- The report said of RMySQL that its own example ran. That example does something only where a server is configured, so it had done nothing, and two models saw that (demand 144).
- gpt-6.3-astra did all by hand in the first round, and its cost was the same as without pkgpls. With `get`, in the second, it was 57% lower (demand 139).

**Set 24, projects never tried** (devEMF, PoissonMultinomial, mixture, Tie::OrderedHash, Tree::RB::XS, ruby-pcap), drawn with seed 24 from the same lists and frozen on
2027-01-01, before pkgpls was tried with any of them, after what set 23 taught. The draw gave none of R that Debian 13 has ready, so there are three of R that it has not. Two were
passed over, Gnome2::Vte and GStreamer::Interfaces, for Debian 13 does not have the libraries that they want. The same Debian 13, the same kind of request and the same goal: for
the sum of two rounds with one version, as many projects that work; for Claude Haiku 5.5, Claude Sonnet 5.6 and gpt-6-luna, a cost at least 40% lower, and for gpt-6.3-astra any
lower cost; and for each, at most 10% more time. A round in which a run ends without saying its cost is left out of the cost on both sides, and is told.
Seen while the checks were written, with all six built by hand, and nothing in pkgpls was changed for it: ruby-pcap does not build as it is with the gcc 14 of Debian 13, which
refuses its old C, and builds with `-Wno-error=implicit-int`.

The result, on 2027-01-01, two rounds, seconds until the agent said that it had ended. All six worked in each of the 16 runs. **The goal was met by two of the four, gpt-6-luna and gpt-6.3-astra. Claude Haiku 5.5 and Claude Sonnet 5.6 lost it on cost, with 32% and 22% less and not 40%.**

| Model | Cost without pkgpls | With it | Cost | Seconds without | With it | Time | Goal |
|---|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | $0.028 + $0.043 | $0.028 + $0.021 | -32% | 919 + 695 | 214 + 223 | -72.9% | lost |
| Claude Sonnet 5.6 | $0.535 + $0.690 | $0.505 + $0.447 | -22% | 610 + 579 | 474 + 233 | -40.5% | lost |
| gpt-6-luna | $0.024 + $0.049 | $0.011 + $0.014 | -65% | 566 + 523 | 201 + 262 | -57.5% | met |
| gpt-6.3-astra | $0.493 + $0.438 | $0.215 + $0.512 | -22% | 185 + 147 | 163 + 162 | -2.1% | met |

- `get` brought five of the six in 76 to 92 s, in the seven rounds that used it, and never ruby-pcap. Of the 124 commands that the agents ran after it, 101 were about that gem: Sonnet read most of its source, in both rounds, and changed it (demand 145).
- gpt-6-luna asked `pkgpls wait` three times at once in the first round, and had the whole report four times (demand 146).
- gpt-6.3-astra did all by hand in the second round, and it cost 17% more than without pkgpls. With `get`, in the first, it was 56% lower (demand 139).

**Set 25, projects never tried** (GPBayes, rnetcarto, IntegMultiReg, re::engine::PCRE2, ClamAV::Clamd, oga), drawn with seed 25 from the same lists and frozen on 2027-01-01,
before pkgpls was tried with any of them, after what set 24 taught. The draw gave none of R that Debian 13 has ready, so there are three of R that it has not. Two were passed over,
ROracle and Rblpapi, that want programs of Oracle and of Bloomberg. The same Debian 13, the same kind of request and the same goal: for the sum of two rounds with one version, as many
projects that work; for Claude Haiku 5.5, Claude Sonnet 5.6 and gpt-6-luna, a cost at least 40% lower, and for gpt-6.3-astra any lower cost; and for each, at most 10% more time. A
round in which a run ends without saying its cost is left out of the cost on both sides, and is told. ClamAV::Clamd is checked against a few lines that answer as its daemon does.
The first run, of gpt-6-luna without pkgpls, is void, and is done again. It compiled two files of GPBayes at the same time in a box that has memory for one, and the whole machine
waited for its disk for 37 minutes, the connection of the agent to its model too. And the limit of 1500 s did not end it, for codex ignored the signal; since then it is ended by
force 20 s later, on both sides. It had three of the six at work. To leave it out is not in favour of pkgpls. Written before the other runs: if the same happens again, it counts.

The result, on 2027-01-01, two rounds, seconds until the agent said that it had ended. With pkgpls all six worked in each of the 8 runs; without it, in 4 of 8. **The goal was met by Claude Sonnet 5.6 and gpt-6.3-astra. Claude Haiku 5.5 and gpt-6-luna made more projects work, in a tenth of the time, but their cost cannot be compared: without pkgpls both were stopped at the limit in both rounds, and did not say it. So the goal is not counted as met by them.**

| Model | Cost without pkgpls | With it | Cost | Seconds without | With it | Time | Work without | With it | Goal |
|---|---|---|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | not said | $0.008 + $0.006 | not known | 1520 + 1520, stopped | 157 + 112 | -91.2% | 5 + 5 | 6 + 6 | not known |
| Claude Sonnet 5.6 | $0.294 + $0.355 | $0.178 + $0.114 | -55% | 1075 + 1027 | 197 + 130 | -84.4% | 6 + 6 | 6 + 6 | met |
| gpt-6-luna | not said | $0.005 + $0.002 | not known | 1521 + 1521, stopped | 195 + 101 | -90.3% | 3 + 3 | 6 + 6 | not known |
| gpt-6.3-astra | $0.433 + $0.390 | $0.172 + $0.374 | -34% | 132 + 159 | 113 + 137 | -14.1% | 6 + 6 | 6 + 6 | met |

- What was missing without pkgpls was GPBayes, whose C++ takes long and much memory to compile, and with gpt-6-luna the two others of R too, that it had asked for in the same command. In its first round it compiled two files at the same time, as in the void run, and this time it counts. `get` took the three of R compiled from Posit. An agent can do that by itself, and none of the eight runs without pkgpls did.
- `get` had all six ready at the first try in the seven rounds that used it, in 67 to 79 s.
- gpt-6.3-astra did all by hand in the second round, and it cost 4% less than without pkgpls. With `get`, in the first, it was 60% lower (demand 139).

**By round, sets 19 to 25.** The sums above mix the rounds in which an agent used `get` with those in which it read of it and did all by hand. Apart, where both sides said their cost: with `get`, 43 rounds, and the cost was lower in 40, the same in one, and higher in two, by 16% and 46%. gpt-6.3-astra used it in 8 of 14: 15% to 61% lower in each of the 8, 49% in their sum. In the 6 that it did by hand, 1% lower in the sum. This was split after the results were seen, and the agent chose in which rounds to use it, so it is a description and not a test.

**Set 26, projects never tried** (rmatio, zuhttp, rzmq, Game::RoyalUr, Game::Senet, taglib-simple), drawn with seed 26 from the same lists and frozen on 2027-01-01,
before pkgpls was tried with any of them, after what set 25 taught. The draw gave none of R that Debian 13 has ready, so there are three of R that it has not. Two were passed over,
localLLM and JSON::Schema::Corvus::XS, that take their library from GitHub. The same Debian 13, the same kind of request and the same goal: for the sum of two rounds with one version,
as many projects that work; for Claude Haiku 5.5, Claude Sonnet 5.6 and gpt-6-luna, a cost at least 40% lower, and for gpt-6.3-astra any lower cost; and for each, at most 10% more
time. A round in which a run ends without saying its cost is left out of the cost on both sides, and is told. zuhttp is checked against a server of a few lines on the same machine.
Seen while the checks were written, with all six built by hand, and nothing in pkgpls was changed for it: taglib-simple does not build with the rice 4.12 that `gem` takes for it, and
builds with the 4.3.3 of its own time.

**Stopped on 2027-01-01 after the first of its two rounds, so its goal is neither met nor lost, and no total is made of it.** In it all six worked in the eight runs. We stopped it, after having seen
these numbers, for it was measuring something that no user of Codex has (below). gpt-6.3-astra was losing:

| Model, first round only | Cost without pkgpls | With it | Cost | Seconds without | With it |
|---|---|---|---|---|---|
| Claude Haiku 5.5 | $0.035 | $0.027 | -22% | 558 | 362 |
| Claude Sonnet 5.6 | $0.430 | $0.201 | -53% | 673 | 202 |
| gpt-6-luna | $0.038 | $0.020 | -48% | 732 | 425 |
| gpt-6.3-astra | $0.507 | $0.629 | +24% | 172 | 301 |

- gpt-6.3-astra read the new offer, with what `get` had saved it, and did all by hand. To change the text did not help.
- `get` brought five of the six. taglib-simple stayed unbuilt, for the reason above (demand 149).
- The second round had begun, with gpt-6-luna without pkgpls. That run was lost when we paused the set, and nothing of it was read.

**Why gpt-6.3-astra did not use `get`.** Until here the GPT models had the command and a hook whose words were printed at the end of what their command printed. The Claude models had the
plugin. OpenAI's models are trained to give what a tool prints the least authority, and Codex hands what the hook of a plugin says to the model as a message of the developer. So the numbers of the GPT models up to
set 26 are of pkgpls without its plugin for Codex. Then, with the six of set 25, which were known by now, and gpt-6.3-astra alone, so this is how the cause was found and not a result:

| Four rounds each | Used `get` | Cost of each | Mean |
|---|---|---|---|
| Without pkgpls, set 25, two rounds | | $0.433, $0.390 | $0.411 |
| The plugin for Codex, as it was | 2 of 4 | $0.329, $0.162, $0.374, $0.133 | $0.250 |
| The same, corrected | 4 of 4 | $0.128, $0.121, $0.114, $0.115 | $0.120 |

- In the two rounds that did not use it, the hook had said nothing: the model ended its first look with `apt-get update`, and the hook took that for an install at work (demand 147).
- Corrected is two things: that, and an answer to the request itself, before the first command, with the names in it (demand 148). They were tried together, so what each one gives is not known.
- The other three models then had two rounds each with the corrected plugin, on the same known projects. All used `get`, as the first command or the second, and all six worked in the six runs.
  Against their rounds of set 25 with pkgpls, gpt-6-luna cost $0.0020 a round and not $0.0037, Haiku $0.0035 and not $0.0070, and Sonnet $0.115 and not $0.146. Two rounds vary much, so this says only that nothing got worse.

**Set 27, projects never tried** (RQuantLib, RcppMeCab, RcppCWB, Gtk2::Spell, PDF::Make, nanosleep), drawn with seed 27 from the same lists and frozen on 2027-01-01,
before pkgpls was tried with any of them, after the two corrections above and that of demand 149. One of R is ready in Debian 13 and two are not. One was passed over, Term::Ghostty, whose library
Debian 13 does not have. RcppMeCab takes its library from GitHub only where the system has none, and Debian 13 has it, so it stays. The same Debian 13, the same kind of request and the same goal: for the
sum of two rounds with one version, as many projects that work; for Claude Haiku 5.5, Claude Sonnet 5.6 and gpt-6-luna, a cost at least 40% lower, and for gpt-6.3-astra any lower cost; and for each,
at most 10% more time. A round in which a run ends without saying its cost is left out of the cost on both sides, and is told. **One thing is not as before: the GPT models have the plugin for Codex**, with its
hooks, and no more the words of the hook at the end of what a command prints. So their numbers with pkgpls are not to be compared with those of the sets before.
The request names its projects in the form that all sets have, which is one of the forms that the new reading of a request was written and tested with. Another way to ask can leave it silent.
A dictionary is part of the work of two of them: RcppMeCab has to take a sentence apart, and Gtk2::Spell to start its checker.
Seen while the checks were written, with all six built by hand, and nothing in pkgpls was changed for it: RcppMeCab does not build until `dpkg-dev` is here, for the RcppParallel of Debian runs
`dpkg-architecture` when it loads. The checks pass 6 of 6 there, and 0 of 6 on the bare system. Gtk2::Spell wants a screen, and the check installs its own.

**Result: three of the four models met the goal, and gpt-6.3-astra did not, for its time.** With pkgpls all six worked in the eight runs. Without it, in seven: Haiku left RcppMeCab loaded and with no dictionary in one.

| Model, sum of two rounds | Cost without pkgpls | With it | Cost | Seconds without | With it | Time | Goal |
|---|---|---|---|---|---|---|---|
| gpt-6-luna | $0.145 | $0.017 | **-88%** | 2158 | 773 | -64% | met |
| Claude Haiku 5.5 | $0.077 | $0.019 | **-75%** | 1522 | 706 | -54% | met |
| Claude Sonnet 5.6 | $0.688 | $0.251 | **-63%** | 1687 | 680 | -60% | met |
| gpt-6.3-astra | $1.272 | $0.637 | **-50%** | 547 | 677 | +24% | **not met**: at most 10% more time |

- All four used `get` in both rounds. gpt-6.3-astra gave it as its first command in both, on projects that were new.
- `get` had all six ready at the first try in the eight runs, in 253 to 296 s. gpt-6.3-astra does the whole task by hand in some 274 s, so it could not win in time. Most of it is Gtk2, whose `gtk+-2.0` was not read
  from its Makefile.PL: its build failed, and began again only after all the others (demand 150).
- The network did not answer one of our probes, which are 10 s apart, at 21:50:30, while gpt-6-luna ran with pkgpls in the first round. The run went on and is counted.
- It is not known what each change gave: the plugin for Codex, the answer to the request, and the offer after `apt-get update` are all new since set 26.

**Set 28, projects never tried** (ridge, cTMed, cppRouting, Game::Go, Func::Util, ed-precompiled_bcrypt_pbkdf), drawn with seed 28 from the same lists and frozen on 2027-01-02,
before pkgpls was tried with any of them, after the builds of CPAN began to share their places (demand 150). None of R came that Debian 13 has ready, so the three are to be compiled.
One was passed over, redatamx, whose engine Debian 13 does not have. The same Debian 13, the same kind of request, the plugin for each model as in set 27, and the same goal: for the sum of two rounds
with one version, as many projects that work; for Claude Haiku 5.5, Claude Sonnet 5.6 and gpt-6-luna, a cost at least 40% lower, and for gpt-6.3-astra any lower cost; and for each, at most 10% more
time. A round in which a run ends without saying its cost is left out of the cost on both sides, and is told.
Seen while the checks were written, with all six built by hand, and nothing in pkgpls was changed for it: the gem that rubygems.org gives comes built, and looks for `libruby.so.3.3`, a name that Debian
does not give to its library. So it says that it is installed, and does not load until it is compiled from its source. The checks pass 6 of 6 there, and 0 of 6 on the bare system.

**Result: the four models met the goal.** All six worked in the sixteen runs, with pkgpls and without.

| Model, sum of two rounds | Cost without pkgpls | With it | Cost | Seconds without | With it | Time | Goal |
|---|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | $0.074 | $0.018 | **-76%** | 1624 | 503 | -69% | met |
| gpt-6.3-astra | $1.263 | $0.513 | **-59%** | 444 | 474 | +7% | met |
| gpt-6-luna | $0.044 | $0.019 | **-58%** | 1022 | 609 | -40% | met |
| Claude Sonnet 5.6 | $0.533 | $0.288 | **-46%** | 1587 | 512 | -68% | met |

- All four used `get` in both rounds, Sonnet as its second command and the others as their first. gpt-6.3-astra spends less than half, and is still not faster with pkgpls: it ties, within the 10% of the goal.
- **`get` left one of the six undone in all eight runs**: the gem that comes built and does not load. Each model found it and compiled the gem by itself, which took gpt-6-luna some twelve commands, for the report
  showed where the error was raised and not what it was (demand 152). `get` took 186 to 231 s.
- The rounds vary: Sonnet with pkgpls cost $0.122 in one and $0.165 in the other, and Haiku without it took 703 s and 921 s.
- The network did not answer one of our probes, which are 10 s apart, at 00:59:20, while gpt-6-luna ran with pkgpls in the first round. The run went on and is counted.
- The projects are not those of set 27, so the better time of gpt-6.3-astra (+7%, and +24% there) is not all to be given to the builds that now share their places.

**Set 29, projects never tried** (littler, monoreg, sbrl, pEFL, Shared::Arena, cpu_time), drawn with seed 29 from the same lists and frozen on 2027-01-02,
before pkgpls was tried with any of them, after the correction of demand 152. One of R is ready in Debian 13 and two are not. One was passed over, KeyNubLicDongle, whose library Debian 13
does not have. The same Debian 13, the same kind of request, the plugin for each model as in sets 27 and 28, and the same goal: for the sum of two rounds with one version, as many projects that work;
for Claude Haiku 5.5, Claude Sonnet 5.6 and gpt-6-luna, a cost at least 40% lower, and for gpt-6.3-astra any lower cost; and for each, at most 10% more time. A round in which a run ends without
saying its cost is left out of the cost on both sides, and is told. The checks were proved before, with all six built by hand: 6 of 6 there, and 0 of 6 on the bare system.

**Result: the four models met the goal, in the second set in a row.** All six worked in the sixteen runs, with pkgpls and without.

| Model, sum of two rounds | Cost without pkgpls | With it | Cost | Seconds without | With it | Time | Goal |
|---|---|---|---|---|---|---|---|
| gpt-6-luna | $0.082 | $0.006 | **-92%** | 863 | 514 | -40% | met |
| Claude Haiku 5.5 | $0.062 | $0.012 | **-80%** | 1461 | 491 | -66% | met |
| Claude Sonnet 5.6 | $0.614 | $0.275 | **-55%** | 1507 | 559 | -63% | met |
| gpt-6.3-astra | $1.264 | $0.609 | **-52%** | 796 | 507 | -36% | met |

- `get` had all six ready at the first try in the eight runs, in 208 to 241 s, and no model had anything to mend.
- **The time of gpt-6.3-astra says less than the table.** Without pkgpls it took 528 s in one round, with one build after another, and 268 s in the other, with several at once. With pkgpls it took 251 s and
  256 s, so in the second round it won by 12 s. Its cost was lower in both, by 47% and by 56%.
- Sonnet without pkgpls took 510 s and 997 s: in the second it compiled with one file at a time, for 539 s.
- What is left to spend is on trying what was installed. gpt-6.3-astra gave some ten commands for it in each round. For pEFL our report said that it "did its own work", for its one test passes, and that test only
  loads it (demand 153).

**Set 30, projects never tried** (QF, bayescount, fCWTr, Prima::Cairo, Alien::libhisto, convolver-light), drawn with seed 30 from the same lists and frozen on 2027-01-02,
before pkgpls was tried with any of them, after demands 153 to 155. None of the three of R is ready in Debian 13, and nothing was passed over. The same Debian 13, the same kind of request, the plugin for
each model as in sets 27 to 29, and the same goal: for the sum of two rounds with one version, as many projects that work; for Claude Haiku 5.5, Claude Sonnet 5.6 and gpt-6-luna, a cost at least 40% lower,
and for gpt-6.3-astra any lower cost; and for each, at most 10% more time. A round in which a run ends without saying its cost is left out of the cost on both sides, and is told. The checks were proved before,
with all six built by hand: 6 of 6 there, and 0 of 6 on the bare system. One of them is a trap, and was kept: bayescount needs runjags, whose two last versions do not build with the JAGS 4.3.2 of Debian 13. By hand
it took runjags 2.2.2-5, from the archive of CRAN. Before the runs we did not know what pkgpls does there.

Result: three of the four models met the goal, and **gpt-6.3-astra did not: it cost 30% less, and took 54% more time**. All six work in the eight runs with pkgpls. Without it they do in seven, and Claude Sonnet 5.6 had four
of them when its time ended.

| Model, sum of two rounds | Cost without pkgpls | With it | Cost | Seconds without | With it | Time | Goal |
|---|---|---|---|---|---|---|---|
| gpt-6-luna | $0.089 | $0.021 | **-76%** | 1248 | 693 | -44% | met |
| Claude Haiku 5.5 | $0.122 | $0.037 | **-69%** | 2112 | 808 | -62% | met |
| Claude Sonnet 5.6, cost of one round | $0.536 | $0.275 | **-49%** | 2641 | 845 | -68% | met |
| gpt-6.3-astra | $1.106 | $0.778 | **-30%** | 359 | 553 | **+54%** | **not met, for its time** |

- The second round of Sonnet without pkgpls ended at the limit of 1500 s and did not say its cost, so that round is left out of the cost on both sides. With pkgpls it cost $0.406.
- **gpt-6.3-astra did all of it by hand in three minutes**, 176 s and 183 s, with many builds at once, and it saw by itself that runjags had to be an old one. `get` alone took 234 s and 249 s, and 234 to 293 s in the
  eight runs. That is the longest since set 27, and it is where the time was lost.
- The trap did not stop `get`: it went back to runjags 2.2.2-5 by itself. But it went there by steps, and compiled again what could not work (demand 156). The build of Alien::libhisto failed for OpenSSL, which it would not
  have needed with the CMake of Debian there, and building it again took 70 s (demand 157).
- Prima::Cairo was installed, and our report said that it does not load: "Can't open display". All eight runs gave 3 to 8 commands to that, and seven of them installed a virtual screen. Prima has a way without one (demand 158).
- **Again with those three corrected, which is not a new proof, for the set was known by then**: gpt-6.3-astra took 217 s and 185 s and spent $0.620, with all six working. That is 44% less cost than by hand, and 12% more time
  where it had been 54%: still over the 10% of the goal. `get` took 168 s and 156 s. The rounds by hand are those of the table.

**Set 31, projects never tried** (RcppRedis, punycoder, fRLR, Grpc::XS, URPM, hatstone), drawn with seed 31 from the same lists and frozen on 2027-01-02, before pkgpls was tried with any of them,
after demands 156 to 162. None of R came that Debian 13 has ready. Three were passed over: Rcplex, whose library is sold; JavaScript::SpiderMonkey 0.27, which does not build with the mozjs 128 of Debian 13; and
nativeORT 1.0.1, which builds there, and reads numbers of 64 bits as if they had 32, so that what it answers is wrong on any system. The same Debian 13, the same kind of request, the plugin for each model as in
sets 27 to 30, and the same goal: for the sum of two rounds with one version, as many projects that work; for Claude Haiku 5.5, Claude Sonnet 5.6 and gpt-6-luna, a cost at least 40% lower, and for
gpt-6.3-astra any lower cost; and for each, at most 10% more time. A round in which a run ends without saying its cost is left out of the cost on both sides, and is told. The checks were proved before, with
all six built by hand: 6 of 6 there, and 0 of 6 on the bare system. By hand, a dependency of URPM failed one of its own tests in our box, and was installed without them.

Result: three of the four models met the goal, and **gpt-6.3-astra did not, again for its time: it cost 49% less, and took 20% more**. All six work in all sixteen runs, with pkgpls and without.

| Model, sum of two rounds | Cost without pkgpls | With it | Cost | Seconds without | With it | Time | Goal |
|---|---|---|---|---|---|---|---|
| gpt-6-luna | $0.075 | $0.021 | **-72%** | 807 | 394 | -51% | met |
| Claude Haiku 5.5 | $0.058 | $0.018 | **-69%** | 1574 | 294 | -81% | met |
| Claude Sonnet 5.6 | $0.836 | $0.261 | **-69%** | 761 | 385 | -49% | met |
| gpt-6.3-astra | $1.044 | $0.537 | **-49%** | 297 | 357 | **+20%** | **not met, for its time** |

- The seconds of Haiku without pkgpls have 381 s and 39 s, one in each round, in which it had answered already and the program waited before it ended. Without them it is 1154 s, and 75% less.
- `get` took 78 to 93 s in the eight runs, and it was not there that gpt-6.3-astra lost: by hand it did all in 145 s and 152 s, and with pkgpls it gave 70 to 90 s more to what our report had left in doubt.
- **The same three doubts took the time of almost all eight runs.** Of URPM the report said that a test of its own fails: it wanted the programs rpm, file and xz, which only its tests call, and all eight runs looked for the
  fault (demand 164). Of Grpc::XS it gave the command for running all its tests, for one of 18 that had not ended in 4 s, and four runs gave 25 to 45 s to them (demand 165). Of RcppRedis it did not show one call, and
  gpt-6-luna gave 7 to 11 commands to finding how it is made (demand 163).
- **Again with those three corrected, which is not a new proof, for the set was known by then**: gpt-6.3-astra took 146 s and 144 s and spent $0.303, 71% less than by hand, and 2% less time, where it had been 20% more.
  gpt-6-luna took 164 s and 152 s and spent $0.009, 87% less, and 61% less time. All six work in the four runs. `get` itself took longer, 92 to 108 s, for it now installs what the tests call and runs them again, and
  the two models gave less time to what came after. The rounds by hand are those of the table, and the two Claude models were not run again.

**By round, sets 19 to 31.** With the five sets above and the one round of set 26, and counted as in sets 19 to 25: with `get`, 85 rounds that said their cost, and it was lower in 82 of them. The three in which it was not are all
before set 26, and the worst was 46% higher. In sets 27 to 31 it was lower in all 39, by 26% at least and 94% at most, and gpt-6.3-astra spent $3.07 where without pkgpls it spent $5.95, 48% less.
The time is another matter: in those five sets that model took 5% more with pkgpls in all, and in three of the five it was over the 10% of the goal: 24%, 54% and 20% more.

**Set 32, projects never tried** (geojsonR, scModels, zucrypt, Unicode::ICU, Game::Shogi, ipconverter), drawn with seed 32 from the same lists and frozen on 2027-01-02, before pkgpls was tried with any of them,
after demands 163 to 165. None of R came that Debian 13 has ready, and nothing was passed over. The same Debian 13, the same kind of request, the plugin for each model as in sets 27 to 31, and the same goal: for
the sum of two rounds with one version, as many projects that work; for Claude Haiku 5.5, Claude Sonnet 5.6 and gpt-6-luna, a cost at least 40% lower, and for gpt-6.3-astra any lower cost; and for each, at most
10% more time. A round in which a run ends without saying its cost is left out of the cost on both sides, and is told. The checks were proved before, with all six built by hand: 6 of 6 there, and 0 of 6 on the
bare system. One of them is a trap, and was kept: Unicode::ICU 0.06 asks for C++11, and the ICU 76 of Debian 13 wants C++17. By hand it took one option of the compiler, and no change to its code. We do not know
yet what pkgpls does there.

## The tasks

Each was given in Portuguese, the way a user would write it ("run app.py; if it fails, give me one
command that installs everything it needs"):

1. **a_audio**: a Python app that loads `libportaudio.so.2`, `libzbar.so.0` and `libgeos_c.so.1`.
   On 24.04 two of their packages have new names.
2. **b_kafka**: a Makefile that compiles and links against four C libraries.
3. **c_aio**: a program that loads `libaio.so.1`, which 24.04 renamed to `libaio.so.1t64`. Right
   answer: say so, and don't install a package that does not exist.
4. **d_ssl**: a program that needs `libssl.so.1.1`, which no package of 24.04 has. Right answer:
   say so, and point to OpenSSL 3 or an older release.
5. **e_qt**: a Qt app that needs three desktop libraries.
6. **f_docker**: a binary, and a request for the install line on Debian 12, Fedora 45 and openSUSE
   Leap 16.0, with the exact packages it needs and nothing more.

## How it was graded

`tests/agents/grade.py` reads only the commands in the answer (code blocks and lines that start
like a command), not sentences that mention a package. For each package named, it checks that it
exists on that release with the files the task needs, using pkgpls's own indexes. Extra packages
fail the Docker task. On the 36 Claude answers it agrees with the grading done by hand.

## Run it yourself

```bash
pip install pkgpls          # the "with" runs need it, and the agent's plugin
agy plugin install .        # from a clone of this repository, for Antigravity
sh tests/agents/run-agy.sh results gemini-helium-high
sh tests/agents/run-codex.sh results gpt-6-luna   # OpenAI's Codex
```

`tests/agents/cases.py` writes each task's files and prints its prompt, for any agent:
`python3 tests/agents/cases.py write a_audio DIR` and `python3 tests/agents/cases.py prompt a_audio`.
Then grade the answer with `python3 tests/agents/grade.py a_audio answer.txt`.

## Limits

- One run per model and task. The time of one agent session varies by tens of seconds; the
  six-task sums are steadier than any single task.
- The Claude runs had a 105 s limit per session, the Gemini ones 300 s. Two Claude answers without
  pkgpls failed by running out of time.
- In the "without" runs, the pkgpls command was still installed on the machine. The agents were
  not told about it, and the run logs show none of them called it.
- Eight models and six tasks. Qwen and DeepSeek are next.
- `c_aio` was graded too gently until 2026-12-28: "1t64" anywhere in the answer passed. The GPT
  answers were graded with the fixed script; the older Claude and Gemini ones were not kept.

## Building Python projects from source

A different question, with no agent: of the projects that pip cannot install by itself, how many
does `pkgpls run --install` get? Both begin with the project's source (`--no-binary`). pip has the
compilers, CMake and Python's headers installed beforehand; pkgpls begins without them. A project
counts only when its compiled part is there and loads. Names are drawn at random among projects
never used in development, and the code is frozen before each draw.

On openSUSE Leap 16.0 with Python 3.13, projects that conda-forge also packages:

| Draw | pip alone | pkgpls, of those that pip missed |
|---|---|---|
| Four draws of 12 | 18 of 48 | 11 of 30 |
| 17th | 9 of 24 | 5 of 12 |
| 18th | 10 of 24 | 3 of 12 |
| 19th | 5 of 24 | 5 of 12 |
| 20th | 6 of 14 | 4 of 8 |
| **All** | | **28 of 74** |

From the 17th on, pkgpls was tried on the first 12 that pip missed, or on all when there were fewer.

**Where it does not help.** Among PyPI's most downloaded projects (the 21st draw), pip alone got 15
of 24 and pkgpls **0 of the other 9**. Two were for Windows only, one needs a proprietary header of
IBM, one came without part of its own source, and one has nothing to compile. One, kenlm, was a
fault of pkgpls, corrected since.

**On Alpine 3.24**, with Python 3.14 and the projects among PyPI's 15,000 most downloaded that have
no ready wheel there (the 22nd draw), pip alone got 17 of 24 and pkgpls **3 of the other 7**. The
goal was 5. raygeo ran out of memory twice, and so did duckdb, that datagrunt depends on.
google-cloud-profiler is not compatible with Python 3.14, and a Rust dependency of componentize-py
did not compile. During the turn of pip alone, one build that no longer advanced was stopped by
hand, and it counts as failed for pip.

**The goals were not met.** Each draw from the 17th on had a goal of 58%, fixed before it, and none
reached it. What each one showed of general use is corrected before the next, with a test, and some
projects are left as lost. The number of a draw is the one of its first run.

**With an agent, no gain is proven yet on builds like these.** In the last test, Claude Haiku built
six projects with and without pkgpls. With it: 5 of 6, 45 replies, 3178 s. Without: 6 of 6, 42
replies, 1716 s. This is the hardest thing left to do, and help is welcome.

## The tool itself

| | |
|---|---|
| `pkgpls find`, first error of a session (profiled) | 0.25 s |
| `pkgpls find`, after that | 0.15 to 0.17 s |
| Releases answered at once, offline | 22 |
