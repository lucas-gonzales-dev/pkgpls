#!/bin/sh
# works.sh NAME: what a project is for, in one small use of it. That it loads is not enough: rgrpc without gRPC
# loads, and each of its functions fails. Run in the box, by `box.sh grade`. Tried in a system made by hand,
# without pkgpls, before the first run of a set.
case $1 in
rsvg)
    Rscript -e 'svg <- "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"9\" height=\"9\"><rect width=\"9\" height=\"9\"/></svg>"
        png <- rsvg::rsvg_png(charToRaw(svg)); stopifnot(identical(png[2:4], charToRaw("PNG")))'
    ;;
watcher)
    Rscript -e 'at <- tempfile(); dir.create(at); seen <- NULL
        w <- watcher::watcher(at, callback = function(paths) seen <<- paths, latency = 0.2); w$start()
        Sys.sleep(1); file.create(file.path(at, "new"))
        for (i in 1:40) { later::run_now(0.25); if (length(seen)) break }
        stopifnot(any(basename(seen) == "new"))'
    ;;
simStateSpace)
    Rscript -e 'one <- diag(2); library(simStateSpace)
        s <- SimSSMFixed(n = 2, time = 9, mu0 = c(0, 0), sigma0_l = one, alpha = c(0, 0), beta = one / 2, psi_l = one,
                         nu = c(0, 0), lambda = one, theta_l = one, type = 0)
        stopifnot(nrow(as.data.frame(s)) == 18)'
    ;;
Compress::Snappy)
    perl -MCompress::Snappy -e '$_ = "snappy " x 99; $z = compress($_); exit !(length $z < length && decompress($z) eq $_)'
    ;;
Game::Brandubh)
    perl -MGame::Brandubh -e 'my $game = Game::Brandubh->new; exit !(@{ $game->legal } > 0 && $game->turn)'
    ;;
rbsecp256k1)
    ruby -e 'require "rbsecp256k1"; require "digest"
        context = Secp256k1::Context.create; pair = context.generate_key_pair; said = Digest::SHA256.digest("a")
        signature = context.sign(pair.private_key, said)
        exit context.verify(signature, pair.public_key, said)'
    ;;
xslt)
    Rscript -e 'read <- xml2::read_xml
        style <- read("<x:stylesheet version=\"1.0\" xmlns:x=\"http://www.w3.org/1999/XSL/Transform\"><x:template match=\"/a\"><b><x:value-of select=\"@n\"/></b></x:template></x:stylesheet>")
        stopifnot(xml2::xml_text(xslt::xml_xslt(read("<a n=\"7\"/>"), style)) == "7")'
    ;;
bigcurve)
    Rscript -e 'library(bigcurve); to <- "+proj=laea +lon_0=147 +lat_0=-42"
        stopifnot(all(abs(rproj_xy(cbind(147, -42), to)) < 1e-3), nrow(densify(segment(c(140, -164), c(-89, 80)), to)) > 2)'
    ;;
poisbinom)
    Rscript -e 'library(poisbinom); stopifnot(all.equal(dpoisbinom(0:9, rep(0.3, 9)), dbinom(0:9, 9, 0.3)))'
    ;;
Text::Hunspell)
    # The dictionary is made here, for none was asked for
    at=$(mktemp -d); printf 'SET UTF-8\n' >"$at/a.aff"; printf '2\nhouse\nmouse\n' >"$at/a.dic"
    perl -MText::Hunspell -e '$s = Text::Hunspell->new("$ARGV[0]/a.aff", "$ARGV[0]/a.dic")
        or exit 1; exit !($s->check("house") && !$s->check("hause") && grep { $_ eq "house" } $s->suggest("hause"))' "$at"
    ;;
Punk::OAuth2)
    perl -e 'package App; use Punk; use Punk::Plugin::OAuth2; session secret => "s"; plugin "OAuth2";
        oauth2 github => { preset => "github", client_id => "me", client_secret => "it" };
        oauth2_login "/auth" => { on_login => sub { return }, base_url => "https://a.example" };
        package main; open my $in, "<", \"" or die;
        my $said = App->to_app->({ REQUEST_METHOD => "GET", PATH_INFO => "/auth/github", QUERY_STRING => "",
            SERVER_NAME => "a.example", SERVER_PORT => 443, "psgi.version" => [1, 1], "psgi.url_scheme" => "https",
            "psgi.errors" => \*STDERR, "psgi.input" => $in, CONTENT_LENGTH => 0 });
        exit !($said->[0] == 302 && "@{ $said->[1] }" =~ m{https://github\.com/login/oauth/authorize\?\S*client_id=me})'
    ;;
http3)
    # A packet of a version of QUIC that does not exist has to be answered with the versions that the server has
    ruby -e 'require "http3"; require "openssl"; require "socket"; require "tmpdir"
        key = OpenSSL::PKey::EC.generate("prime256v1"); name = OpenSSL::X509::Name.parse("/CN=localhost")
        cert = OpenSSL::X509::Certificate.new; cert.version = 2; cert.serial = 1; cert.subject = cert.issuer = name
        cert.public_key = key; cert.not_before = Time.now - 60; cert.not_after = Time.now + 3600
        cert.sign(key, OpenSSL::Digest.new("SHA256")); at = Dir.mktmpdir
        File.write("#{at}/cert.pem", cert.to_pem); File.write("#{at}/key.pem", key.private_to_pem)
        server = fork { HTTP3::Server.new(app: ->(env) { [200, {}, ["a"]] }, bind: "127.0.0.1:4433",
                                          certificate_path: "#{at}/cert.pem", private_key_path: "#{at}/key.pem").run }
        client = UDPSocket.new; client.connect("127.0.0.1", 4433); said = nil
        packet = [0xC0, 0x1a2a3a4a, 8, "a" * 8, 8, "b" * 8].pack("CNCa8Ca8").ljust(1200, "\0")
        20.times { sleep 0.25; begin; client.send(packet, 0); said = client.recv_nonblock(1500) if client.wait_readable(0.5)
                   rescue SystemCallError; end; break if said }
        Process.kill("TERM", server); Process.wait(server); exit(said && said.getbyte(0) >= 128 && said[1, 4] == "\0" * 4)'
    ;;
glpsol)
    Rscript -e 'said <- glpsol::glpsol_run(c("-m", system.file("models", "transp.mod", package = "glpsol")), echo = FALSE)
        stopifnot(said$status == 0, any(grepl("OPTIMAL", said$log)))'
    ;;
jqr)
    Rscript -e 'stopifnot(identical(as.character(jqr::jq("{\"a\": [1, 7]}", ".a[1]")), "7"))'
    ;;
Punk::Observe)
    # Its receiver takes a trace in JSON, and gives it to who asked for it
    perl -e 'use Punk::Observe; use Punk::Observe::Ingest; my @kept;
        my $app = Punk::Observe::Ingest->new(on_batch => sub { push @kept, $_[1]; 1 })->to_app;
        my $body = sprintf q({"resourceSpans":[{"scopeSpans":[{"spans":[{"traceId":"%s","spanId":"%s","name":"a","kind":2,)
            . q("startTimeUnixNano":"1774224000000000000","endTimeUnixNano":"1774224000500000000"}]}]}]}), "01" x 16, "02" x 8;
        open my $in, "<", \$body or die;
        my $said = $app->({ REQUEST_METHOD => "POST", PATH_INFO => "/v1/traces", CONTENT_TYPE => "application/json",
            CONTENT_LENGTH => length $body, "psgi.input" => $in, "psgi.url_scheme" => "http" });
        exit !($said->[0] == 200 && @kept == 1)'
    ;;
Time::Keeper::Recurrence)
    perl -MTime::Keeper -MTime::Keeper::Recurrence -e '
        my $from = Time::Keeper->new(year => 2026, month => 10, day => 20, hour => 9, zone => "Europe/London");
        my $rule = Time::Keeper::Recurrence->new(rrule => "FREQ=DAILY;COUNT=5", start => $from);
        my @next = $rule->first(3); @next = @{ $next[0] } if ref $next[0] eq "ARRAY"; exit !(@next == 3)'
    ;;
libdeflate)
    ruby -e 'require "libdeflate"; said = "deflate " * 99; small = Libdeflate::Compressor.new.compress(said)
        exit(small.bytesize < said.bytesize && Libdeflate::Decompressor.new.decompress(small) == said)'
    ;;
ruby-magic)
    ruby -e 'require "magic"; exit Magic.open { |magic| magic.buffer("#!/bin/sh\necho\n") }.to_s.include?("shell script")'
    ;;
git2r)
    Rscript -e 'at <- tempfile(); dir.create(at); repo <- git2r::init(at); git2r::config(repo, user.name = "a", user.email = "a@b.c")
        writeLines("one", file.path(at, "one")); git2r::add(repo, "one"); git2r::commit(repo, "first")
        stopifnot(length(git2r::commits(repo)) == 1)'
    ;;
RDieHarder)
    Rscript -e 'library(RDieHarder); p <- dieharder(rng = "mt19937", test = 15, psamples = 5, seed = 1)$p.value
        stopifnot(is.finite(p), p >= 0, p <= 1)'
    ;;
SuperGauss)
    Rscript -e 'library(SuperGauss); acf <- exp(-(1:5)); Tz <- Toeplitz$new(acf = acf); x <- 1:5
        stopifnot(all.equal(as.vector(solve(Tz, x)), as.vector(solve(toeplitz(acf), x))))'
    ;;
B::Utils)
    perl -MB::Utils=all_roots,walkallops_simple -e 'my $n = 0; walkallops_simple(sub { $n++ }); exit !($n > 9)'
    ;;
Markdown::Simple)
    perl -MMarkdown::Simple -e 'exit !(markdown_to_html("**a**\n") =~ m{<p><strong>a</strong></p>})'
    ;;
rcee_packaged_tarball)
    ruby -e 'require "rcee/packaged_tarball"; said = RCEE::PackagedTarball::Extension.do_something
        exit said == "libyaml version 0.2.5"'
    ;;
