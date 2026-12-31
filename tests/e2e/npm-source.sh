#!/bin/sh
# npm packages with native code that need system libraries, built from source as an agent with
# pkgpls would: npm install, let pkgpls read the failure, install what it names, try again.
# Run as root in a throwaway Debian, Fedora, Alpine or Arch with this repository at /src:
#   docker run --rm -v "$PWD:/src:ro" debian:13 sh /src/tests/e2e/npm-source.sh
#   docker run --rm -v "$PWD:/src:ro" fedora:45 sh /src/tests/e2e/npm-source.sh
#   docker run --rm -v "$PWD:/src:ro" alpine:3.25 sh /src/tests/e2e/npm-source.sh
#   docker run --rm -v "$PWD:/src:ro" archlinux sh /src/tests/e2e/npm-source.sh
# Prints one line per package: OK and the rounds it took, or where it stopped.
set -u
logs=${LOGS:-/tmp} # where the log of every failed round is kept
packages=${PACKAGES:-"canvas libpq node-libcurl usb kerberos odbc keytar sharp node-rdkafka
libxmljs2 gl robotjs"}
if command -v apt-get >/dev/null; then
    apt-get update -q >/dev/null
    install() { apt-get install -qy --no-install-recommends "$@" >/dev/null 2>&1; }
    installed() { dpkg-query -W -f '${Package}\n' | sort; }
    purge() { apt-get purge -qy "$@" >/dev/null 2>&1; }
    install nodejs npm libnode-dev python3 g++ make ca-certificates
elif command -v dnf >/dev/null; then
    install() { dnf install -qy --setopt=install_weak_deps=False "$@" >/dev/null 2>&1; }
    installed() { rpm -qa --qf '%{NAME}\n' | sort -u; }
    purge() { dnf remove -qy "$@" >/dev/null 2>&1; }
    install nodejs npm nodejs-devel python3 gcc-c++ make
elif command -v pacman >/dev/null; then
    pacman -Syu --noconfirm >/dev/null 2>&1 || { echo "pacman -Syu failed" && exit 1; }
    install() { pacman -S --noconfirm --needed "$@" >/dev/null 2>&1; }
    installed() { pacman -Qq | sort; }
    # no -s: the list already holds every added package, and -s could take one from the image
    purge() { pacman -Rn --noconfirm "$@" >/dev/null 2>&1; }
    # nodejs holds Node's own headers too
    install nodejs npm python base-devel
else
    install() { apk add -q "$@" >/dev/null 2>&1; }
    installed() { apk info -q | sort; }
    purge() { apk del -q "$@" >/dev/null 2>&1; }
    install nodejs npm nodejs-dev python3 build-base
fi
# Node's own headers from the distro, so node-gyp builds against them instead of downloading
export npm_config_nodedir=/usr
installed >/tmp/baseline
pkgpls() { PYTHONPATH=/src/src python3 -m pkgpls "$@"; }
for p in $packages; do
    got="" status=""
    for round in 1 2 3 4 5; do
        rm -rf /tmp/app && mkdir /tmp/app
        # npm 12 runs no install script unless package.json allows it: allow the one under test
        printf '{"allowScripts": {"%s": true}}\n' "$p" >/tmp/app/package.json
        # Native code built here, not a prebuilt binary downloaded by an install script
        (cd /tmp/app && npm_config_build_from_source=true npm install --no-audit --no-fund "$p") \
            >/tmp/log 2>&1 && status="OK rounds=$round" && break
        cp /tmp/log "$logs/$p.$round.log"
        new=""
        for name in $(pkgpls find - --format packages </tmp/log 2>/dev/null); do
            case " $got " in *" $name "*) ;; *) new="$new $name" ;; esac
        done
        [ -z "$new" ] && status="no answer, round $round" && break
        got="$got$new"
        # shellcheck disable=SC2086
        install $new || { status="install refused:$new" && break; }
    done
    echo "$p ${status:-gave up} |$got"
    # Back to the same system for the next package: remove every package added
    added=$(installed | comm -13 /tmp/baseline -)
    # shellcheck disable=SC2086
    [ -n "$added" ] && purge $added
done
