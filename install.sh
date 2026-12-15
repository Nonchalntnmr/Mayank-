#!/usr/bin/env bash
# MAYANK: install, upgrade or uninstall for one person, from this checkout. Idempotent, and no root.
#
#   ./install.sh                 install or upgrade (scripts/install_alter.sh does the work), then make sure a NEW
#                                terminal, zsh or bash, finds `mayank` from any folder; a shell file is changed only
#                                if one would not, with a marked block
#   ./install.sh --check         what a new zsh and a new bash would find; changes nothing
#   ./install.sh --uninstall     remove the commands and the venv, and the marked block; your data stays in ~/.pcim
#
# Every other option goes to scripts/install_alter.sh (--python PY, --wheel FILE, --no-doctor, --voice, …).
# ALTER_BIN (default ~/.local/bin) is where the commands are linked.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
ALTER_BIN="${ALTER_BIN:-$HOME/.local/bin}"
BEGIN="# >>> mayank: ~/.local/bin on PATH (added by install.sh; ./install.sh --uninstall removes it) >>>"
END="# <<< mayank <<<"

say() { printf 'install: %s\n' "$*"; }

finds() {  # $1: zsh or bash. A new terminal's shell: login, and interactive for zsh (it reads ~/.zshrc only then)
    local sh="$1" flags="-lc"
    command -v "$sh" >/dev/null 2>&1 || return 2
    [[ $sh == zsh ]] && flags="-lic"
    env -i HOME="$HOME" PATH="/usr/bin:/bin:/usr/sbin:/sbin" TERM=dumb USER="${USER:-}" \
        "$sh" $flags 'command -v mayank' </dev/null 2>/dev/null | tail -n 1 | grep -q "/mayank$"
}

rc_for() {  # the file a new shell of that kind reads
    case "$1" in
        zsh) printf '%s\n' "$HOME/.zshrc" ;;
        bash)  # macOS bash reads the first of these that exists; making .bash_profile would hide an existing .profile
            if [[ -f "$HOME/.bash_profile" ]]; then printf '%s\n' "$HOME/.bash_profile"
            elif [[ -f "$HOME/.bash_login" ]]; then printf '%s\n' "$HOME/.bash_login"
            elif [[ -f "$HOME/.profile" ]]; then printf '%s\n' "$HOME/.profile"
            else printf '%s\n' "$HOME/.bash_profile"; fi ;;
    esac
}

add_block() {  # $1: the rc file. Once: a second run finds the block and leaves it
    local rc="$1"
    if [[ -f "$rc" ]] && grep -qF "$BEGIN" "$rc"; then return 0; fi
    {
        printf '\n%s\n' "$BEGIN"
        printf 'case ":$PATH:" in *":%s:"*) ;; *) export PATH="%s:$PATH" ;; esac\n' "$ALTER_BIN" "$ALTER_BIN"
        printf '%s\n' "$END"
    } >> "$rc"
    say "added $ALTER_BIN to PATH in $rc (a marked block)"
}

remove_block() {
    local rc="$1" tmp
    [[ -f "$rc" ]] && grep -qF "$BEGIN" "$rc" || return 0
    tmp="$(mktemp "${rc}.XXXXXX")"
    awk -v b="$BEGIN" -v e="$END" '$0==b{skip=1; next} skip && $0==e{skip=0; next} !skip' "$rc" > "$tmp"
    cat "$tmp" > "$rc" && rm -f "$tmp"   # in place: the file keeps its owner, mode and any link to it
    say "removed the marked block from $rc"
}

report() {
    local sh ok=0
    for sh in zsh bash; do
        if finds "$sh"; then say "a new $sh finds mayank"; else
            case $? in 2) say "$sh: not installed here (skipped)" ;; *) say "a new $sh does NOT find mayank"; ok=1 ;; esac
        fi
    done
    return $ok
}

case "${1:-}" in
    --check)
        report && exit 0 || exit 1 ;;
    --uninstall)
        bash "$repo/scripts/install_alter.sh" --uninstall
        for f in "$HOME/.zshrc" "$HOME/.bash_profile" "$HOME/.bash_login" "$HOME/.profile"; do remove_block "$f"; done
        exit 0 ;;
    -h|--help)
        sed -n '2,13p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
        exit 0 ;;
esac

bash "$repo/scripts/install_alter.sh" "$@"
for sh in zsh bash; do
    if command -v "$sh" >/dev/null 2>&1 && ! finds "$sh"; then
        add_block "$(rc_for "$sh")"
    fi
done
if report; then
    say "done. Open a new terminal, from any folder:  mayank   (a session)  ·  mayank \"what is 15% of 80\"  ·  mayank doctor"
else
    say "a new terminal still does not find mayank: add $ALTER_BIN to PATH in your shell's startup file"
    exit 1
fi