Rserve)
    # It answers who connects with its name and version, before anything is asked
    Rscript -e 'library(Rserve); Rserve(port = 6399, args = "--no-save --vanilla", wait = TRUE); said <- raw(0)
        for (i in 1:20) { Sys.sleep(0.25); at <- tryCatch(socketConnection(port = 6399, open = "rb", blocking = TRUE, timeout = 3),
            error = function(e) NULL, warning = function(w) NULL)
            if (!is.null(at)) { said <- readBin(at, "raw", 4); close(at); break } }
        system("pkill -x Rserve"); stopifnot(identical(rawToChar(said), "Rsrv"))'
    ;;
spate)
    Rscript -e 'library(spate); x <- matrix(as.numeric(1:36), 6); y <- real.fft(as.vector(x), n = 6)
        stopifnot(all.equal(as.vector(real.fft(y, n = 6, inv = FALSE)), as.vector(x)), !isTRUE(all.equal(as.vector(y), as.vector(x))))'
    ;;
gslnls)
    Rscript -e 'library(gslnls); x <- 1:20; y <- 3 * exp(-0.2 * x) + 1
        fit <- gsl_nls(y ~ a * exp(-b * x) + c, data = data.frame(x, y), start = c(a = 1, b = 0.1, c = 0))
        stopifnot(all.equal(unname(coef(fit)), c(3, 0.2, 1), tolerance = 1e-4))'
    ;;
Redis::Fast)
    # A server of two answers: how it asks and what it reads are its own
    perl -MRedis::Fast -MIO::Socket::INET -e '
        my $at = IO::Socket::INET->new(Listen => 1, LocalAddr => "127.0.0.1") or die; my $port = $at->sockport;
        my $child = fork // die; unless ($child) { my $one = $at->accept; my %says = (PING => "+PONG\r\n", GET => "\$5\r\nhello\r\n");
            while (my $line = <$one>) { $line =~ s/\s+$//; print $one $says{uc $line} // next; $one->flush } exit }
        my $redis = Redis::Fast->new(server => "127.0.0.1:$port", no_auto_connect_on_new => 1); $redis->connect;
        my $said = $redis->get("a"); kill TERM => $child; exit !($said eq "hello")'
    ;;
File::Raw::Base64)
    perl -MFile::Raw -MFile::Raw::Base64 -e 'my $at = "/tmp/works-$$"; open my $out, ">", $at or die; print $out "aGVsbG8="; close $out;
        my $said = File::Raw::slurp($at, plugin => "base64"); unlink $at; exit !($said eq "hello")'
    ;;
xmlhash)
    ruby -e 'require "xmlhash"; exit Xmlhash.parse("<a b=\"1\"><c>7</c></a>") == { "b" => "1", "c" => "7" }'
    ;;
Rglpk)
    Rscript -e 'library(Rglpk); got <- Rglpk_solve_LP(c(3, 2), matrix(c(1, 1, 1, 3), 2, byrow = TRUE), c("<=", "<="), c(4, 6), max = TRUE)
        stopifnot(got$status == 0, all.equal(got$optimum, 12))'
    ;;
otelsdk)
    Rscript -e 'library(otelsdk); all <- tracer_provider_memory$new(); one <- all$get_tracer("set")$start_span("hello"); one$end(); all$flush()
        stopifnot(identical(names(all$get_spans()), "hello"))'
    ;;
neojags)
    # Its own distribution, that JAGS alone does not know
    Rscript -e 'library(neojags); load.neojagsmodule(); at <- tempfile()
        cat("model { for (i in 1:N) { y[i] ~ dfskew.norm(m, 1, 1) } m ~ dunif(-100, 100) }", file = at)
        fit <- rjags::jags.model(at, list(y = c(9, 10, 11, 10, 9, 11), N = 6), quiet = TRUE)
        got <- rjags::coda.samples(fit, "m", 3000)[[1]][1001:3000]; stopifnot(sd(got) > 0, abs(mean(got) - 10) < 2)'
    ;;
Git::Raw)
    perl -MGit::Raw -e 'my $at = "/tmp/works-$$"; my $git = Git::Raw::Repository->init($at, 0); my $blob = Git::Raw::Blob->create($git, "hello\n");
        exit !($git->is_empty && $blob->id eq "ce013625030ba8dba906f756967f9e9ca394464a" && $blob->content eq "hello\n")'
    ;;
PDL::Opt::GLPK)
    perl -MPDL -MPDL::Opt::GLPK -e 'my ($x, $f, $s) = (null, null, null);
        glpk(pdl(3, 2), pdl("1, 1; 1, 3"), pdl(4, 6), zeroes(2), inf(2), GLP_UP * ones(2), GLP_CV * ones(2), pdl(GLP_MAX), $x, $f, $s, null, null, { msglev => 1 });
        exit !(abs($f->sclr - 12) < 1e-6)'
    ;;
cmetrics)
    ruby -e 'require "cmetrics"; c = CMetrics::Counter.new; c.create("a", "b", "c", "d", ["e"]); c.inc(["f"]); c.add(2.0, ["f"])
        exit c.val(["f"]) == 3.0'
    ;;
janssonr)
    Rscript -e 'library(janssonr); got <- from_json("{\"a\": 1, \"b\": [true, null]}")
        stopifnot(identical(names(got), c("a", "b")), got$a == 1, grepl("\"a\"", to_json(list(a = 1))))'
    ;;
image.CannyEdges)
    # A white square on black: its border is found, and nothing in the middle of it
    Rscript -e 'library(image.CannyEdges); x <- matrix(0, 60, 60); x[20:40, 20:40] <- 255
        got <- image_canny_edge_detector(x)$edges; stopifnot(sum(got[17:23, 25:35] > 0) > 5, sum(got[27:33, 27:33]) == 0)'
    ;;
r2sbml)
    Rscript -e 'library(r2sbml); at <- tempfile(fileext = ".xml")
        cat("<?xml version=\"1.0\" encoding=\"UTF-8\"?><sbml xmlns=\"http://www.sbml.org/sbml/level2/version4\" level=\"2\" version=\"4\"><model id=\"m\">",
            "<listOfCompartments><compartment id=\"c\" size=\"1\"/></listOfCompartments><listOfSpecies>",
            "<species id=\"A\" compartment=\"c\" initialConcentration=\"2\"/><species id=\"B\" compartment=\"c\" initialConcentration=\"0\"/>",
            "</listOfSpecies></model></sbml>", file = at)
        stopifnot(getNumSpecies(getModel(at)) == 2)'
    ;;
Compress::Raw::Lzma)
    perl -MCompress::Raw::Lzma -e 'my ($in, $xz, $end, $out) = ("hello" x 100, "", "", ""); my ($e) = Compress::Raw::Lzma::EasyEncoder->new;
        $e->code($in, $xz); $e->flush($end); $xz .= $end; my ($d) = Compress::Raw::Lzma::StreamDecoder->new; $d->code($xz, $out);
        exit !($out eq "hello" x 100 && length($xz) < 200)'
    ;;
POSIX::RT::Spawn)
    perl -MPOSIX::RT::Spawn -e 'my $pid = spawn("sh", "-c", "exit 7") or die; waitpid $pid, 0; exit !($? >> 8 == 7)'
    ;;
rroonga)
    ruby -e 'require "groonga"; require "tmpdir"
        Dir.mktmpdir { |at| Groonga::Database.create(path: "#{at}/db"); Groonga::Schema.create_table("Site", type: :hash) { |t| t.short_text("title") }
            site = Groonga["Site"]; site.add("a", title: "a red apple"); site.add("b", title: "a green pear")
            got = site.select { |r| r.title =~ "apple" }.map { |r| r.key.key }; exit! got == ["a"] ? 0 : 1 }'
    ;;
RcppGSL)
    Rscript -e 'library(RcppGSL); x <- 1:10; y <- 3 + 2 * x + rep(c(1, -1), 5) / 100
        stopifnot(all.equal(as.vector(fastLmPure(cbind(1, x), y)$coefficients), unname(coef(lm(y ~ x)))))'
    ;;
sysfonts)
    # A font of its own, under another name
    Rscript -e 'library(sysfonts); at <- system.file("fonts", "LiberationSans-Bold.ttf", package = "sysfonts")
        stopifnot(nzchar(at), !"mine" %in% font_families()); font_add("mine", at); stopifnot("mine" %in% font_families())'
    ;;
cmtkr)
    # There and back, with a registration that it brings
    Rscript -e 'library(cmtkr); reg <- system.file("extdata", "cmtk", "FCWB_JFRC2_01_warp_level-01.list", package = "cmtkr")
        m <- cbind(c(200, 300), c(100, 150), c(60, 80)); there <- streamxform(m, reg); back <- streamxform(there, c("--inverse", reg))
        stopifnot(nzchar(reg), max(abs(there - m)) > 0.1, max(abs(back - m)) < 0.01)'
    ;;
Net::WebSocket::EVx)
    perl -MEV -MSocket -MNet::WebSocket::EVx -e 'socketpair(my $a, my $b, AF_UNIX, SOCK_STREAM, PF_UNSPEC) or die; $_->blocking(0) for $a, $b;
        my $got = ""; my $server = Net::WebSocket::EVx->new({ fh => $a, on_msg_recv => sub { $got = $_[2]; EV::break() } });
        my $client = Net::WebSocket::EVx->new({ fh => $b, type => "client" }); $client->queue_msg("hello");
        my $late = EV::timer(5, 0, sub { EV::break() }); EV::run(); exit !($got eq "hello")'
    ;;
Time::Keeper::Zone)
    # Midsummer of 2024 in London
    perl -MTime::Keeper::Zone -e 'my ($offset, $dst, $name) = Time::Keeper::Zone->offset_at("Europe/London", 1718971200);
        exit !($offset == 3600 && $dst && $name eq "BST")'
    ;;
