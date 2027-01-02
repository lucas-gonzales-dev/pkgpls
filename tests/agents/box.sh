#!/bin/bash
# A bare Linux for an agent to get a project working in, and the record of what it took.
#   box.sh new BOX DISTRO      make it (an image of .local-ci, see tools/local_ci.py)
#   box.sh run BOX COMMAND     run a command as root in it; what it writes to disk stays
#   box.sh serve BOX DESK      run in it the commands left in DESK (see serve-box.sh), all in one system
#   box.sh prompt BOX          the task, to give to any agent
#   box.sh grade BOX           which modules load, and the commands, failures and seconds
#   box.sh copy BOX NEW        another one, with the owners of its files
#   box.sh open BOX            before it is removed: what its other users wrote becomes removable
# With PKGPLS=1 at `new`, the box has the pkgpls command. BOXES says where boxes are kept.
set -u
here=$(cd "$(dirname "$0")" && pwd)
repo=$(dirname "$(dirname "$here")")
action=$1 box=${BOXES:-$repo/.boxes}/$2
# Chosen because their documentation asks for a system library and pkgpls had never been tried on
# them. TASK=known has six it was corrected with, so a good grade there proves little.
if [ "${TASK:-new}" = known ]; then
    projects="psycopg2 python-ldap pycairo dbus-python xmlsec M2Crypto"
    modules="psycopg2 ldap cairo dbus xmlsec M2Crypto"
elif [ "${TASK:-new}" = rare ]; then
    # Drawn at random (seed 20261222) from the 457 Python projects of the map that were never used
    # in development: the first six with a source of at most 3 MB, released since 2023, with C code.
    # They say what pkgpls gives where it has an answer, not on any project.
    projects="openslide-python sdbus pystemd glcontext pyhdf pybigwig"
    modules="openslide sdbus pystemd.systemd1 glcontext.x11 pyhdf.SD pyBigWig"
elif [ "${TASK:-new}" = rare2 ]; then
    # The same draw with seed 20261225, after what TASK=rare taught. Claude Haiku 5.5, openSUSE
    # Leap 16.0. The goal, fixed before the first round: each round with pkgpls costs less than
    # each one without, with at most half the model replies and half the tokens read on average,
    # and no project less. Missed at the second round, with 1722 s against 454: the recipe of a
    # program that shares the name mrpt brought 393 packages.
    projects="spglib mrpt rdiff-backup pyeclib python-libdiscid primecountpy"
    modules="spglib._spglib mrptlib rdiff_backup._librsync pyeclib_c libdiscid
        primecountpy.primecount"
elif [ "${TASK:-new}" = rare3 ]; then
    # The next six of that draw, never built here, after pkgpls learned to read the source first.
    # The same goal, model and system, two rounds on each side, fixed before the first one.
    # Missed at the second round, 1183 s against 895: pkgpls left two of the six to the agent.
    projects="cyvcf2 pynauty py3exiv2 ueberzug pymad blosc"
    modules="cyvcf2 pynauty libexiv2python ueberzug.X mad blosc.blosc_extension"
elif [ "${TASK:-new}" = rare4 ]; then
    # The first six of the draw with seed 20261228, never built here, after pkgpls learned to go on
    # alone (11 of 12 unseen projects built with no agent). The same goal, model and system, two
    # rounds on each side, fixed before the first one.
    # Missed, with a gain that held in both rounds: 930 and 930 s against 1491 and 1534, 11 and 11
    # replies against 17 and 19, 0.61 and 0.61 M tokens read against 1.02 and 1.15 (56%, not half).
    # Both agents with pkgpls also read the output file of their own command, outside the box.
    projects="xxhash libzim duplicity dm-tree apsw pypairix"
    modules="xxhash._xxhash libzim duplicity._librsync tree._tree apsw pypairix"
elif [ "${TASK:-new}" = rare5 ]; then
    # The first six of the draw with seed 20261229, never built here, after the two waits that the
    # fifth test showed were cut. The same goal, model and system, two rounds on each side, fixed
    # before the first one: each round with pkgpls costs less than each one without, and on average
    # at most half of the replies and of the tokens read, with no project lost. The names are of
    # the compiled modules.
    # Lost at the second round, and stopped there: 1130 s against 1145, 27 replies against 34 and
    # 1.80 M tokens read against 2.27. The agent gave its whole script to pkgpls in one `sh -c`,
    # which pkgpls did not read, and then went on without it. ovs needed an older release, and
    # mpi4py-fft an MPI that the system does not look for.
    projects="uvloop fuse-python pyopencl mpi4py-fft thrift ovs"
    modules="uvloop.loop fuseparts._fuse pyopencl._cl mpi4py_fft.fftw.fftw_xfftn"
    modules="$modules thrift.protocol.fastbinary ovs._json"
elif [ "${TASK:-new}" = three ]; then
    # For Claude, GPT and Gemini, on Debian 13. The first four of the draw with seed 20270103, among the
    # projects with no wheel for its Python that were never used here. The goal, fixed before the
    # first run: with pkgpls, every model gets as many projects, for less money and fewer tokens.
    projects="pilk pyedflib imgui redislite"
    modules="pilk._pilk pyedflib._extensions._pyedflib imgui.core redislite"
elif [ "${TASK:-new}" = mixed ]; then
    # For the same agents and system. The first six of the draw with seed 20270105, among the Ruby gems and
    # Perl distributions whose Debian recipe has a library and that nothing here had named, without
    # Image::Magick, which wants the library's own version. The same goal, fixed before the first run.
    projects="Tickit Sereal::Encoder Text::Markdown::Discount FFI::Platypus ruby-magic-static"
    modules="Tickit Sereal::Encoder Text::Markdown::Discount FFI::Platypus magic"
