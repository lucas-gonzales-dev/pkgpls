#!/bin/sh
# PyPI packages built from source that need system libraries, installed as an agent with pkgpls
# would: pip install, let pkgpls read the failure, install what it names, try again (5 rounds).
# Run as root in a throwaway Debian, Fedora, Alpine or openSUSE with this repository at /src:
#   docker run --rm -v "$PWD:/src:ro" debian:13 sh /src/tests/e2e/pip-source.sh
#   docker run --rm -v "$PWD:/src:ro" fedora:45 sh /src/tests/e2e/pip-source.sh
#   docker run --rm -v "$PWD:/src:ro" alpine:3.25 sh /src/tests/e2e/pip-source.sh
#   docker run --rm -v "$PWD:/src:ro" opensuse/tumbleweed sh /src/tests/e2e/pip-source.sh
# Prints one line per package: OK and the rounds it took, or where it stopped.
set -u
logs=${LOGS:-/tmp} # where the log of a package with no answer is kept
packages=${PACKAGES:-"psycopg2 mysqlclient pycairo PyGObject python-ldap pyaudio gssapi lxml
pillow pyodbc dbus-python pygraphviz pycurl M2Crypto xmlsec"}
if command -v apt-get >/dev/null; then
    apt-get update -q >/dev/null
    install() { apt-get install -qy --no-install-recommends "$@" >/dev/null 2>&1; }
    installed() { dpkg-query -W -f '${Package}\n' | sort; }
    purge() { apt-get purge -qy "$@" >/dev/null 2>&1; }
    # Only the development packages are removed between packages, as before
    only_dev() { grep -- '-dev$'; }
    base="python3 python3-venv python3-dev gcc g++ make ca-certificates"
elif command -v zypper >/dev/null; then
    zypper -qn refresh >/dev/null 2>&1
    install() { zypper -qn install --no-recommends "$@" >/dev/null 2>&1; }
    # gpg-pubkey is the repository key, not a package
    installed() { rpm -qa --qf '%{NAME}\n' | grep -v '^gpg-pubkey$' | sort -u; }
    purge() { zypper -qn remove "$@" >/dev/null 2>&1; }
    only_dev() { cat; }
    base="python3 python3-devel gcc gcc-c++ make"
elif command -v dnf >/dev/null; then
    install() { dnf install -qy --setopt=install_weak_deps=False "$@" >/dev/null 2>&1; }
    installed() { rpm -qa --qf '%{NAME}\n' | sort -u; }
    purge() { dnf remove -qy "$@" >/dev/null 2>&1; }
    only_dev() { cat; }
    base="python3 python3-devel gcc gcc-c++ make ca-certificates"
else
    install() { apk add -q "$@" >/dev/null 2>&1; }
    installed() { apk info -q | sort; }
    purge() { apk del -q "$@" >/dev/null 2>&1; }
    only_dev() { cat; }
    base="python3 python3-dev build-base ca-certificates"
fi
# shellcheck disable=SC2086
install $base || { echo "base install failed: $base" && exit 1; }
installed >/tmp/baseline
pkgpls() { PYTHONPATH=/src/src python3 -m pkgpls "$@"; }
for p in $packages; do
    got="" status=""
    rm -rf /tmp/venv && python3 -m venv /tmp/venv
    for round in 1 2 3 4 5; do
        # Only this package from source; its build tools come as wheels, as pip does by default
        /tmp/venv/bin/pip install -q --no-cache-dir --no-binary "$p" "$p" >/tmp/log 2>&1 &&
            status="OK rounds=$round" && break
        new=""
        for name in $(pkgpls find - --format packages </tmp/log 2>/dev/null); do
            case " $got " in *" $name "*) ;; *) new="$new $name" ;; esac
        done
        [ -z "$new" ] && status="no answer, round $round" && cp /tmp/log "$logs/$p.log" && break
        got="$got$new"
        # shellcheck disable=SC2086
        install $new || { status="install refused:$new" && break; }
    done
    echo "$p ${status:-gave up} |$got"
    # Back to the same system for the next package: remove what was added (on Debian, the
    # development packages; elsewhere every package, as cargo-source.sh does)
    added=$(installed | comm -13 /tmp/baseline - | only_dev)
    # shellcheck disable=SC2086
    [ -n "$added" ] && purge $added
done