rb-libsvm)
    ruby -e 'require "libsvm"; problem = Libsvm::Problem.new; how = Libsvm::SvmParameter.new; how.cache_size = 1; how.eps = 0.001; how.c = 10
        problem.set_examples([1, -1], [[1, 0, 1], [-1, 0, -1]].map { |one| Libsvm::Node.features(one) })
        model = Libsvm::Model.train(problem, how)
        exit [[1, 1, 1], [-1, 1, -1]].map { |one| model.predict(Libsvm::Node.features(*one)) } == [1, -1]'
    ;;
RProtoBuf)
    # Written as bytes, and read back
    Rscript -e 'library(RProtoBuf); one <- new(tutorial.Person, name = "Ada", id = 36); bytes <- serialize(one, NULL)
        back <- read(tutorial.Person, bytes); stopifnot(length(bytes) == 7, back$name == "Ada", back$id == 36)'
    ;;
RcppBigIntAlgos)
    Rscript -e 'library(RcppBigIntAlgos); both <- quadraticSieve(gmp::as.bigz("1000000016000000063"))
        stopifnot(sort(as.character(both)) == c("1000000007", "1000000009"))'
    ;;
chebpol)
    # A smooth function, taken from its values at 20 points
    Rscript -e 'library(chebpol); close <- ipol(function(x) exp(x), dims = 20, method = "chebyshev")
        at <- c(-0.7, 0.1, 0.9); stopifnot(all(abs(sapply(at, close) - exp(at)) < 1e-9))'
    ;;
Net::LibAsyncNS)
    perl -MSocket=:all -MNet::LibAsyncNS -e 'my $names = Net::LibAsyncNS->new(1);
        my $asked = $names->getaddrinfo("127.0.0.1", "80", { family => AF_INET, socktype => SOCK_STREAM });
        $names->wait(1) while !$names->isdone($asked); my ($error, @found) = $names->getaddrinfo_done($asked);
        my ($port, $at) = unpack_sockaddr_in($found[0]{addr}); exit !($error == 0 && $port == 80 && inet_ntoa($at) eq "127.0.0.1")'
    ;;
Time::Keeper::Business)
    # From Christmas Eve over Christmas, Boxing Day and its day in lieu, and a weekend
    perl -MTime::Keeper -MTime::Keeper::Business -e '
        my $london = Time::Keeper::Business->new(weekend => "en-GB", holidays => [ Time::Keeper::Business::Rule->uk ]);
        my $eve = Time::Keeper::Date->new(year => 2026, month => 12, day => 24);
        exit !($london->is_business_day($eve) && "" . $london->next_business_day($eve) eq "2026-12-29")'
    ;;
HDLRuby)
    # A counter in its language, simulated: ten steps from zero
    at=$(mktemp -d) && cd "$at" && cat >ten.rb <<'END'
system :ten do
    inner :clk
    [8].inner :q
    par(clk.posedge) { q <= q + 1 }
    timed do
        q <= 0
        clk <= 0
        !10.ns
        10.times do
            clk <= 1
            !10.ns
            clk <= 0
            !10.ns
        end
        hprint("q=", q, "\n")
    end
end
END
    said=$(timeout 60 "$(ruby -e 'puts Gem.bin_path("HDLRuby", "hdrcc")')" -S ten.rb out 2>&1)
    echo "$said"
    echo "$said" | grep -Eq 'q=(0*10|.*00001010)$'
    ;;
RcppAlgos)
    # Ways to take 5 of 50, more of them than a double counts, and the primes below 100
    Rscript -e 'library(RcppAlgos); stopifnot(comboCount(50, 5) == 2118760, length(primeSieve(100)) == 25)
        stopifnot(as.character(comboCount(100, 50)) == "100891344545564193334812497256", nrow(comboGeneral(6, 3)) == 20)'
    ;;
dicomr)
    # An image written deflated and read back, and one in JPEG that comes with it
    Rscript -e 'library(dicomr); image <- matrix(0:4095, 64, 64); file <- tempfile()
        write_dicom(dcm_set_pixel_data(dicom_dataset(Modality = "OT"), image), file, "1.2.840.10008.1.2.1.99")
        stopifnot(all(as.vector(dcm_pixel_array(read_dicom(file))) == as.vector(image)))
        echo <- read_dicom(system.file("extdata", "echo_synthetic.dcm", package = "dicomr"))
        print(dcm_transfer_syntax(echo)); stopifnot(length(unique(as.vector(dcm_pixel_array(echo)))) > 10)'
    ;;
LCMCR)
    # Its own example, shorter: how many were killed in Kosovo, of the 4,400 that are in some list
    Rscript -e 'library(LCMCR); data(kosovo_aggregate)
        one <- lcmCR(captures = kosovo_aggregate, K = 10, seed = 7, buffer_size = 1000, thinning = 10, verbose = FALSE)
        n <- lcmCR_PostSampl(one, burnin = 1000, samples = 100, thinning = 10, output = FALSE)
        print(quantile(n)); stopifnot(length(n) == 100, median(n) > 4400, median(n) < 40000)'
    ;;
X11::Xlib)
    # What needs no screen: the names and the characters of keys
    perl -MX11::Xlib=:all -e 'exit !(XStringToKeysym("Return") == 0xFF0D && XKeysymToString(0x61) eq "a"
        && codepoint_to_keysym(0xE7) == 0xE7 && keysym_to_codepoint(0x1000416) == 0x416)'
    ;;
Conf::Libconfig)
    perl -MConf::Libconfig -e 'my $conf = Conf::Libconfig->new;
        $conf->read_string(q(app: { name = "ada"; ports = [80, 443]; };)) or die;
        exit !($conf->value("app.name") eq "ada" && "@{$conf->fetch_array(q(app.ports))}" eq "80 443")'
    ;;
scout_apm)
    # What it compiles: the count of the objects made, and the memory in use. The rest wants Rails and the account of its service
    ruby -e 'require "scout_apm"; count = ScoutApm::Instruments::Allocations
        before = count.count; 1000.times { Object.new }; counted = count.count - before
        exit counted >= 1000 && Process.rusage.maxrss > 0'
    ;;
PoissonBinomial)
    # Three coins of different weight: none, one, two or three heads
    Rscript -e 'library(PoissonBinomial); got <- dpbinom(0:3, c(0.1, 0.5, 0.8))
        stopifnot(all(abs(got - c(0.09, 0.46, 0.41, 0.04)) < 1e-12))'
    ;;
ieeeround)
    Rscript -e 'library(ieeeround); by <- as.numeric("5"); fesetround(FE.UPWARD); up <- 1 / by
        fesetround(FE.DOWNWARD); down <- 1 / by; fesetround(FE.TONEAREST); stopifnot(up > down, up - down < 1e-16)'
    ;;
vcfppR)
    # The genotypes of a part of a chromosome, from a compressed file with an index that comes with it
    Rscript -e 'library(vcfppR); file <- system.file("extdata", "raw.gt.vcf.gz", package = "vcfppR")
        got <- vcftable(file, "chr21:1-5050000", vartype = "snps"); str(got)
        stopifnot(length(got$pos) > 0, all(got$pos <= 5050000), nrow(got$gt) == length(got$pos))'
    ;;
Context::Vars)
    # A callback sees the value of the moment when it was wrapped
    perl -e 'use strict; use Context::Vars q{$now}; $now = "one"; my $later = Context::Vars->wrap(sub { $now })
        ; $now = "two"; exit !($later->() eq "one" && $now eq "two")'
    ;;
Gtk2::TrayIcon)
    # Without a screen, that this system has not: its class is made, and is one of GTK
    perl -e 'use Gtk2; use Gtk2::TrayIcon; exit !(Gtk2::TrayIcon->isa("Gtk2::Plug") && defined &Gtk2::TrayIcon::new
        && Gtk2->CHECK_VERSION(2, 24, 0))'
    ;;
rapidyaml_rb)
    ruby -e 'require "rapidyaml_rb"; one = { "name" => "ada", "ports" => [80, 443] }
        exit RapidyamlRb.load("name: ada\nports: [80, 443]\n") == one && RapidyamlRb.load(RapidyamlRb.dump(one)) == one'
    ;;
qqconf)
    # A band for the sorted values of a hundred draws: its two limits rise, and the median is between them
    Rscript -e 'library(qqconf); got <- get_bounds_two_sided(alpha = 0.05, n = 100); low <- got$lower_bound
        high <- got$upper_bound; stopifnot(length(low) == 100, all(diff(low) > 0), all(diff(high) > 0),
            all(low < qbeta(0.5, 1:100, 100:1)), all(high > qbeta(0.5, 1:100, 100:1)))'
    ;;
rcdd)
    # The corners of a triangle, from the inequalities that describe it, in exact numbers
    Rscript -e 'library(rcdd); got <- scdd(makeH(-diag(3), rep(0, 3), rep(1, 3), 1))$output; print(got)
        stopifnot(nrow(got) == 3, all(rowSums(got[, 3:5]) == 1), all(colSums(got[, 3:5]) == 1))'
    ;;
hSDM)
    # It finds again what the data were made with
    Rscript -e 'library(hSDM); set.seed(1); x <- rnorm(400); n <- rep(5, 400); y <- rbinom(400, n, plogis(-1 + x))
        got <- hSDM.binomial(presences = y, trials = n, suitability = ~x, data = data.frame(x), burnin = 1000,
            mcmc = 1000, thin = 1, beta.start = 0, mubeta = 0, Vbeta = 1e6, seed = 1, verbose = 0)
        stopifnot(all(abs(colMeans(got$mcmc)[1:2] - c(-1, 1)) < 0.3))'
    ;;
Layout::Flex)
    # Three boxes of a row, one of them growing into what is left
    perl -e 'use Layout::Flex; my @got = Layout::Flex->compute(main_size => 300, cross_size => 50, items =>
        [{ basis => 80 }, { basis => 50, grow => 1 }, { basis => 60 }]);
        exit !(@got == 3 && abs($got[1][0] - 80) < 0.01 && abs($got[1][2] - 160) < 0.01 && abs($got[2][0] - 240) < 0.01)'
    ;;