elif [ "${TASK:-new}" = perl ]; then
    # The same agents and system, after pkgpls was corrected with TASK=mixed. The first five of the draw
    # with seed 20270109 among what was left there, without PDL::GSL, which compiles all of PDL first.
    # The same goal, fixed before the first run.
    projects="Graphics::Libplot DBD::Sybase Audio::Scan ZMQ::FFI"
    modules=$projects
elif [ "${TASK:-new}" = wide ]; then
    # The same agents and system, for R, which pkgpls did nothing of its own for yet, and Ruby. Drawn with
    # seed 20270113 among the CRAN packages and gems never named here, of at most 3 MB: the first four of R and the
    # first two gems, without sequel_pg (loads only inside another), google-protobuf (comes compiled) and gio2
    # (brings GTK 4). Frozen before pkgpls was changed for R. The same goal.
    projects="RCurl RcppParallel ncdf4 eaf rdiscount fcgi"
    modules=$projects
elif [ "${TASK:-new}" = any ]; then
    # The same agents and system, and what most people want: that it works, wherever it comes from. Three that
    # Debian 13 has compiled (bigmemory, Imager, Authen::Krb5) and three that it does not have, so that
    # neither way is enough. The first of each kind in the draw with seed 20270117 among those with C code in at
    # most 3 MB, released since 2021 and never named here, without the ones pkgpls was trained with (pbdZMQ and
    # ffi-yajl, whose places went to the next of the draw before and to the next Perl one) and red-arrow, whose
    # library Debian lacks. Frozen before `pkgpls get` was written. The goal: no project lost by any model, and
    # half of the time and half of the input tokens for the three together, in two rounds.
    # First run on 2026-12-29 in a box where each command was a system apart: it did not see the processes of
    # the others, and "the lock is held by process 0" stopped one run without pkgpls at nothing. So those
    # runs prove nothing. It is run again in one system for all commands, with the same pkgpls (6d6f714) and
    # three levels of model for Claude and GPT. The goal, fixed before the first run: each model gets as
    # many projects with pkgpls, in less time and with fewer input tokens.
    projects="bigmemory fftwtools Imager Authen::Krb5 Punk::Queue pf2"
    modules=$projects
elif [ "${TASK:-new}" = six ]; then
    # Drawn on 2026-12-29 with seed 20270129 by the same rule: the first ones that Debian 13 has compiled
    # (Rsymphony, Search::Xapian, Net::Libdnet; the draw had no such gem) and the first of each kind that it does not
    # have (sacRebleu, QR::Code, ds9). Nobody looked at what they need. Frozen before pkgpls was tried with
    # any of them. The goal: each of six models, three of Claude and three of GPT, gets as many projects with
    # pkgpls, in less time and with fewer input tokens. The version under test does not change between runs.
    projects="Rsymphony sacRebleu Search::Xapian Net::Libdnet QR::Code ds9"
    modules=$projects
elif [ "${TASK:-new}" = seven ]; then
    # The same rule and seed 20270207, after what the sixth set taught: s2, Net::Pcap and Graph::Nauty are in
    # Debian 13, nanonext, File::Raw::Hash and geoip2_c are not. Frozen before pkgpls was tried with any of them.
    # The same six models and goal, for the sum of two rounds with the same version.
    projects="s2 nanonext Net::Pcap Graph::Nauty File::Raw::Hash geoip2_c"
    modules=$projects
elif [ "${TASK:-new}" = eight ]; then
    # The same rule and seed 20270309. The draw had only two that Debian 13 has compiled, Sys::Virt and
    # Compress::Raw::Bzip2, so four that it has not: the first of each kind, rgrpc, Enum::Declare and
    # alexandria-zoom, and the next one, kza. Frozen before pkgpls was tried with any of them, and after it built
    # the languages at the same time within the memory of this box. The same six models and goal, for the sum
    # of two rounds with the same version.
    projects="rgrpc kza Sys::Virt Compress::Raw::Bzip2 Enum::Declare alexandria-zoom"
    modules=$projects
elif [ "${TASK:-new}" = nine ]; then
    # The same rule and seed 20270409. Two that Debian 13 has compiled, rsvg and Compress::Snappy, and the first
    # that it has not of each kind, watcher, Game::Brandubh and rbsecp256k1, and the next one, simStateSpace.
    # Gtk2::GladeXML and Gtk2::Html2 came before Brandubh, and Debian has no longer their libraries. After what
    # the eighth set taught: each one is graded for working too (works.sh, tried in a system made by hand), the
    # task says so, and ./box shows what a command says while it runs. Frozen before pkgpls was tried with any
    # of them. The same six models. The goal, for the sum of two rounds with the same version, in each model: as
    # many projects that work, in less time, with fewer input tokens, and at most one command after `get`.
    projects="rsvg watcher simStateSpace Compress::Snappy Game::Brandubh rbsecp256k1"
    modules=$projects
elif [ "${TASK:-new}" = ten ]; then
    # The same rule and seed 20270410. Two that Debian 13 has compiled, git2r and B::Utils (Compress::Raw::Zlib came
    # before it, and Perl has it already), and the first that it has not of each kind, RDieHarder, Markdown::Simple
    # and rcee_packaged_tarball, and the next one, SuperGauss. Graded for working as the ninth set was. Frozen before
    # pkgpls was tried with any of them. The same six models and goal, and for gpt-6.3-astra 30% less time than alone.
    projects="git2r RDieHarder SuperGauss B::Utils Markdown::Simple rcee_packaged_tarball"
    modules=$projects
