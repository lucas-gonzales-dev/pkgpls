#!/bin/sh
# Rust crates that link system libraries (the -sys crates), built as an agent with pkgpls
# would: cargo build, let pkgpls read the failure, install what it names, try again.
# Run as root in a throwaway Debian, Fedora or Alpine with this repository at /src:
#   docker run --rm -v "$PWD:/src:ro" debian:13 sh /src/tests/e2e/cargo-source.sh
#   docker run --rm -v "$PWD:/src:ro" fedora:45 sh /src/tests/e2e/cargo-source.sh
#   docker run --rm -v "$PWD:/src:ro" alpine:3.25 sh /src/tests/e2e/cargo-source.sh
# Prints one line per crate: OK and the rounds it took, or where it stopped.
set -u
logs=${LOGS:-/tmp} # where the log of every failed round is kept
crates=${CRATES:-"openssl-sys alsa-sys libudev-sys libdbus-sys pq-sys mysqlclient-sys
glib-sys gtk-sys libsqlite3-sys libusb1-sys yeslogic-fontconfig-sys clang-sys"}
if command -v apt-get >/dev/null; then
    apt-get update -q >/dev/null
    install() { apt-get install -qy --no-install-recommends "$@" >/dev/null 2>&1; }
    installed() { dpkg-query -W -f '${Package}\n' | sort; }
    purge() { apt-get purge -qy "$@" >/dev/null 2>&1; }
    install cargo python3 ca-certificates
elif command -v zypper >/dev/null; then
    zypper -qn refresh >/dev/null 2>&1
    install() { zypper -qn install --no-recommends "$@" >/dev/null 2>&1; }
    # gpg-pubkey is the repository key, not a package
    installed() { rpm -qa --qf '%{NAME}\n' | grep -v '^gpg-pubkey$' | sort -u; }
    purge() { zypper -qn remove "$@" >/dev/null 2>&1; }
    install cargo gcc python3
elif command -v dnf >/dev/null; then
    install() { dnf install -qy --setopt=install_weak_deps=False "$@" >/dev/null 2>&1; }
    installed() { rpm -qa --qf '%{NAME}\n' | sort -u; }
    purge() { dnf remove -qy "$@" >/dev/null 2>&1; }
    install cargo gcc python3
else
    install() { apk add -q "$@" >/dev/null 2>&1; }
    installed() { apk info -q | sort; }
    purge() { apk del -q "$@" >/dev/null 2>&1; }
    install cargo build-base python3
fi
installed >/tmp/baseline
pkgpls() { PYTHONPATH=/src/src python3 -m pkgpls "$@"; }
export CARGO_TARGET_DIR=/tmp/target # the crates they share (cc, pkg-config) build once
for c in $crates; do
    got="" status=""
    rm -rf /tmp/p && cargo new -q --vcs none /tmp/p >/dev/null 2>&1
    (cd /tmp/p && cargo add -q "$c" >/dev/null 2>&1)
    # clang-sys only looks for libclang when asked to load it at run time or link it
    [ "$c" = clang-sys ] && (cd /tmp/p && cargo add -q clang-sys -F runtime,clang_10_0 >/dev/null 2>&1 &&
        printf 'fn main() { clang_sys::load().unwrap(); }\n' >src/main.rs)
    for round in 1 2 3 4 5; do
        (cd /tmp/p && cargo build -q && { [ "$c" != clang-sys ] || cargo run -q; }) \
            >/tmp/log 2>&1 && status="OK rounds=$round" && break
        cp /tmp/log "$logs/$c.$round.log"
        new=""
        for name in $(pkgpls find - --format packages </tmp/log 2>/dev/null); do
            case " $got " in *" $name "*) ;; *) new="$new $name" ;; esac
        done
        [ -z "$new" ] && status="no answer, round $round" && break
        got="$got$new"
        # shellcheck disable=SC2086
        install $new || { status="install refused:$new" && break; }
    done
    echo "$c ${status:-gave up} |$got"
    # Back to the same system for the next crate: remove every package added
    added=$(installed | comm -13 /tmp/baseline -)
    # shellcheck disable=SC2086
    [ -n "$added" ] && purge $added
done