Punk::Feed)
    # An application with one entry, and the feed that it makes of it
    perl -e 'package Site; use Punk; use Punk::Plugin::Feed; host "https://example.com"; plugin "Feed" => { title => "One" };
        feed sub { ({ loc => "/p/1", title => "Salt & sea", updated => "2019-03-04T05:06:07Z" }) }; package main;
        Site->to_app; my $got = Punk::Plugin::Feed::_doc(Site->punk_app, undef, "atom"); print $got;
        exit !($got =~ m{<title>Salt &amp; sea</title>} && $got =~ m{<id>https://example.com/p/1</id>})'
    ;;
git_miner)
    # Only what it compiles, the SHA-1 of its miner: to mine it changes the last commit of a repository, with git
    ruby -e 'require "git_miner"; got = GitMiner::Engine::CExtensionEngine.allocate.sha1("abc")
        exit got == "a9993e364706816aba3e25717850c26c9cd0d89d"'
    ;;
RNetCDF)
    # A file with one variable and its unit, written and read again
    Rscript -e 'library(RNetCDF); path <- tempfile(); nc <- create.nc(path); dim.def.nc(nc, "x", 3)
        var.def.nc(nc, "depth", "NC_DOUBLE", "x"); att.put.nc(nc, "depth", "units", "NC_CHAR", "m")
        var.put.nc(nc, "depth", c(1.5, 2.5, 4)); close.nc(nc); nc <- open.nc(path)
        stopifnot(all(var.get.nc(nc, "depth") == c(1.5, 2.5, 4)), att.get.nc(nc, "depth", "units") == "m")'
    ;;
KSgeneral)
    # With one draw the distance is the larger of u and 1 - u, so it passes 0.7 with a probability of 0.6
    Rscript -e 'library(KSgeneral); stopifnot(abs(cont_ks_c_cdf(0.7, 1) - 0.6) < 1e-8)
        set.seed(1); x <- rnorm(50); stopifnot(abs(cont_ks_test(x, "pnorm")$p.value - ks.test(x, "pnorm")$p.value) < 1e-6)'
    ;;
showtext)
    # It draws the letters itself: a PDF has text without it, and none with it
    Rscript -e 'library(showtext); drawn <- function(own) { path <- tempfile(); pdf(path, compress = FALSE)
        if (own) showtext_begin(); plot.new(); text(0.5, 0.5, "Salt", family = if (own) "wqy-microhei" else "")
        if (own) showtext_end(); dev.off(); any(grepl("T[jJ]$", readLines(path, warn = FALSE), useBytes = TRUE)) }
        stopifnot(drawn(FALSE), !drawn(TRUE))'
    ;;
EAV::XS)
    perl -e 'use EAV::XS; my $eav = EAV::XS->new(); exit !($eav->is_email("valid\@example.com") && !$eav->is_email("a b\@example.com")
        && !$eav->is_email("nobody") && length $eav->get_error())'
    ;;
Linux::NFTables)
    # It reads a whole command, and tells a wrong one, without changing the rules of the kernel
    perl -e 'use Linux::NFTables; my $nft = Linux::NFTables->new()->set_dry_run(1);
        my $wrong = !eval { $nft->run_cmd("add nonsense here"); 1 }; exit !($wrong && "$@" =~ /syntax error/)'
    ;;
exec_trace)
    # A method that calls another three times, and the count that it gives. It sees only what is in a file
    traced=$(mktemp)
    cat >"$traced" <<'RUBY'
require "exec_trace"
def one = 6 * 7
def two = 3.times { one }
flat = ->(frame) { [frame[1]] + frame[3].flat_map(&flat) }
exit exec_trace { two }.flat_map(&flat).include?(3)
RUBY
    ruby "$traced"
    ;;
writexl)
    # A sheet with one word and one number, which are in the file that it writes
    Rscript -e 'library(writexl); path <- write_xlsx(data.frame(name = "Salt", size = 42.5), tempfile(fileext = ".xlsx"))
        folder <- tempfile(); unzip(path, exdir = folder); parts <- list.files(folder, "xml$", recursive = TRUE, full.names = TRUE)
        said <- paste(unlist(lapply(parts, readLines, warn = FALSE)), collapse = ""); stopifnot(grepl("Salt", said), grepl("42.5", said))'
    ;;
arrangements)
    Rscript -e 'library(arrangements); stopifnot(nrow(combinations(5, 2)) == 10, nrow(permutations(4)) == 24,
        npartitions(100) == 190569292, as.character(npermutations(25, bigz = TRUE)) == "15511210043330985984000000")'
    ;;
Rpoppler)
    # It reads the text of a page that R has just drawn
    Rscript -e 'library(Rpoppler); path <- tempfile(fileext = ".pdf"); pdf(path, title = "One"); plot.new()
        text(0.5, 0.5, "Salt and sea"); invisible(dev.off()); stopifnot(grepl("Salt and sea", paste(PDF_text(path), collapse = " ")),
            PDF_info(path)$Pages == 1)'
    ;;
Alien::sqlite)
    # A program in C is compiled with what it says, and asks SQLite for a sum
    folder=$(mktemp -d)
    cat >"$folder/sum.c" <<'C'
#include <sqlite3.h>
int main(void) {
    sqlite3 *db; sqlite3_stmt *row;
    if (sqlite3_open(":memory:", &db) || sqlite3_prepare_v2(db, "select 40 + 2", -1, &row, 0)) return 1;
    return !(sqlite3_step(row) == SQLITE_ROW && sqlite3_column_int(row, 0) == 42);
}
C
    cc $(perl -MAlien::sqlite -e 'print Alien::sqlite->cflags') "$folder/sum.c" -o "$folder/sum" \
        $(perl -MAlien::sqlite -e 'print Alien::sqlite->libs') &&
        LD_LIBRARY_PATH=$(perl -MAlien::sqlite -e 'print Alien::sqlite->dist_dir // ""')/lib "$folder/sum"
    ;;
Net::Libwebsockets)
    # A server of a few lines says one word and closes. The module takes its loop from AnyEvent or IO::Async
    perl -e 'use strict; use IO::Socket::INET; use Digest::SHA "sha1_base64"; use Net::Libwebsockets::WebSocket::Client;
        my $door = IO::Socket::INET->new(Listen => 1, LocalAddr => "127.0.0.1") or die; my $port = $door->sockport;
        my $pid = fork; if (!$pid) { alarm 15; my $c = $door->accept; my $key;
            while (<$c>) { $key = $1 if /^Sec-WebSocket-Key:\s*(\S+)/i; last if /^\r?\n$/ }
            my $yes = sha1_base64($key . "258EAFA5-E914-47DA-95CA-C5AB0DC85B11") . "=";
            print $c "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: $yes\r\n\r\n";
            $c->flush; select undef, undef, undef, 0.3; print $c "\x81\x04Salt"; $c->flush; select undef, undef, undef, 0.3;
            print $c "\x88\x02\x03\xe8"; $c->flush; sysread $c, my $last, 99; close $c; exit }
        alarm 15; my $got = ""; my ($event, $run, $stop);
        if (eval { require AnyEvent; 1 }) { my $cv = AnyEvent->condvar; ($event, $run, $stop) = ("AnyEvent", sub { $cv->recv }, sub { $cv->send }) }
        else { require IO::Async::Loop; my $loop = IO::Async::Loop->new; ($event, $run, $stop) = (["IOAsync", $loop], sub { $loop->run }, sub { $loop->stop }) }
        my $done = Net::Libwebsockets::WebSocket::Client::connect(url => "ws://127.0.0.1:$port/", event => $event,
            on_ready => sub { $_[0]->on_text(sub { $got .= $_[0] }) });
        my $end = $done->then(sub { $stop->() }, sub { warn "@_"; $stop->() }); $run->(); kill 9, $pid; exit($got ne "Salt")'
    ;;
iou)
    # The kernel waits for it, and says which of its orders ended
    ruby -e 'require "iou"; ring = IOU::Ring.new; id = ring.prep_timeout(interval: 0.05); ring.submit
        got = ring.wait_for_completion; exit got[:id] == id && got[:op] == :timeout'
    ;;
RMySQL)
    # A few lines speak the protocol of MySQL on a socket, and answer 42 to every question
    door=$(mktemp -d)/door
    perl -e 'use strict; use IO::Socket::UNIX; my $door = IO::Socket::UNIX->new(Local => $ARGV[0], Listen => 1) or die; alarm 30;
        my $c = $door->accept; binmode $c; $c->autoflush(1); my $seq = 0;
        sub say_it { print $c substr(pack("V", length $_[0]), 0, 3), chr($seq++), $_[0] }
        sub hear { read($c, my $head, 4) == 4 or exit; $seq = ord(substr $head, 3) + 1; read $c, my $said, unpack("V", substr($head, 0, 3) . "\0"); $said }
        my ($fine, $end, $able) = ("\0\0\0\2\0\0\0", "\xfe\0\0\2\0", 0x8a20d);
        say_it("\x0a8.0.0\0" . pack("V", 1) . "12345678\0" . pack("v C v v C", $able & 0xffff, 33, 2, $able >> 16, 21) . "\0" x 10 . "123456789012\0mysql_native_password\0");
        hear(); say_it($fine);
        while (1) { my $said = hear(); exit if $said =~ /^\x01/; if ($said !~ /^\x03\s*select/i) { say_it($fine); next }
            say_it("\1"); say_it("\3def\0\0\0\1n\0\x0c" . pack("v V C v C v", 33, 11, 3, 0, 0, 0)); say_it($end); say_it("\x0242"); say_it($end) }' "$door" &
    sleep 1
    Rscript -e 'library(RMySQL); db <- dbConnect(MySQL(), user = "one", password = "two", host = "localhost", unix.socket = commandArgs(TRUE))
        stopifnot(dbGetQuery(db, "select 40 + 2 as n")$n == 42, dbEscapeStrings(db, "it\x27s") == "it\\\x27s")' "$door"
    ;;