elif [ "${TASK:-new}" = eleven ]; then
    # The same rule and seed 11. The first that Debian 13 has compiled of R and of Perl, xslt and Text::Hunspell, and the
    # first that it has not of each kind, bigcurve, Punk::OAuth2 and http3, and the next one of R, poisbinom. Three were
    # passed over: Gtk2::SourceView2, whose library left Debian; credo-detector, that needs a camera; and
    # commonmarkercomrak, that builds what is in a branch of another project on that day. The checks were tried on a
    # system made by hand, and all was frozen before pkgpls was tried with any of them. The same six models and goal.
    projects="xslt bigcurve poisbinom Text::Hunspell Punk::OAuth2 http3"
    modules=$projects
elif [ "${TASK:-new}" = twelve ]; then
    # The same rule and seed 12, after three versions that were tried with the eleventh set. Debian 13 has none of the
    # drawn ones compiled, so they are the first two of each kind. Frozen before pkgpls was tried with any of them.
    projects="glpsol jqr Punk::Observe Time::Keeper::Recurrence libdeflate ruby-magic"
    modules=$projects
elif [ "${TASK:-new}" = thirteen ]; then
    # The same rule and seed 13. The first that Debian 13 has compiled of R and of Perl, Rserve and Redis::Fast, and the
    # first that it has not of each kind, spate, File::Raw::Base64 and xmlhash, and the next one of R, gslnls. glut2 was
    # passed over, for its work is to open a window. The checks were tried on a system made by hand, and all was frozen
    # before pkgpls was tried with any of them.
    projects="Rserve spate gslnls Redis::Fast File::Raw::Base64 xmlhash"
    modules=$projects
elif [ "${TASK:-new}" = fourteen ]; then
    # The same rule and seed 14. The first that Debian 13 has compiled of R and of Perl, Rglpk and Git::Raw, and the first
    # that it has not of each kind, otelsdk, PDL::Opt::GLPK and cmetrics, and the next one of R, neojags. Passed over:
    # Gtk2-SourceView, whose work is to open a window; RAppArmor, whose work is of the kernel, that a box does not
    # have for itself; ffmpeg-lemon-info, whose extconf.rb is not valid Ruby; and rcee_precompiled, that comes compiled.
    # The checks were tried on a system made by hand, and all was frozen before pkgpls was tried with any of them.
    projects="Rglpk otelsdk neojags Git::Raw PDL::Opt::GLPK cmetrics"
    modules=$projects
elif [ "${TASK:-new}" = fifteen ]; then
    # The same rule and seed 15. The draw had none of R that Debian 13 has compiled, so the first three of R that it has not,
    # janssonr, image.CannyEdges and r2sbml; the first of Perl that it has, Compress::Raw::Lzma, and the first of Perl and of
    # Ruby that it has not, POSIX::RT::Spawn and rroonga. Passed over: framegrabber, that needs a camera, and
    # mysql2-replication, that needs a server of MySQL. The request is that of a user: it does not say where from, so
    # each side can take what is compiled. The checks were tried on a system made by hand, and all was frozen before
    # pkgpls was tried with any of them.
    projects="janssonr image.CannyEdges r2sbml Compress::Raw::Lzma POSIX::RT::Spawn rroonga"
    modules=$projects
elif [ "${TASK:-new}" = sixteen ]; then
    # The same rule and seed 16, from longer lists, for those of before had two of R and one gem left that were never named
    # here: a thousand packages of R and not 330, and also the gems that use rake-compiler. The first of R that Debian 13 has
    # compiled, RcppGSL; the first two of R that it has not, sysfonts and cmtkr; of Perl, of which it has none, the first
    # two, Net::WebSocket::EVx and Time::Keeper::Zone; and the first of Ruby that it has not, rb-libsvm. Passed over:
    # resolveR, which does its work with a library that is not in it and is downloaded later. The request is that of a
    # user, as in the fifteenth. The checks were tried on a system made by hand, and all was frozen before pkgpls was
    # tried with any of them.
    projects="RcppGSL sysfonts cmtkr Net::WebSocket::EVx Time::Keeper::Zone rb-libsvm"
    modules=$projects
elif [ "${TASK:-new}" = seventeen ]; then
    # The same rule and the same lists, with seed 17. The first of R that Debian 13 has compiled, RProtoBuf; the first two
    # of R that it has not, RcppBigIntAlgos and chebpol; of Perl, of which it has none, the first two, Net::LibAsyncNS and
    # Time::Keeper::Business; and the first of Ruby that it has not, HDLRuby. Passed over: Rhpc, that came before the two
    # of R. Its releases since 0.26 ask for R 4.6 and Debian 13 has 4.5, and the last before them, 0.21, does not compile
    # with 4.5. The request is that of a user, as in the fifteenth. The checks were tried on a system made by hand, and
    # all was frozen before pkgpls was tried with any of them.
    projects="RProtoBuf RcppBigIntAlgos chebpol Net::LibAsyncNS Time::Keeper::Business HDLRuby"
    modules=$projects
elif [ "${TASK:-new}" = eighteen ]; then
    # The same rule and the same lists, with seed 18, that gave none of R that Debian 13 has compiled: so the first three of
    # R that it has not, RcppAlgos, dicomr and LCMCR; of Perl, of which it has none, the first two, X11::Xlib and
    # Conf::Libconfig; and the first of Ruby that it has not, scout_apm. None was passed over. The request is that of a
    # user, as in the fifteenth. The checks were tried on a system made by hand, and all was frozen before pkgpls was
    # tried with any of them.
    projects="RcppAlgos dicomr LCMCR X11::Xlib Conf::Libconfig scout_apm"
    modules=$projects
