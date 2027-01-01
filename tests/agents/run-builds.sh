#!/bin/sh
# Real builds by an agent in a bare Linux, with and without the pkgpls command in it, see box.sh.
# MODES="without hook" compares with the hook alone, of which the agent is not told, see hooked.sh.
# With "installed" the pkgpls command is there too, and only the hook tells the agent of it.
# "plugin" is that with the plugin of this repository, in Claude Code for claude-* and in Codex for gpt-*: what
# the hook says comes from the agent's own program, as it does for a user, and not printed with the output of a
# command. Codex gives that to the model as a message of the developer, above what a tool printed. See bridge.py.
#   BOXES=DIR IMAGES=DIR TASK=three tests/agents/run-builds.sh OUT debian-13 MODEL...
# A model is claude-*, gpt-* or gemini-*. One at a time: a build takes the machine's memory. Every run has a
# fresh copy of the same box, and the agent reaches it only by ./box, from its own sandbox.
set -u
out=$1 distro=$2
shift 2
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$out" && out=$(cd "$out" && pwd)
modes=${MODES:-without with}
for mode in $modes; do
    [ -e "$BOXES/base-$mode" ] && continue
    unset PKGPLS HOOK
    case $mode in with) export PKGPLS=1 ;; hook) export HOOK=1 ;;
    installed) export HOOK=1 PKGPLS=1 ;; plugin) export PKGPLS=1 ;; esac
    bash "$here/box.sh" new "base-$mode" "$distro" || exit 1
done
unset PKGPLS HOOK
# Processor time of the whole machine and of this battery (its control group), in hundredths of a second
others() {
    group=/sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)
    echo "$(awk '/^cpu /{print $2+$3+$4+$7+$8}' /proc/stat) $(awk '/^usage_usec/{print int($2/10000)}' "$group/cpu.stat")"
}
# What the other programs took since then, in hundredths of one processor
taken() {
    echo "$1 $2 $(others) $(($(date +%s) - $3))" | awk '{print int((($3-$1)-($4-$2))/($5>0?$5:1))}'
}
one() {
    model=$1 mode=$2 dir=$out/$1/$2 box=run-$1-$2
    [ -e "$dir/grade" ] && return
    rm -rf "${dir:?}" "${BOXES:?}/$box" && mkdir -p "$dir/work"
    bash "$here/box.sh" copy "base-$mode" "$box" || exit 1
    # The plugin is what tells of the command, and not the request
    # shellcheck disable=SC2034 # box.sh reads it
    prompt=$([ "$mode" != plugin ] || export QUIET=1; RUN=./box bash "$here/box.sh" prompt "$box")
    with=$PATH plugin=
    if [ "$mode" = plugin ]; then
        case $model in claude-* | gpt-*) ;; *) echo "no plugin for $model here" >&2 && exit 2 ;; esac
        with=$dir/bin:$PATH plugin=$here/../..
        mkdir -p "$dir/bin"
        printf '#!/bin/sh\nexec python3 -I "%s"\n' "$here/bridge.py" >"$dir/bin/pkgpls-hook"
        printf '#!/bin/sh\nexec "%s" "pkgpls $*"\n' "$dir/work/box" >"$dir/bin/pkgpls"
        chmod 755 "$dir/bin/pkgpls-hook" "$dir/bin/pkgpls"
    fi
    sh "$here/serve-box.sh" "$box" "$dir/work" 2>"$dir/serve.err" &
    cd "$dir/work" || exit
    while [ ! -x box ]; do sleep 0.1; done
    # shellcheck disable=SC2046 # two numbers
    while set -- $(others) "$(date +%s)" && sleep 10 && [ "$(taken "$@")" -gt "${BUSY:-25}" ]; do
        echo "waiting: other programs take $(taken "$@")% of a processor, $(date +%T)" && sleep 50
    done
    # shellcheck disable=SC2046
    set -- $(others) "$(date +%s)"
    before=$* start=$(date +%s)
    # -k: codex did not end when it was told to, and went on for 18 minutes more, with its compilers
    case $model in
    claude-*)
        env -i HOME="$HOME" USER="${USER:-}" LANG=C.UTF-8 TERM=dumb PATH="$with" BASH_MAX_TIMEOUT_MS=1200000 \
            PKGPLS_DESK="$dir/work/.box" \
            timeout -k 20 "${LIMIT:-1500}" claude -p "$prompt" --model "$model" --setting-sources project \
            --permission-mode auto --strict-mcp-config --allowedTools "Bash(./box:*)" \
            ${plugin:+--plugin-dir "$plugin"} \
            --output-format stream-json --verbose >"$dir/events.jsonl" 2>"$dir/err" </dev/null
        events=claude_events.py
        ;;
    gpt-*)
        # The hooks of the plugin's own file. They are ours, so the option stands for the review that Codex asks
        # a person for
        set -- --ignore-user-config --ephemeral --skip-git-repo-check --json -s workspace-write
        [ -z "$plugin" ] || set -- "$@" --dangerously-bypass-hook-trust -c "hooks=$(python3 -I "$here/codex_hooks.py" "$plugin")"
        PATH=$with PKGPLS_DESK="$dir/work/.box" timeout -k 20 "${LIMIT:-1500}" codex exec "$@" \
            -m "$model" -C "$dir/work" -o "$dir/answer.txt" "$prompt" \
            >"$dir/events.jsonl" 2>"$dir/err" </dev/null
        events=codex_events.py
        ;;
    gemini-*)
        # Off in both modes: the only difference is the command in the box
        agy plugin disable pkgpls >/dev/null
        timeout -k 20 "${LIMIT:-1500}" agy -p "$prompt" --model "$model" --no-server --mode auto \
            --print-timeout "${LIMIT:-1500}s" --output-format stream-json \
            >"$dir/events.jsonl" 2>"$dir/err" </dev/null
        agy plugin enable pkgpls >/dev/null
        events="agy_events.py --tools"
        ;;
    esac
    seconds=$(($(date +%s) - start))
    # shellcheck disable=SC2086 # three numbers
    echo "other programs of the machine took $(taken $before)% of a processor" >"$dir/others"
    touch "$dir/work/.box/stop" && wait
    # shellcheck disable=SC2086 # the script and its option
    (cd "$here" && python3 -I $events "$dir/events.jsonl") >"$dir/use"
    bash "$here/box.sh" grade "$box" >"$dir/grade"
    bash "$here/box.sh" open "$box"
    [ ! -e "$dir/work/.box/hook.log" ] || cp "$dir/work/.box/hook.log" "$dir/"
    cp "$BOXES/$box/tmp"/pkgpls-get-*.log "$dir/" 2>/dev/null # says why one took longer than another
    cp "$BOXES/$box/calls.tsv" "$dir/" && rm -rf "${BOXES:?}/$box"
    echo "$model $mode ${seconds}s $(cat "$dir/use") | $(tr '\n' ' ' <"$dir/grade") | $(cat "$dir/others")"
}
for model; do
    for mode in $modes; do one "$model" "$mode"; done
done