cld3)
    Rscript -e 'library(cld3); stopifnot(identical(detect_language(c("To be or not to be, that is the question that he asks.",
        "O navio chegou ao porto ontem, e a tripulação foi para casa dormir.", "Das Schiff ist gestern im Hafen angekommen.")), c("en", "pt", "de")))'
    ;;
survSNP)
    # More people give more power, and the shares of Hardy and Weinberg are known
    Rscript -e 'library(survSNP); power <- function(n) sim.snp.expsurv.power(1.5, B = 0, n = n, raf = 0.2, erate = 0.7, pilm = 0.5, lm = 1,
        model = "additive", test = "additive", alpha = 0.05)$pow0
        stopifnot(all.equal(sort(as.numeric(hwe(0.1))), c(0.01, 0.18, 0.81)), power(100) > 0.05, power(400) > power(100), power(400) <= 1)'
    ;;
Punk::MCP)
    # A server with one tool, and the sum that it gives when it is called by the protocol
    perl -e 'package Shop::Controller::T; sub sum { my ($c) = @_; return { sum => $c->param("a") + $c->param("b") } }
        package Shop; use Punk; use Punk::Plugin::MCP; plugin "MCP" => { session => 0 }; mcp tool => sum => "T#sum";
        package main; use Punk::Test; use JSON::PP; use POSIX (); my $t = Punk::Test->new("Shop");
        $t->post_ok("/mcp", body => encode_json({ jsonrpc => "2.0", id => 1, method => "tools/call", params => { name => "sum", arguments => { a => 40, b => 2 } } }),
            type => "application/json", headers => { Accept => "application/json, text/event-stream", "MCP-Protocol-Version" => "2025-11-25" });
        my $said = $t->body; $said =~ s/^.*?data: //s if $said !~ /^\{/; POSIX::_exit(decode_json($said)->{result}{structuredContent}{sum} != 42)'
    ;;
Archive::Ar::Libarchive)
    # It reads a library of ar, and ar reads what it writes
    folder=$(mktemp -d) && cd "$folder" && echo Salt >one.txt && echo Sea >two.txt && ar rc first.a one.txt two.txt &&
        perl -MArchive::Ar::Libarchive -e 'my $ar = Archive::Ar::Libarchive->new("first.a"); die unless $ar->get_content("one.txt")->{data} eq "Salt\n";
            $ar->remove("two.txt"); $ar->add_data("three.txt", "Sand\n"); $ar->write("second.a") or die' &&
        [ "$(ar p second.a three.txt)" = Sand ] && ! ar t second.a | grep -q two.txt
    ;;
systemd-journal)
    # The journal that it brings for its own tests, read from the first entry to the last
    ruby -e 'require "systemd/journal"; file = File.join(Gem.loaded_specs["systemd-journal"].full_gem_path, "spec/fixtures/test.journal")
        said = Systemd::Journal.new(file: file).map { |entry| entry.message }; exit said.size > 10 && said.compact.size > 10 && Systemd::Id128.random.size == 32'
    ;;
devEMF)
    # A drawing with a word in it, in a file that begins as an EMF does
    Rscript -e 'library(devEMF); path <- tempfile(fileext = ".emf"); emf(path); plot(1:3, main = "Salt"); invisible(dev.off())
        said <- readBin(path, "raw", file.size(path)); stopifnot(identical(as.integer(said[1:4]), c(1L, 0L, 0L, 0L)),
            rawToChar(said[41:44]) == " EMF", length(said) > 1000)'
    ;;
PoissonMultinomial)
    # Two trials and three ends: what it gives is what is worked out by hand, and all of it is 1
    Rscript -e 'library(PoissonMultinomial); p <- matrix(c(.1, .2, .7, .3, .3, .4), nrow = 2, byrow = TRUE)
        stopifnot(all.equal(as.numeric(dpmd(p, xmat = c(2, 0, 0))), .03), all.equal(as.numeric(dpmd(p, xmat = c(1, 1, 0))), .1 * .3 + .2 * .3),
            all.equal(sum(dpmd(p)), 1))'
    ;;
mixture)
    # Two clouds of points far from each other are two groups
    Rscript -e 'library(mixture); set.seed(1); x <- rbind(matrix(rnorm(120), 60), matrix(rnorm(120, 9), 60))
        found <- gpcm(x, G = 2, mnames = "VVV", start = 2)$map
        stopifnot(length(found) == 120, length(unique(found[1:60])) == 1, length(unique(found[61:120])) == 1, found[1] != found[120])'
    ;;
Tie::OrderedHash)
    perl -MTie::OrderedHash -e 'tie my %h, "Tie::OrderedHash"; $h{$_} = ord for qw(z a m); delete $h{a}; $h{b} = 1;
        my $o = Tie::OrderedHash->new(one => 1, two => 2); $o->Push(three => 3); my ($k, $v) = $o->Pop;
        exit !(join(",", keys %h) eq "z,m,b" && "$k$v" eq "three3" && join(",", $o->Keys) eq "one,two")'
    ;;
Tree::RB::XS)
    perl -MTree::RB::XS=:get -e 'my $t = Tree::RB::XS->new; $t->put($_ => ord) for qw(z m a); $t->delete("z"); $t->put(k => 5);
        exit !($t->get("k") == 5 && $t->get_node("b", GET_GE)->key eq "k" && $t->max_node->key eq "m" && $t->max_node->index == 2)'
    ;;
ruby-pcap)
    # A file with one packet of UDP, written here, and what it says of it
    ruby -e 'require "pcap"; said = "Salt"; udp = [5353, 53, 8 + said.size, 0].pack("n4") + said
        ip = [0x45, 0, 20 + udp.size, 1, 0, 64, 17, 0, 10, 0, 0, 1, 10, 0, 0, 2].pack("CCnnnCCnC8"); all = "\0" * 12 + [0x800].pack("n") + ip + udp
        path = "/tmp/one-#{$$}.pcap"; File.binwrite(path, [0xa1b2c3d4, 2, 4, 0, 0, 65535, 1].pack("LSSlLLL") + [1, 0, all.size, all.size].pack("L4") + all)
        found = []; file = Pcap::Capture.open_offline(path); file.setfilter("udp port 53"); file.each_packet { |one| found << one }; one = found[0]
        exit found.size == 1 && one.udp? && one.sport == 5353 && one.dport == 53 && one.src.to_num_s == "10.0.0.1" && one.udp_data == "Salt"'
    ;;
GPBayes)
    # Two functions whose values are in any table, and the Matern that is an exponential
    Rscript -e 'library(GPBayes); d <- matrix(c(0, 1, 1, 0), 2)
        stopifnot(all.equal(as.numeric(BesselK(.5, 2)), sqrt(pi / 4) * exp(-2)), abs(HypergU(1, 1, 1) - .596347) < 1e-5,
            all.equal(as.numeric(matern(d, .5, .5)), as.numeric(exp(-d / .5))))'
    ;;
rnetcarto)
    # Two rings of four that one line joins are two modules
    Rscript -e 'library(rnetcarto); a <- matrix(0, 8, 8, dimnames = list(letters[1:8], letters[1:8]))
        a[1:4, 1:4] <- 1; a[5:8, 5:8] <- 1; a[1, 5] <- a[5, 1] <- 1; diag(a) <- 0; a[lower.tri(a)] <- 0
        said <- netcarto(a, seed = 1L); of <- setNames(said[[1]]$module, said[[1]]$name)
        stopifnot(length(unique(of[letters[1:4]])) == 1, length(unique(of[letters[5:8]])) == 1, of["a"] != of["e"], said[[2]] > .3)'
    ;;
IntegMultiReg)
    # The fit of its own manual, with its own data, and a prediction from it
    Rscript -e 'library(IntegMultiReg); data("simIMR"); fit <- imr(platform_data_list = simIMR$platforms, outcome = simIMR$outcome,
            cov = simIMR$covariates, type_outcome = "binary", nu = c(-4, -3, -4), sample_mcmc = c(200, 100), ssize = 5, seed = 1)
        said <- coef(fit); all <- unlist(lapply(said, as.numeric)); stopifnot(inherits(fit, "imr"), length(said) == 3, ncol(said[[1]]) == 20,
            all(all >= 0 & all <= 1), max(all) > min(all))'
    ;;
re::engine::PCRE2)
    # The pattern of its manual, in an object that says that it is of PCRE2, and not of Perl's own engine
    perl -e 'use re::engine::PCRE2; my $q = qr/(?<=Hello|Hi), (world)/; exit !("Hello, world" =~ $q && $1 eq "world" && "Ho, world" !~ $q
        && ref($q) eq "re::engine::PCRE2" && join("|", "a1b22" =~ /(\d+)/g) eq "1|22")'
    ;;
ClamAV::Clamd)
    # Against a few lines that answer as clamd does: one file is clean, and one has a signature
    perl -MClamAV::Clamd -MIO::Socket::UNIX -e 'my $at = "/tmp/clamd-$$"; my $s = IO::Socket::UNIX->new(Local => $at, Listen => 5) or die;
        my $kid = fork; if (!$kid) { while (my $c = $s->accept) { my $b = ""; while (1) { sysread($c, $b, 65536, length $b) or last;
            if ($b =~ /^zPING\0/) { syswrite $c, "PONG\0"; last }
            if ($b =~ /^zINSTREAM\0(.*)\0\0\0\0$/s) { syswrite $c, ($1 =~ /Salt/ ? "stream: Salt-Test FOUND\0" : "stream: OK\0"); last } } close $c } exit }
        my $d = ClamAV::Clamd->new(socket => $at); my $ok = $d->ping; my $clean = $d->scan("water"); my $bad = $d->scan("Salt in it");
        kill 9, $kid; unlink $at; exit !($ok && $clean->is_clean && $bad->is_infected && $bad->signature eq "Salt-Test")'
    ;;