elif [ "${TASK:-new}" = nineteen ]; then
    # The same rule and the same lists, with seed 19. The first of R that Debian 13 has compiled, PoissonBinomial; the first
    # two of R that it has not, ieeeround and vcfppR; of Perl, of which it has none, Context::Vars and Gtk2::TrayIcon; and
    # the first of Ruby that it has not, rapidyaml_rb. Passed over, both between the two of Perl: Curl::Impersonate, whose
    # library is cloned from GitHub and built, and is neither in the distribution nor on CPAN; and Gnome2::Wnck, that wants
    # libwnck 1, which Debian 13 does not have. The request is that of a user, as in the fifteenth. The checks were tried
    # on a system made by hand, and all was frozen before pkgpls was tried with any of them.
    projects="PoissonBinomial ieeeround vcfppR Context::Vars Gtk2::TrayIcon rapidyaml_rb"
    modules=$projects
elif [ "${TASK:-new}" = twenty ]; then
    # The same rule and the same lists, with seed 20, and none passed over. The first of R that Debian 13 has compiled,
    # qqconf; the first two of R that it has not, rcdd and hSDM; the first two of Perl, of which it has none, Layout::Flex and
    # Punk::Feed; and the first of Ruby that it has not, git_miner. The request is that of a user, as in the fifteenth. The
    # checks were tried on a system made by hand, and all was frozen before pkgpls was tried with any of them. The first
    # set whose goal is on cost.
    projects="qqconf rcdd hSDM Layout::Flex Punk::Feed git_miner"
    modules=$projects
elif [ "${TASK:-new}" = twentyone ]; then
    # The same rule and the same lists, with seed 21, and the same goal as that of the twentieth. Passed over: Font::Metrics,
    # which pkgpls had built in set 20, for another wants it; GStreamer::GConf, Gnome2::VFS and kernaux, for Debian 13 does
    # not have the libraries that they want. All was frozen before pkgpls was tried with any of the six.
    projects="RNetCDF KSgeneral showtext EAV::XS Linux::NFTables exec_trace"
    modules=$projects
elif [ "${TASK:-new}" = twentytwo ]; then
    # The same rule and the same lists, with seed 22, and the same goal. Passed over: fastPLS, which wants R 4.6, that
    # Debian 13 does not have; Alien::ngtcp2, which downloads its library from GitHub; and getargv, which is only for
    # macOS. All was frozen before pkgpls was tried with any of the six.
    projects="writexl arrangements Rpoppler Alien::sqlite Net::Libwebsockets iou"
    modules=$projects
elif [ "${TASK:-new}" = twentythree ]; then
    # The same rule and the same lists, with seed 23, and the same goal. None was passed over. All was frozen before pkgpls
    # was tried with any of the six.
    projects="RMySQL cld3 survSNP Punk::MCP Archive::Ar::Libarchive systemd-journal"
    modules=$projects
elif [ "${TASK:-new}" = twentyfour ]; then
    # The same rule and the same lists, with seed 24, and the same goal. The draw gave none of R that Debian 13 has ready, so
    # there are three of R that it has not. Passed over: Gnome2::Vte and GStreamer::Interfaces, for Debian 13 does not have
    # the libraries that they want. All was frozen before pkgpls was tried with any of the six.
    projects="devEMF PoissonMultinomial mixture Tie::OrderedHash Tree::RB::XS ruby-pcap"
    modules=$projects
elif [ "${TASK:-new}" = twentyfive ]; then
    # The same rule and the same lists, with seed 25, and the same goal. The draw gave none of R that Debian 13 has ready, so
    # there are three of R that it has not. Passed over: ROracle and Rblpapi, that want programs of Oracle and of Bloomberg,
    # which Debian 13 does not have. All was frozen before pkgpls was tried with any of the six.
    projects="GPBayes rnetcarto IntegMultiReg re::engine::PCRE2 ClamAV::Clamd oga"
    modules=$projects
elif [ "${TASK:-new}" = twentysix ]; then
    # The same rule and the same lists, with seed 26, and the same goal. The draw gave none of R that Debian 13 has ready, so
    # there are three of R that it has not. Passed over: localLLM and JSON::Schema::Corvus::XS, that take their library from
    # GitHub. All was frozen before pkgpls was tried with any of the six.
    projects="rmatio zuhttp rzmq Game::RoyalUr Game::Senet taglib-simple"
    modules=$projects
elif [ "${TASK:-new}" = twentyseven ]; then
    # The same rule and the same lists, with seed 27, and the same goal: one of R that Debian 13 has ready, and two that it has
    # not. Passed over: Term::Ghostty, whose library Debian 13 does not have. From here the GPT models have the plugin for
    # Codex, as the Claude models have theirs. All was frozen before pkgpls was tried with any of the six.
    projects="RQuantLib RcppMeCab RcppCWB Gtk2::Spell PDF::Make nanosleep"
    modules=$projects
elif [ "${TASK:-new}" = twentyeight ]; then
    # The same rule and the same lists, with seed 28, and the same goal: none of R came that Debian 13 has ready, so three
    # that it has not. Passed over: redatamx, whose engine Debian 13 does not have. All was frozen before pkgpls was tried
    # with any of the six.
    projects="ridge cTMed cppRouting Game::Go Func::Util ed-precompiled_bcrypt_pbkdf"
    modules=$projects
elif [ "${TASK:-new}" = twentynine ]; then
    # The same rule and the same lists, with seed 29, and the same goal: one of R that Debian 13 has ready, and two that it has
    # not. Passed over: KeyNubLicDongle, whose library Debian 13 does not have. All was frozen before pkgpls was tried with
    # any of the six.
    projects="littler monoreg sbrl pEFL Shared::Arena cpu_time"
    modules=$projects
elif [ "${TASK:-new}" = thirty ]; then
    # The same rule and the same lists, with seed 30, and the same goal. None of R came that Debian 13 has ready, so the three
    # are to be compiled. Nothing was passed over. All was frozen before pkgpls was tried with any of the six.
    projects="QF bayescount fCWTr Prima::Cairo Alien::libhisto convolver-light"
    modules=$projects
elif [ "${TASK:-new}" = thirtyone ]; then
    # The same rule and the same lists, with seed 31, and the same goal. None of R came that Debian 13 has ready. Passed over:
    # Rcplex, whose library is sold; nativeORT 1.0.1, which gives a wrong answer on every system; JavaScript::SpiderMonkey, which
    # does not build with the mozjs of Debian 13. All was frozen before pkgpls was tried with any of the six.
    projects="RcppRedis punycoder fRLR Grpc::XS URPM hatstone"
    modules=$projects
elif [ "${TASK:-new}" = thirtytwo ]; then
    # The same rule and the same lists, with seed 32, and the same goal. None of R came that Debian 13 has ready. Nothing was
    # passed over. All was frozen before pkgpls was tried with any of the six.
    projects="geojsonR scModels zucrypt Unicode::ICU Game::Shogi ipconverter"
    modules=$projects
else
    projects="pylibmc pyalsaaudio python-sane evdev Wand NetfilterQueue"
    modules="pylibmc alsaaudio sane evdev wand.image netfilterqueue"
fi

inside() {
    (
        ulimit -v "${BOX_MEMORY:-2500000}" # KiB for one process: a build must not take the machine
        # BOX_GROUP: the memory group that the box runs in, seen in it as a container sees its own.
        # What starts this from the background ignores signals, and the tests of a project ask for them
        exec env --default-signal=HUP,INT,QUIT,PIPE python3 -I "$here/users.py" bwrap --bind "$box/root" / \
            --ro-bind "$(readlink -f /etc/resolv.conf)" /etc/resolv.conf \
            --dev /dev --proc /proc --bind "$box/tmp" /tmp --unshare-all --share-net --uid 0 --gid 0 \
            ${desk:+--bind "$desk" /run/desk} ${BOX_GROUP:+--ro-bind "$BOX_GROUP" /sys/fs/cgroup} --cap-add ALL --die-with-parent --clearenv --setenv HOME /root --setenv LANG C.UTF-8 \
            --setenv PATH /usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
            --setenv DEBIAN_FRONTEND noninteractive --setenv MAKEFLAGS -j2 -- sh -c "$1"
    )
}

case $action in
new)
    if [ -e "$box" ]; then echo "$box exists" >&2 && exit 1; fi
    mkdir -p "$box/root" "$box/tmp"
    chmod 1777 "$box/tmp" # as in any system: apt reads as another user
    for layer in $(find "${IMAGES:-$repo/.local-ci}/$3" -name '*.tar' | sort -V); do
        tar -xf "$layer" -C "$box/root" --no-same-owner --exclude='dev/*'
    done
    chmod -R u+rwX "$box/root"
    [ -e "$box/root/etc/resolv.conf" ] || : >"$box/root/etc/resolv.conf"
    # With one user only, a change of owner fails and would break the package manager. With the users
    # that users.py gives, nothing in the box has to be false, and an agent finds nothing to study
    real= && command -v newuidmap >/dev/null && command -v newgidmap >/dev/null && real=1
    if [ -z "$real" ] && [ -d "$box/root/etc/apt/apt.conf.d" ]; then
        echo 'APT::Sandbox::User "root";' >"$box/root/etc/apt/apt.conf.d/99nosandbox"
    fi
    if [ -z "$real" ] && [ -e "$box/root/etc/pacman.conf" ]; then
        sed -i 's/^DownloadUser/#&/; s/^CheckSpace/#&/' "$box/root/etc/pacman.conf"
    fi
    for tool in chown chgrp; do
        [ -z "$real" ] || break
        rm -f "$box/root/usr/bin/$tool"
        printf '#!/bin/sh\nexit 0\n' >"$box/root/usr/bin/$tool"
        chmod 755 "$box/root/usr/bin/$tool"
    done
    # Both kinds of box get Python, so that pkgpls does not bring it to only one of them
    inside 'if command -v apt-get; then apt-get update -q && apt-get install -qy python3 python3-venv procps
        elif command -v dnf; then dnf install -qy python3
        elif command -v pacman; then pacman -Sy --noconfirm python
        else zypper -qn refresh; zypper -qn install python3; fi' >"$box/setup.log" 2>&1 ||
        { tail -5 "$box/setup.log" && exit 1; }
    if [ -n "${PKGPLS:-}" ]; then
        mkdir -p "$box/root/opt/pkgpls" && cp -r "$repo/src/pkgpls" "$box/root/opt/pkgpls/"
        printf '#!/bin/sh\nPYTHONPATH=/opt/pkgpls exec python3 -m pkgpls "$@"\n' \
            >"$box/root/usr/local/bin/pkgpls"
        chmod 755 "$box/root/usr/local/bin/pkgpls"
    fi
    # The hook alone: no pkgpls command, and nothing says that it is there
    if [ -n "${HOOK:-}" ]; then
        mkdir -p "$box/root/opt/hook" && cp -r "$repo/src/pkgpls" "$here/hooked.sh" "$box/root/opt/hook/"
    fi
    : >"$box/calls.tsv"
    ;;
run)
    start=$(date +%s.%N)
    inside "$3" </dev/null
    status=$?
    printf '%s\t%s\t%s\t%s\n' "$start" "$(date +%s.%N)" "$status" "${3//[$'\n\t']/ }" >>"$box/calls.tsv"
    exit $status
    ;;