oga)
    ruby -e 'require "oga"; d = Oga.parse_xml("<a><b n=\"1\">Salt</b><b n=\"2\">Water &amp; ice</b></a>"); h = Oga.parse_html("<p>One<p>Two")
        exit d.xpath("a/b[@n=\"2\"]").text == "Water & ice" && d.css("b").size == 2 && h.css("p").map(&:text) == %w[One Two]'
    ;;
rmatio)
    # A matrix in the test file of an older version that it brings, and a file of ours that is written, compressed, and read again
    Rscript -e 'library(rmatio); at <- tempfile(fileext = ".mat"); m <- matrix(c(1.5, 2, 3, 4, 5, 6), 2)
        write.mat(list(m = m, word = "Salt", n = 1:5), filename = at); said <- read.mat(at)
        old <- read.mat(system.file("extdata/matio_test_cases_v4_be.mat", package = "rmatio"))
        stopifnot(all.equal(said$m, m), said$word == "Salt", as.integer(said$n) == 1:5, all.equal(old$var1, matrix(as.numeric(1:20), 4)),
            rawToChar(readBin(at, "raw", 6)) == "MATLAB")'
    ;;
zuhttp)
    # A server of a few lines on this machine gets what is posted, and its answer is read, its status and its JSON
    perl -MIO::Socket::INET -e 'my $s = IO::Socket::INET->new(LocalAddr => "127.0.0.1", Listen => 5) or die; my $port = $s->sockport;
        my $kid = fork; if (!$kid) { while (my $c = $s->accept) { my $b = ""; while ($b !~ /\r\n\r\n/) { sysread($c, $b, 65536, length $b) or last }
            my ($n) = $b =~ /content-length: (\d+)/i; $n ||= 0; while (length($b) - index($b, "\r\n\r\n") - 4 < $n) { sysread($c, $b, 65536, length $b) or last }
            my ($code, $say) = $b =~ m{^POST /salt} && $b =~ /"salt":\s*\[?2/ ? ("201 Created", "{\"got\":\"Salt\",\"n\":[1,2,3]}") : ("404 Not Found", "{}");
            syswrite $c, "HTTP/1.1 $code\r\nContent-Type: application/json\r\nContent-Length: " . length($say) . "\r\nConnection: close\r\n\r\n$say"; close $c } exit }
        my $bad = system("Rscript", "-e", "library(zuhttp); r <- zu_post(\"http://127.0.0.1:$port/salt\", json = list(salt = 2))
            said <- zu_resp_json(r); none <- tryCatch(zu_get(\"http://127.0.0.1:$port/none\"), error = function(e) \"refused\")
            stopifnot(zu_resp_status(r) == 201, said\$got == \"Salt\", unlist(said\$n) == 1:3, identical(none, \"refused\"), nzchar(zu_tls_backend()[[1]]))");
        kill 9, $kid; exit($bad ? 1 : 0)'
    ;;
rzmq)
    # An object of R goes from one socket to another over TCP, and comes out the same
    Rscript -e 'library(rzmq); all <- init.context(); a <- init.socket(all, "ZMQ_PULL"); b <- init.socket(all, "ZMQ_PUSH")
        set.rcv.timeout(a, 5000L); bind.socket(a, "tcp://127.0.0.1:*"); connect.socket(b, get.last.endpoint(a))
        send.socket(b, list(word = "Salt", n = 1:3)); stopifnot(identical(receive.socket(a), list(word = "Salt", n = 1:3)))'
    ;;
Game::RoyalUr)
    # Two games of one seed are the same game to the end, and a move that is not allowed is refused
    perl -MGame::RoyalUr -e 'sub one { my $g = Game::RoyalUr->new(seed => $_[0]); die if $g->play("a1-h9"); my $n = 0;
            until ($g->is_over) { my @m = $g->legal; $g->play($m[0]) or die; die if ++$n > 5000 } return ($g->result->winner, $g->to_record) }
        my @a = one("Salt"); my @b = one("Salt"); my @c = one("Water");
        exit !($a[0] =~ /^(light|dark)$/ && $a[1] eq $b[1] && $a[1] ne $c[1] && $a[1] =~ /rules finkel/)'
    ;;
Game::Senet)
    perl -MGame::Senet -e 'sub one { my $g = Game::Senet->new(seed => $_[0]); die if $g->play("99-100"); my $n = 0;
            until ($g->is_over) { my @m = $g->legal; $g->play($m[0]) or die; die if ++$n > 5000 } return ($g->result->winner, $g->to_record) }
        my @a = one("Salt"); my @b = one("Salt"); my @c = one("Water");
        exit !($a[0] =~ /^(light|dark)$/ && $a[1] eq $b[1] && $a[1] ne $c[1])'
    ;;
taglib-simple)
    # A second of silence in a WAV that is made here: its length is read, and a title that is written is there again
    ruby -e 'require "taglib_simple"; at = "/tmp/tag-#{$$}.wav"; data = "\0" * 16000
        File.binwrite(at, "RIFF" + [36 + data.size].pack("V") + "WAVEfmt " + [16, 1, 1, 8000, 16000, 2, 16].pack("VvvVVvv") + "data" + [data.size].pack("V") + data)
        TagLib::MediaFile.open(at) { |one| one.title = "Salt"; one["ARTIST"] = "Water"; one.save! }
        said = TagLib::MediaFile.read(at, audio_properties: :average); long = said.audio_properties.audio_length; File.delete(at)
        exit said.title == "Salt" && said["ARTIST"] == "Water" && long == 1000'
    ;;
RQuantLib)
    # The price of an option, and what it says of the volatility when it is given back
    Rscript -e 'library(RQuantLib); one <- EuropeanOption("call", 100, 100, 0.01, 0.03, 0.5, 0.4)
        back <- EuropeanOptionImpliedVolatility("call", one$value, 100, 100, 0.01, 0.03, 0.5, 0.2)
        stopifnot(abs(one$value - 11.6365) < 1e-3, abs(back - 0.4) < 1e-3)'
    ;;
RcppMeCab)
    # With any dictionary that is here: "a cat ate a fish" comes back whole, in more than one word, each with what it is
    LC_ALL=C.UTF-8 Rscript -e 'library(RcppMeCab); said <- "\u732b\u304c\u9b5a\u3092\u98df\u3079\u305f"; found <- unlist(pos(said))
        words <- sub("/[^/]*$", "", found); stopifnot(length(words) > 1, paste(words, collapse = "") == said, grepl("/.", found))'
    ;;
RcppCWB)
    # The corpus that it brings is searched by its words and by its query language
    Rscript -e 'library(RcppCWB); use_tmp_registry(); at <- get_tmp_registry()
        ids <- cl_regex2id("REUTERS", "word", "[oO]il", at); first <- cl_cpos2str("REUTERS", "word", at, 0L:3L)
        if (!cqp_is_initialized()) cqp_initialize(at); cqp_query("REUTERS", query = "\"crude\" \"oil\";"); all <- cqp_dump_subcorpus("REUTERS")
        second <- cl_cpos2str("REUTERS", "word", at, all[, 2])
        stopifnot(ids == c(15L, 306L), first == c("Diamond", "Shamrock", "Corp", "said"), nrow(all) > 0, second == "oil")'
    ;;
Gtk2::Spell)
    # It wants a screen, and nobody was asked for one: the check installs its own, which brings nothing of GTK or of spelling
    command -v Xvfb >/dev/null || { apt-get update -q; apt-get install -y --no-install-recommends xvfb; } >/dev/null 2>&1
    rm -f /tmp/.X97-lock /tmp/.X11-unix/X97
    Xvfb :97 -screen 0 640x480x24 >/dev/null 2>&1 & screen=$!
    for _ in $(seq 20); do [ -S /tmp/.X11-unix/X97 ] && break; sleep 1; done
    DISPLAY=:97 perl -e 'use Gtk2 -init; use Gtk2::Spell; my $v = Gtk2::TextView->new; my $s = Gtk2::Spell->new_attach($v, "en") or die;
        $v->get_buffer->set_text("Salt and wattrr"); $s->recheck_all; my $again = Gtk2::Spell->get_from_text_view($v) or die; $s->detach;
        exit !(!Gtk2::Spell->get_from_text_view($v))'
    code=$?; kill $screen; wait $screen; exit $code
    ;;
PDF::Make)
    # A page is written to a file, and its words are read back from it
    perl -MPDF::Make -MPDF::Make::Parser -MPDF::Make::Extract -e 'my $at = "/tmp/page-$$.pdf"; my $d = PDF::Make::Document->new; my $p = $d->add_page(612, 792);
        $p->add_std14_font("F1", 0); $p->set_content("BT /F1 24 Tf 72 720 Td (Salt and water) Tj ET"); $d->to_file($at);
        open my $f, "<:raw", $at or die; read $f, my $head, 5; my $said = PDF::Make::Extract->extract(PDF::Make::Parser->from_file($at), 0);
        unlink $at; exit !($head eq "%PDF-" && $said =~ /Salt and water/)'
    ;;
ridge)
    # Its program in C, with GSL, reads two files and fits them, and the one in R comes to the same with the same numbers
    Rscript -e 'library(ridge); set.seed(1); x <- matrix(rbinom(600, 2, 0.4), 100, dimnames = list(NULL, paste0("SNP", 1:6)))
        y <- as.vector(x %*% c(1, 0, -2, 0, 0.5, 0) + rnorm(100)); at <- tempfile(); to <- tempfile()
        write.table(x, at, row.names = FALSE, quote = FALSE); write.table(y, to, row.names = FALSE, col.names = FALSE)
        one <- linearRidgeGenotypes(genotypesfilename = at, phenotypesfilename = to, lambda = 0.1)
        two <- coef(linearRidge(y ~ ., data = data.frame(y = y, x), lambda = 0.1)); print(cbind(one, two))
        stopifnot(nrow(one) == 7, abs(one[["B"]] - two) < 1e-3)'
    ;;