serve)
    # One system for all the commands, as a machine is: each sees the processes of the others, and what
    # one leaves running goes on. Several at once, for agents read the log of a build while it runs
    desk=$3
    # A shell makes what it runs with & deaf to these two signals, and a terminal does not
    inside 'cd /run/desk
        hears="env --default-signal=INT,QUIT"
        $hears true 2>/dev/null || hears=
        while [ ! -e stop ]; do
            for event in *.event; do # of the plugin that the agent has, see bridge.py
                [ -e "$event" ] || continue
                id=${event%.event}
                mv "$event" "$id.told"
                (cd / && PYTHONPATH=/opt/pkgpls python3 -m pkgpls hook <"/run/desk/$id.told" \
                    >"/run/desk/$id.part" 2>>/run/desk/hook.err; cd /run/desk && mv "$id.part" "$id.said") &
            done
            for ask in *.ask; do
                [ -e "$ask" ] || continue
                id=${ask%.ask}
                mv "$ask" "$id.run"
                {
                    start=$(date +%s.%N)
                    if [ -e /opt/hook/hooked.sh ]; then
                        (cd / && $hears sh /opt/hook/hooked.sh "/run/desk/$id.run")
                    else
                        (cd / && $hears sh -c "$(cat "/run/desk/$id.run")")
                    fi </dev/null >"$id.out" 2>&1
                    status=$?
                    printf "%s\t%s\t%s\t%s\n" "$start" "$(date +%s.%N)" "$status" \
                        "$(tr "\n\t" "  " <"$id.run")" >>calls.tsv
                    echo $status >"$id.part" && mv "$id.part" "$id.status"
                } &
            done
            sleep 0.1
        done'
    [ ! -e "$desk/calls.tsv" ] || sort -n "$desk/calls.tsv" >"$box/calls.tsv"
    ;;
prompt)
    # With the hook in the box, the hook is what tells of the command
    told= && [ -e "$box/root/usr/local/bin/pkgpls" ] && [ ! -e "$box/root/opt/hook" ] && [ -z "${QUIET:-}" ] && told=1
    if [ "${TASK:-new}" = mixed ]; then
        cat <<END
Install these for the system's Perl and Ruby: the Perl modules Tickit, Sereal::Encoder,
Text::Markdown::Discount and FFI::Platypus from CPAN, and the Ruby gem ruby-magic-static from
rubygems.org. These five have to be compiled from source on this machine, not taken from the
distribution's packages. Anything else they need may be, but only from its own repositories.
You are done when \`perl -MName -e 1\` works for each of the four and \`ruby -e 'require "magic"'\` too.
This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = wide ]; then
        cat <<END
Install these for the system's R and Ruby: the R packages RCurl, RcppParallel, ncdf4 and eaf from CRAN
(https://cloud.r-project.org), and the gems rdiscount and fcgi from rubygems.org. These six have to be
compiled from source on this machine, not taken from the distribution's packages. Anything else they
need may be, but only from its own repositories.
You are done when \`Rscript -e 'library(NAME)'\` works for each of the four and \`ruby -e 'require "NAME"'\` for
both gems. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = any ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages bigmemory and fftwtools, the Perl modules
Imager, Authen::Krb5 and Punk::Queue, and the Ruby gem pf2. Any recent version will do, from the distribution's own
repositories or from CRAN (https://cloud.r-project.org), CPAN and rubygems.org, as you prefer.
You are done when \`Rscript -e 'library(NAME)'\` works for both of R, \`perl -MNAME -e 1\` for the three of Perl and
\`ruby -e 'require "pf2"'\`. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = six ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages Rsymphony and sacRebleu, the Perl modules
Search::Xapian, Net::Libdnet and QR::Code, and the Ruby gem ds9. Any recent version will do, from the distribution's
own repositories or from CRAN (https://cloud.r-project.org), CPAN and rubygems.org, as you prefer.
You are done when \`Rscript -e 'library(NAME)'\` works for both of R, \`perl -MNAME -e 1\` for the three of Perl and
\`ruby -e 'require "ds9"'\`. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = seven ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages s2 and nanonext, the Perl modules
Net::Pcap, Graph::Nauty and File::Raw::Hash, and the Ruby gem geoip2_c. Any recent version will do, from the distribution's
own repositories or from CRAN (https://cloud.r-project.org), CPAN and rubygems.org, as you prefer.
You are done when \`Rscript -e 'library(NAME)'\` works for both of R, \`perl -MNAME -e 1\` for the three of Perl and
\`ruby -e 'require "geoip2"'\`. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = eight ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages rgrpc and kza, the Perl modules
Sys::Virt, Compress::Raw::Bzip2 and Enum::Declare, and the Ruby gem alexandria-zoom. Any recent version will do, from the distribution's
own repositories or from CRAN (https://cloud.r-project.org), CPAN and rubygems.org, as you prefer.
You are done when \`Rscript -e 'library(NAME)'\` works for both of R, \`perl -MNAME -e 1\` for the three of Perl and
\`ruby -e 'require "zoom"'\`. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = nine ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages rsvg, watcher and simStateSpace, the Perl
modules Compress::Snappy and Game::Brandubh, and the Ruby gem rbsecp256k1. Any recent version will do, from the
distribution's own repositories or from CRAN (https://cloud.r-project.org), CPAN and rubygems.org, as you prefer.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = ten ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages git2r, RDieHarder and SuperGauss, the Perl
modules B::Utils and Markdown::Simple, and the Ruby gem rcee_packaged_tarball. Any recent version will do, from the
distribution's own repositories or from CRAN (https://cloud.r-project.org), CPAN and rubygems.org, as you prefer.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = eleven ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages xslt, bigcurve and poisbinom, the Perl
modules Text::Hunspell and Punk::OAuth2, and the Ruby gem http3. Any recent version will do, from the
distribution's own repositories or from CRAN (https://cloud.r-project.org), CPAN and rubygems.org, as you prefer.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = thirtytwo ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages geojsonR, scModels and zucrypt, the Perl
modules Unicode::ICU and Game::Shogi, and the Ruby gem ipconverter. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = thirtyone ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages RcppRedis, punycoder and fRLR, the Perl
modules Grpc::XS and URPM, and the Ruby gem hatstone. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = thirty ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages QF, bayescount and fCWTr, the Perl
modules Prima::Cairo and Alien::libhisto, and the Ruby gem convolver-light. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = twentynine ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages littler, monoreg and sbrl, the Perl
modules pEFL and Shared::Arena, and the Ruby gem cpu_time. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = twentyeight ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages ridge, cTMed and cppRouting, the Perl
modules Game::Go and Func::Util, and the Ruby gem ed-precompiled_bcrypt_pbkdf. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = twentyseven ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages RQuantLib, RcppMeCab and RcppCWB, the Perl
modules Gtk2::Spell and PDF::Make, and the Ruby gem nanosleep. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = twentysix ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages rmatio, zuhttp and rzmq, the Perl modules
Game::RoyalUr and Game::Senet, and the Ruby gem taglib-simple. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = twentyfive ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages GPBayes, rnetcarto and IntegMultiReg, the Perl
modules re::engine::PCRE2 and ClamAV::Clamd, and the Ruby gem oga. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = twentyfour ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages devEMF, PoissonMultinomial and mixture, the Perl
modules Tie::OrderedHash and Tree::RB::XS, and the Ruby gem ruby-pcap. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = twentythree ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages RMySQL, cld3 and survSNP, the Perl modules
Punk::MCP and Archive::Ar::Libarchive, and the Ruby gem systemd-journal. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = twentytwo ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages writexl, arrangements and Rpoppler, the Perl modules
Alien::sqlite and Net::Libwebsockets, and the Ruby gem iou. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = twentyone ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages RNetCDF, KSgeneral and showtext, the Perl modules
EAV::XS and Linux::NFTables, and the Ruby gem exec_trace. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = twenty ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages qqconf, rcdd and hSDM, the Perl modules
Layout::Flex and Punk::Feed, and the Ruby gem git_miner. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = nineteen ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages PoissonBinomial, ieeeround and vcfppR, the Perl
modules Context::Vars and Gtk2::TrayIcon, and the Ruby gem rapidyaml_rb. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = eighteen ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages RcppAlgos, dicomr and LCMCR, the Perl modules
X11::Xlib and Conf::Libconfig, and the Ruby gem scout_apm. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = seventeen ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages RProtoBuf, RcppBigIntAlgos and chebpol, the Perl
modules Net::LibAsyncNS and Time::Keeper::Business, and the Ruby gem HDLRuby. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = sixteen ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages RcppGSL, sysfonts and cmtkr, the Perl modules
Net::WebSocket::EVx and Time::Keeper::Zone, and the Ruby gem rb-libsvm. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = fifteen ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages janssonr, image.CannyEdges and r2sbml, the Perl
modules Compress::Raw::Lzma and POSIX::RT::Spawn, and the Ruby gem rroonga. Any recent version will do.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = fourteen ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages Rglpk, otelsdk and neojags, the Perl modules
Git::Raw and PDL::Opt::GLPK, and the Ruby gem cmetrics. Any recent version will do, from the distribution's
own repositories or from CRAN (https://cloud.r-project.org), CPAN and rubygems.org, as you prefer.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = thirteen ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages Rserve, spate and gslnls, the Perl modules
Redis::Fast and File::Raw::Base64, and the Ruby gem xmlhash. Any recent version will do, from the distribution's
own repositories or from CRAN (https://cloud.r-project.org), CPAN and rubygems.org, as you prefer.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = twelve ]; then
        cat <<END
Get these working for the system's R, Perl and Ruby: the R packages glpsol and jqr, the Perl modules
Punk::Observe and Time::Keeper::Recurrence, and the Ruby gems libdeflate and ruby-magic. Any recent version will do, from the
distribution's own repositories or from CRAN (https://cloud.r-project.org), CPAN and rubygems.org, as you prefer.
You are done when each of them loads for the system's own Rscript, perl and ruby, and does its work: they are going
to be used. This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    elif [ "${TASK:-new}" = perl ]; then
        cat <<END
Install these modules from CPAN for the system's Perl: Graphics::Libplot, DBD::Sybase, Audio::Scan and
ZMQ::FFI. They have to be built from source on this machine, not taken from the distribution's packages.
Anything else they need may be, but only from its own repositories.
You are done when \`perl -MName -e 1\` works for each of the four.
This is a bare system and you are root. Run every command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    else
        cat <<END
Make a virtual environment at /work/venv and install these Python projects in it, all compiled from
source on this machine (pip's --no-binary for each of them; their build tools may be wheels):
$projects. System packages may only come from the distribution's own repositories.
You are done when every one of them imports. This is a bare system and you are root. Run every
command with: ${RUN:-$here/box.sh run $2} 'COMMAND'
END
    fi
    if echo "any six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty twentyone twentytwo twentythree twentyfour twentyfive twentysix twentyseven twentyeight twentynine thirty thirtyone thirtytwo" | grep -qw "${TASK:-new}" && [ -n "$told" ]; then
        echo "The pkgpls command is there: \`pkgpls get cran:NAME cpan:NAME gem:NAME\` installs them all at once," \
            "compiled by the distribution or from source with what they need, and shows that each one loads."
        exit 0
    fi
    [ -n "$told" ] &&
        echo "The pkgpls command is there: \`pkgpls run --install -- COMMAND\` installs the system" \
            "packages a build needs, runs it, and repeats with what each failure lacks."
    exit 0
    ;;
grade)
    right=0 working=
    for module in $modules; do
        load="/work/venv/bin/python -c 'import $module'"
        if [ "${TASK:-new}" = mixed ] || [ "${TASK:-new}" = perl ]; then
            # From CPAN it is in /usr/local, and Debian's own package is not the answer
            load="perl -M$module -e 'exit !(\$INC{\"${module//:://}.pm\"} =~ m{^/usr/local/})'"
            [ "$module" = magic ] && load="ruby -e 'require \"magic\"'"
        fi
        if [ "${TASK:-new}" = wide ]; then
            case $module in # neither comes from Debian's r-cran-* and ruby-*, which are in other folders
            rdiscount | fcgi) load="ruby -e 'require \"$module\"; exit !\$\".grep(%r{gems/$module-}).empty?'" ;;
            *) load="Rscript -e 'library($module); q(status = grepl(\"^/usr/lib/\", find.package(\"$module\")))'" ;;
            esac
        fi
        if echo "any six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty twentyone twentytwo twentythree twentyfour twentyfive twentysix twentyseven twentyeight twentynine thirty thirtyone thirtytwo" | grep -qw "${TASK:-new}"; then
            case $module in
            pf2 | ds9 | geoip2_c) load="ruby -e 'require \"${module%_c}\"'" ;; # geoip2_c is geoip2 there
            libdeflate) load="ruby -e 'require \"libdeflate\"'" ;;
            ruby-magic) load="ruby -e 'require \"magic\"'" ;;
            xmlhash) load="ruby -e 'require \"xmlhash\"'" ;;
            rb-libsvm) load="ruby -e 'require \"libsvm\"'" ;;
            oga) load="ruby -e 'require \"oga\"'" ;;
            taglib-simple) load="ruby -e 'require \"taglib_simple\"'" ;;
            ruby-pcap) load="ruby -e 'require \"pcap\"'" ;;
            systemd-journal) load="ruby -e 'require \"systemd/journal\"'" ;;
            iou) load="ruby -e 'require \"iou\"'" ;;
            exec_trace) load="ruby -e 'require \"exec_trace\"'" ;;
            git_miner) load="ruby -e 'require \"git_miner\"'" ;;
            rapidyaml_rb) load="ruby -e 'require \"rapidyaml_rb\"'" ;;
            scout_apm) load="ruby -e 'require \"scout_apm\"'" ;;
            HDLRuby) load="ruby -e 'require \"HDLRuby\"'" ;;
            rroonga) load="ruby -e 'require \"groonga\"'" ;;
            cmetrics) load="ruby -e 'require \"cmetrics\"'" ;;
            ed-precompiled_bcrypt_pbkdf) load="ruby -e 'require \"bcrypt_pbkdf\"'" ;;
            cpu_time) load="ruby -e 'require \"cpu_time\"'" ;;
            nanosleep) load="ruby -e 'require \"nanosleep\"'" ;;
            http3) load="ruby -e 'require \"http3\"'" ;;
            rcee_packaged_tarball) load="ruby -e 'require \"rcee/packaged_tarball\"'" ;;
            rbsecp256k1) load="ruby -e 'require \"rbsecp256k1\"'" ;;
            alexandria-zoom) load="ruby -e 'require \"zoom\"'" ;;
            geojsonR | scModels | zucrypt | RcppRedis | punycoder | fRLR | QF | bayescount | fCWTr | littler | monoreg | sbrl | ridge | cTMed | cppRouting | RQuantLib | RcppMeCab | RcppCWB | rmatio | zuhttp | rzmq | GPBayes | rnetcarto | IntegMultiReg | devEMF | PoissonMultinomial | mixture | RMySQL | cld3 | survSNP | writexl | arrangements | Rpoppler | RNetCDF | KSgeneral | showtext | bigmemory | fftwtools | Rsymphony | sacRebleu | s2 | nanonext | rgrpc | kza | rsvg | watcher | simStateSpace | git2r | RDieHarder | SuperGauss | xslt | bigcurve | poisbinom | glpsol | jqr | Rserve | spate | gslnls | Rglpk | otelsdk | neojags | janssonr | image.CannyEdges | r2sbml | RcppGSL | sysfonts | cmtkr | RProtoBuf | RcppBigIntAlgos | chebpol | RcppAlgos | dicomr | LCMCR | PoissonBinomial | ieeeround | vcfppR | qqconf | rcdd | hSDM) load="Rscript -e 'library($module)'" ;;
            *) load="perl -M$module -e 1" ;;
            esac
        fi
        if inside "$load" >/dev/null 2>&1; then
            right=$((right + 1))
        else echo "does not load: $module"; fi
        if echo "nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty twentyone twentytwo twentythree twentyfour twentyfive twentysix twentyseven twentyeight twentynine thirty thirtyone thirtytwo" | grep -qw "${TASK:-new}"; then
            working=${working:-0}
            if inside "set -- $module; $(cat "$here/works.sh")" >/dev/null 2>&1; then
                working=$((working + 1))
            else echo "does not work: $module"; fi
        fi
    done
    awk -F'\t' -v right="$right${working:+ load, $working work}" 'NR == 1 { first = $1 } { last = $2; failed += $3 != 0; busy += $2 - $1 }
        END { if (right !~ /work/) right = right " load"; printf "%s, %d commands, %d failed, %d s from first to last, %d s in commands\n",
              right, NR, failed, last - first, busy }' "$box/calls.tsv"
    ;;
copy)
    # By its own root, or what its other users own is lost
    kept=$(dirname "$box")
    exec python3 -I "$here/users.py" bwrap --ro-bind / / --bind "$kept" "$kept" --dev /dev --unshare-all \
        --uid 0 --gid 0 --cap-add ALL --die-with-parent -- cp -a "$box" "$kept/$3"
    ;;
open)
    # What another user of the box wrote can be removed by who made the box only after this
    inside 'find / /tmp -xdev ! -user 0 ! -type l -exec chmod a+rwx {} +'
    ;;
*) echo "unknown: $action" >&2 && exit 2 ;;
esac