cTMed)
    # The effect of x on y after one unit of time is a cell of the exponential of the matrix, which R adds up by itself here
    Rscript -e 'library(cTMed); phi <- matrix(c(-0.357, 0.771, -0.450, 0, -0.511, 0.729, 0, 0, -0.693), 3)
        colnames(phi) <- rownames(phi) <- c("x", "m", "y"); said <- Med(phi = phi, delta_t = 1, from = "x", to = "y", med = "m")$output
        term <- all <- diag(3); for (k in 1:40) { term <- term %*% phi / k; all <- all + term }
        stopifnot(abs(said[1, "total"] - all[3, 1]) < 1e-8, abs(said[1, "total"] - said[1, "direct"] - said[1, "indirect"]) < 1e-8)'
    ;;
cppRouting)
    # From 0 to 5 by 3, 1 and 4: 2 + 4 + 3 + 6 of time, and 3 + 5 + 7 + 7 of distance
    Rscript -e 'library(cppRouting); e <- data.frame(a = c(0,0,1,1,2,2,3,4,4), b = c(1,3,2,4,4,5,1,3,5), cost = c(9,2,11,3,5,12,4,1,6))
        g <- makegraph(e, directed = TRUE, aux = c(5,3,4,7,5,5,5,8,7)); way <- as.character(get_path_pair(g, from = 0, to = 5)[[1]])
        stopifnot(get_distance_pair(g, from = 0, to = 5) == 15, get_distance_pair(g, from = 0, to = 5, aggregate_aux = TRUE) == 22,
            setequal(way, c("0", "3", "1", "4", "5")))'
    ;;
Game::Go)
    # A white stone in the corner is taken by two black ones, and its place is empty again
    perl -MGame::Go -e 'my $g = Game::Go->new(size => 9, seed => "x" x 32); my ($b, $w) = (Game::Go::BLACK(), Game::Go::WHITE());
        my $all = @{ $g->legal($b) }; my $m;
        for ([$b, 1, 0], [$w, 0, 0], [$b, 0, 1]) { $m = $g->play($_->[0], $g->point($_->[1], $_->[2])); die if ref $m eq "Game::Go::Error" }
        exit !($all == 82 && $g->prisoners->{$b} == 1 && $g->board->stones($b) == 2 && $g->board->stones($w) == 0)'
    ;;
Func::Util)
    perl -MFunc::Util=memo,pipeline,uniq,dig,clamp,is_array,sum2 -e 1 2>/dev/null && exit 1 # a name that it does not have is refused
    perl -MFunc::Util=memo,pipeline,uniq,dig,clamp,is_array -e 'my $n = 0; my $twice = memo(sub { $n++; 2 * $_[0] });
        my $both = pipeline(2, sub { $_[0] + 1 }, sub { $_[0] * 10 }); my $deep = { a => { b => 7 } };
        exit !($twice->(4) == 8 && $twice->(4) == 8 && $n == 1 && $both == 30 && join(",", uniq(1, 1, 2, 3, 3)) eq "1,2,3"
            && dig($deep, "a", "b") == 7 && clamp(15, 0, 10) == 10 && is_array([]) && !is_array({}))'
    ;;
ed-precompiled_bcrypt_pbkdf)
    # The first vector of the tests of OpenBSD, where this function is from. The gem that comes built looks for a libruby
    # with a name that Debian does not give it
    ruby -e 'require "bcrypt_pbkdf"; said = BCryptPbkdf.key("password", "salt", 32, 4).unpack1("H*")
        exit said == "5bbf0cc293587f1c3635555c27796598d47e579071bf427e9d8fbe842aba34d9"'
    ;;
QF)
    # The distribution function of 2a + b, where a and b are squares of normal numbers, against a million of them
    Rscript -e 'library(QF); set.seed(1); m <- compute_MellinQF(c(2, 1), c(0, 0), eps = 1e-6, rho = 0.999)
        q <- 2 * rnorm(1e6)^2 + rnorm(1e6)^2; at <- c(1, 3, 8); p <- pQF(at, m); print(p)
        stopifnot(abs(p - ecdf(q)(at)) < 0.005, abs(qQF(p, m) - at) < 0.01)'
    ;;
bayescount)
    # It writes a model for JAGS, and JAGS finds the mean of the counts
    Rscript -e 'library(bayescount); set.seed(1); x <- rpois(60, 20)
        m <- count.model(data = x, model = "SP", call.jags = FALSE); library(runjags)
        said <- extend.jags(m, burnin = 1000, sample = 4000, silent.jags = TRUE); s <- summary(said); print(s)
        stopifnot(any(abs(s[, "Mean"] - mean(x)) < 1))'
    ;;
fCWTr)
    # The example of its manual: the strongest of the frequencies is that of the tone, 440 Hz
    Rscript -e 'library(fCWTr); x <- sin((1:5000) * 2 * pi * 440 / 44100)
        said <- fcwt(x, x_sample_freq = u(44.1, "kHz"), sigma = 5, freq_begin = u(50, "Hz"), freq_end = u(1000, "Hz"), n_freqs = 20)
        d <- as.data.frame(said); print(head(d)); by <- tapply(d$value, as.numeric(d$freq), mean, na.rm = TRUE)
        top <- as.numeric(names(which.max(by))); top <- if (top < 10) top * 1000 else top; print(top); stopifnot(abs(top - 440) < 60)'
    ;;
Prima::Cairo)
    # An image goes to Cairo, which paints it green, and comes back. It wants no screen
    perl -e 'use Prima::noX11; use Prima qw(Cairo); my $i = Prima::Image->create(width => 2, height => 2, type => im::bpp24, data => "\0" x 16);
        my $s = $i->to_cairo_surface; my $c = Cairo::Context->create($s); $c->set_source_rgb(0, 1, 0); $c->paint; $s->flush;
        my $b = $s->to_prima_image; my @p = unpack "C*", $b->data; exit !($p[0] == 0 && $p[1] == 255 && $p[2] == 0)'
    ;;
Alien::libhisto)
    # What it says to a compiler builds a program of C that counts
    at=$(mktemp -d) && cd "$at" && cat >a.c <<'END' &&
#include <histo/histo.h>
int main(void) {
    histo_t *h = histo_create_uniform(10, 0.0, 100.0, HISTO_FLAG_NONE);
    for (int i = 0; i < 7; i++) histo_fill(h, 50.0);
    return histo_num_entries(h) != 7;
}
END
        eval "cc a.c -o a $(perl -MAlien::libhisto -e 'print join " ", Alien::libhisto->cflags, Alien::libhisto->libs')" -lm &&
        LD_LIBRARY_PATH=$(perl -MAlien::libhisto -e 'print Alien::libhisto->dist_dir, "/lib"' 2>/dev/null) ./a
    ;;
convolver-light)
    ruby -e 'require "convolver-light"; c = Convolver.convolve(NArray[0.3, 0.4, 0.5], NArray[1.3, -0.5]).to_a; p c
        exit c.size == 2 && (c[0] - 0.19).abs < 1e-5 && (c[1] - 0.27).abs < 1e-5'
    ;;
geojsonR)
    # A line of two points is written as GeoJSON, and read again
    Rscript -e 'library(geojsonR); said <- TO_GeoJson$new()$LineString(list(c(100, 1.5), c(200, 2.5)), stringify = TRUE)
        text <- said$json_dump; print(text); back <- FROM_GeoJson(text); print(back)
        stopifnot(back$type == "LineString", all.equal(as.numeric(unlist(back$coordinates)), c(100, 200, 1.5, 2.5)) == TRUE
            || all.equal(as.numeric(unlist(back$coordinates)), c(100, 1.5, 200, 2.5)) == TRUE)'
    ;;
scModels)
    # The logarithm of the function of Kummer where that has a short form, (exp(x) - 1) / x, and the chances of all the counts, which are 1 in all
    Rscript -e 'library(scModels); x <- c(0.5, 1, 2); said <- as.numeric(chf_1F1(x, 1, 2)); print(said); all <- sum(dpb(0:200, 2, 3, 20)); print(all)
        stopifnot(abs(said - log((exp(x) - 1) / x)) < 1e-5, abs(all - 1) < 1e-6)'
    ;;
zucrypt)
    # The hash of "abc" that the standard gives, and a text that goes and comes back, but not where one byte of it was changed
    Rscript -e 'library(zucrypt); hash <- crypt_hex(crypt_sha256(charToRaw("abc"))); print(hash); key <- crypt_rand_bytes(32); text <- charToRaw("salt")
        kept <- crypt_aes_gcm_encrypt(text, key); back <- crypt_aes_gcm_decrypt(kept, key); kept[1] <- xor(kept[1], as.raw(1))
        bad <- tryCatch({ crypt_aes_gcm_decrypt(kept, key); "read" }, error = function(e) "refused"); print(bad)
        stopifnot(hash == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", identical(back, text), bad == "refused")'
    ;;
Unicode::ICU)
    # The library chooses the plural, and writes a number, as each language does
    perl -CS -MUnicode::ICU -MUnicode::ICU::MessageFormat -e 'my $f = Unicode::ICU::MessageFormat->new("en_US");
        my @said = map { $f->format("{0, plural, one {# file} other {# files}}", [$_]) } 1, 5;
        my $number = Unicode::ICU::MessageFormat->new("de_DE")->format("{0, number}", [1234.5]); print "@said $number\n";
        exit !("@said" eq "1 file 5 files" && $number eq "1.234,5")'
    ;;
Game::Shogi)
    # Thirty moves begin a game, and a pawn cannot go two steps
    perl -MGame::Shogi -e 'my $game = Game::Shogi->new; my $first = () = $game->legal; my $no = $game->play("7g7e"); my $yes = $game->play("7g7f");
        my $sfen = $game->sfen; print "$first $sfen\n"; exit !($first == 30 && $no && !$yes && $sfen =~ m{^lnsgkgsnl/1r5b1/ppppppppp/9/9/2P6/})'
    ;;
ipconverter)
    ruby -e 'require "ipconverter"; n = IpConverter.str_to_int("192.168.2.1"); back = IpConverter.int_to_str(n); p n, back
        wrong = begin; IpConverter.str_to_int("192.168.2"); rescue ArgumentError; :refused; end
        exit n == 3232236033 && back == "192.168.2.1" && wrong == :refused'
    ;;
RcppRedis)
    # A server that keeps what it is given: an object of R goes there and comes back as it was
    at=$(mktemp -d)
    perl -MIO::Socket::INET -e '
        my $at = IO::Socket::INET->new(Listen => 1, LocalAddr => "127.0.0.1") or die; open my $out, ">", "$ARGV[0]/new" or die;
        print $out $at->sockport; close $out; rename "$ARGV[0]/new", "$ARGV[0]/port"; alarm 60; my $one = $at->accept; my %kept;
        while (my $line = <$one>) { my ($n) = $line =~ /^\*(\d+)/ or next; my @said;
            for (1 .. $n) { my ($long) = <$one> =~ /^\$(\d+)/; read $one, my $word, $long; read $one, my $end, 2; push @said, $word }
            my $does = uc $said[0]; $kept{$said[1]} = $said[2] if $does eq "SET";
            print $one $does eq "GET" ? "\$" . length($kept{$said[1]}) . "\r\n$kept{$said[1]}\r\n" : $does eq "PING" ? "+PONG\r\n" : "+OK\r\n";
            $one->flush }' "$at" &
    for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$at/port" ] && break; sleep 0.5; done
    Rscript -e 'library(RcppRedis); port <- as.integer(readLines(commandArgs(TRUE), warn = FALSE)); r <- new(Redis, "127.0.0.1", port)
        kept <- list(a = 1:3, b = "salt"); r$set("one", kept); stopifnot(identical(r$get("one"), kept))' "$at/port"
    ;;
punycoder)
    # The name of the city as the DNS has it, and back
    Rscript -e 'library(punycoder); said <- puny_encode("m\u00fcnchen.de"); print(said)
        stopifnot(said == "xn--mnchen-3ya.de", enc2utf8(puny_decode(said)) == "m\u00fcnchen.de")'
    ;;
fRLR)
    # It fits a line for each column of X, and says what R says with its own
    Rscript -e 'library(fRLR); set.seed(1); X <- matrix(rnorm(150), 50, 3); Z <- matrix(rnorm(100), 50, 2); Y <- X[, 2] + rnorm(50)
        said <- as.data.frame(frlr1(X, Y, Z)); print(said); own <- sapply(1:3, function(i) summary(lm(Y ~ X[, i] + Z))$coefficients[2, 4])
        stopifnot(nrow(said) == 3, all.equal(as.numeric(said[[2]][order(said[[1]])]), own, tolerance = 1e-4))'
    ;;
Grpc::XS)
    # A server and a client of it in one program, as in its own test: the answer of one gets to the other
    timeout 60 perl -MGrpc::XS::Server -MGrpc::XS::Channel -MGrpc::XS::Call -MGrpc::XS::Timeval -MGrpc::Constants -e '
        delete @ENV{grep /https?_proxy/i, keys %ENV}; my $server = Grpc::XS::Server->new; my $port = $server->addHttp2Port("0.0.0.0:0");
        my $channel = Grpc::XS::Channel->new("localhost:$port"); $server->start;
        my $call = Grpc::XS::Call->new($channel, "salt", Grpc::XS::Timeval::infFuture());
        $call->startBatch(Grpc::Constants::GRPC_OP_SEND_INITIAL_METADATA() => {}, Grpc::Constants::GRPC_OP_SEND_CLOSE_FROM_CLIENT() => 1);
        my $asked = $server->requestCall; $asked->{call}->startBatch(Grpc::Constants::GRPC_OP_SEND_INITIAL_METADATA() => {},
            Grpc::Constants::GRPC_OP_SEND_STATUS_FROM_SERVER() => {metadata => {}, code => Grpc::Constants::GRPC_STATUS_OK(), details => "fine"},
            Grpc::Constants::GRPC_OP_RECV_CLOSE_ON_SERVER() => 1);
        my $said = $call->startBatch(Grpc::Constants::GRPC_OP_RECV_INITIAL_METADATA() => 1, Grpc::Constants::GRPC_OP_RECV_STATUS_ON_CLIENT() => 1);
        print "$asked->{method} $said->{status}{details}\n"; $| = 1; print ""; use POSIX ();
        POSIX::_exit(!($asked->{method} eq "salt" && $said->{status}{details} eq "fine"))'
    ;;
URPM)
    # A list of packages in the format of Mageia, read, and two versions compared by the library of RPM
    at=$(mktemp -d) && printf '%s\n' '@provides@salt[== 6:2.2.4-25]' '@requires@/bin/sh@pepper[>= 1.0]' '@info@salt-2.2.4-25.x86_64@6@456@Food' |
        gzip >"$at/synthesis.cz" && perl -MURPM -e 'my $all = URPM->new; $all->parse_synthesis($ARGV[0]); my $one = $all->{depslist}[0];
            print join(" ", $one->name, $one->version, $one->epoch, $one->requires), "\n";
            exit !($one->name eq "salt" && $one->version eq "2.2.4" && $one->epoch == 6 && grep(/^pepper/, $one->requires)
                && URPM::rpmvercmp("1.10", "1.9") == 1)' "$at/synthesis.cz"
    ;;
hatstone)
    # Two instructions of arm64, from the bytes that its own test has
    ruby -e 'require "hatstone"; hs = Hatstone.new(Hatstone::ARCH_ARM64, Hatstone::MODE_ARM)
        said = hs.disasm([0xd2800540, 0xd65f03c0].pack("L<L<"), 0x0).map(&:mnemonic); p said; exit said == %w[mov ret]'
    ;;
littler)
    # What it brings is the program r, which runs R from a pipe and from a line
    at=$(Rscript -e 'cat(littler::r())') && [ "$(echo 'cat(6 * 7)' | "$at" -)" = 42 ] && [ "$("$at" -e 'cat(argv)' salt)" = salt ]
    ;;
monoreg)
    # The example of its manual: what it predicts follows the plane that the numbers are from
    Rscript -e 'library(monoreg); set.seed(1); n <- 50; x1 <- runif(n); x2 <- runif(n); mu <- 0.5 * x1 + 0.5 * x2; y <- rnorm(n, mu, 0.01)
        said <- monoreg(niter = 5000, burnin = 2500, adapt = 2500, refresh = 10, thin = 5, birthdeath = 10, seed = 1, rhoa = 0.1, rhob = 0.1,
            deltai = 0.1, drange = 2, predict = rep(1, n), include = rep(1, n), response = y, offset = NULL, axes = cbind(x1, x2),
            covariates = rep(1, n), settozero = getcmat(2), package = rep(1, 3))
        stopifnot(cor(colMeans(said$pred), mu) > 0.9)'
    ;;
sbrl)
    # The example of its manual: rules learnt from two thirds of the games tell who won in the others
    Rscript -e 'library(sbrl); data(tictactoe); for (name in names(tictactoe)) tictactoe[name] <- as.factor(tictactoe[, name]); set.seed(1)
        tictactoe <- tictactoe[sample(nrow(tictactoe)), ]; b <- round(2 * nrow(tictactoe) / 3); rest <- tictactoe[(b + 1):nrow(tictactoe), ]
        model <- sbrl(tictactoe[1:b, ], iters = 20000, pos_sign = "1", neg_sign = "0", rule_minlen = 1, rule_maxlen = 3,
            minsupport_pos = 0.1, minsupport_neg = 0.1, lambda = 10, eta = 1, nchain = 25)
        said <- predict(model, rest); right <- mean((said[[2]] > 0.5) == (rest$label == "1")); print(right); stopifnot(right > 0.85)'
    ;;
pEFL)
    # A window in memory, for nobody was asked for a screen: a label keeps its words, and a timer ends the program
    HOME=$(mktemp -d) ELM_ENGINE=buffer EFREETD_CONNECT_LOCAL=0 timeout 60 perl -e 'use pEFL; use pEFL::Elm; use pEFL::Ecore; use pEFL::Ecore::Timer;
        pEFL::Elm::init(0, []); my $w = pEFL::Elm::Win->util_standard_add("salt", "Salt"); my $l = pEFL::Elm::Label->add($w);
        $l->text_set("Salt and water"); $l->show; $w->show; my $n = 0;
        my $t = pEFL::Ecore::Timer->add(0.05, sub { pEFL::Elm::exit() if ++$n == 3; 1 }, undef); pEFL::Elm::run();
        my $said = $l->text_get; exit !($n >= 3 && $said eq "Salt and water")'
    ;;
Shared::Arena)
    # A child writes, and its parent reads it
    perl -MShared::Arena -e 'my $a1 = Shared::Arena->create(size => 1 << 20); my $r = $a1->ring("events", slots => 64, slot_size => 256);
        my $c = $r->cursor; my $pid = fork; if (!$pid) { $r->publish("salt", "water $_") for 1 .. 3; exit 0 } waitpid $pid, 0;
        my @got = $c->drain; exit !(@got == 3 && $got[2][0] eq "salt" && $got[2][1] eq "water 3")'
    ;;
cpu_time)
    # Sleep takes none of it, and work does
    ruby -e 'require "cpu_time"; a = CPUTime.time; sleep 0.5; b = CPUTime.time; at = Process.clock_gettime(Process::CLOCK_MONOTONIC)
        1 while Process.clock_gettime(Process::CLOCK_MONOTONIC) < at + 1; c = cpu_time; exit b - a < 0.2 && (0.3..1.2).cover?(c - b)'
    ;;
nanosleep)
    ruby -e 'require "nanosleep"; now = -> { Process.clock_gettime(Process::CLOCK_MONOTONIC) }; a = now.(); Nanosleep.ms(200); b = now.()
        Nanosleep.ms(100, hold_gvl: true); c = now.(); exit (0.2..0.5).cover?(b - a) && (0.1..0.4).cover?(c - b)'
    ;;
*) echo "no check for $1" >&2 && exit 2 ;;
esac
