---
name: verify
description: Prove a change to adi2-control works before committing or submitting it. Use before every commit or bounty submit in this repo, when asked to "verify", "QA", "smoke test" or "check it works", and for any change to adi2, install.sh, profiles/, config/ or tools/. Two tiers. The offline tier (syntax, shellcheck, both offline test suites, every command run from the worktree in its no-device modes, a scratch HOME install, the privacy grep) is always allowed and never reaches the RME. The hardware tier is read only and gated: only when a board note names you the RME device holder and the unit is detected.
---

# Verify an adi2-control change

Prove it from the worktree you changed, not from an installed copy. `~/.local/bin/adi2` may be a
link into another checkout: always run the worktree's file by its path (`$W/adi2`, never `adi2`)
and show that path, written as `<worktree>/adi2`, in your evidence.

Unit tests and a green gate are not QA. The offline tier below is the minimum for every change.
The hardware tier adds read only proof against the real unit, and only when you are allowed.

## Hard rules (both tiers)

- Never send a write, erase or unknown vendor OUT request to the RME ADI-2 Pro. That covers every
  path to the unit:
  - MIDI: no `adi2 set`, `profile load`, `preset load|save`, `factory`, `raw`, and no script that
    runs one for you. The only SysEx a verify run may cause is the 0x03 request that `status`,
    `dump`, `get` and `profile save` send to read the unit.
  - USB vendor interface: nothing. Not `tools/adi2_fw.py` (any mode: it opens the device node and
    sends requests even without arguments), not `tools/adi2_readback.py` without `--plan`, no
    usbfs `ioctl`, no `sudo`. Firmware, flash, DSP and EEPROM tools are out of this skill.
- Never touch the live install or config: no edits, relinks or deletes in `~/.local/bin`,
  `~/.config/adi2`, `~/.local/state/omarchy-studio` or the live PipeWire / WirePlumber drop-ins.
  `install.sh` runs only with `--help` or in a scratch HOME, never with `--pipewire` or
  `--restart`.
- Never restart PipeWire or pipewire-pulse. Play no audio (no tone, sweep or test stream).
- Never raise any volume, on the unit or anywhere else.
- Never fetch from the network as a check: no `tools/adi2_flash.py fetch`.
- Kill only processes you started, by the PID you recorded. Never `pkill` by a pattern.
- One run is not a result. Run the offline block twice; in the hardware tier read twice and compare.

## 1. Offline tier (always allowed)

Opens no MIDI port, no USB device, plays nothing, needs no sudo, network or device, writes nothing
to the real HOME. Needs `shellcheck` (step 2 fails without it), alsa-lib and the ALSA sequencer
(`/dev/snd/seq`; steps 4i, the last 4V step `get ph12.volume` and 4J5 open it to reach the dead
port). It passes the same on a machine with the RME plugged in and on one without it:

- It exports `ADI2_SEQ_PORT=200:0` for every step. That is `adi2`'s test hook for the sequencer
  address; ALSA has at most 192 sequencer clients (0 to 191), so client 200 cannot exist and any
  path that opens the device fails with `cannot connect ... 200:0` before a byte is sent. Step 0
  checks that no client 200 exists before anything runs.
- It puts logging stubs for everything that could play audio, reach the device or change the
  system (`sudo`, `amidi`, `aplay`, `pw-play`, `pw-cat`, `systemctl`, `wpctl`, `pactl`) first on
  PATH; step 6 fails if any was called.
- Steps that run a command from the worktree get a scratch HOME, `XDG_CONFIG_HOME` and
  `XDG_BIN_HOME`, so no user profile or link is read or written.

### Safe invocation per command

| Command (run as `$W/<path>`) | Safe here | Never in this tier |
|---|---|---|
| `adi2` | `--help`; `-h`/`--help` on any subcommand or profile action and `help CMD` (exit 0, before the device); `list [scope] [--json]`, `profile list [--json]`, `profile show NAME [--json]`; an unknown command or flag, and a wrong argument shape for any command (missing or extra arguments, unknown option, out of range preset, non hex `raw` byte: exit 2, before the device); an unknown `get` or `set` key (scope or param) and a `set` value that does not parse or is out of range (exit 2, before the device); a bad profile name (exit 1, before the device); `dump [--json]` and a valid `get` key against the dead port only (exit 1) | `status`, `dump`, `get`, `watch`, `profile save` on a real port; `set`, `profile load`, `preset`, `factory`, `raw` anywhere |
| `install.sh` | `--help`; a plain run with HOME, `XDG_BIN_HOME` and `XDG_CONFIG_HOME` in scratch | `--pipewire`, `--restart`, any run on the real HOME |
| `tools/adi2_readback.py` | `--groups A,B,C --plan`, an unknown group (exit 1) | any run without `--plan` (opens the device, needs root) |
| `tools/adi2_flash.py` | `--help` | `fetch` (network); `extract`, `dry-run`, `compare` are covered by its test file |
| `tools/adi2_fw.py` | nothing (no help mode: every run opens the device) | any run |
| `tools/test_adi2_cli.py`, `tools/test_adi2_flash.py` | `python3 -I` as is | |

`adi2` checks the shape of its arguments before it builds the device connection (`Dev()`): an
unknown command or flag, or a wrong argument shape (missing or extra arguments, an unknown option,
a preset outside 1..9, a `raw` byte that is not hex) print a usage line and exit 2 without opening
the ALSA sequencer, and `-h`/`--help` on any subcommand prints its usage and exits 0 the same way, even when
the other arguments name a write (`set ph12.volume 0 --help`). Step 4j and the 4H and 4U steps
check exactly that: the right exit code, the usage text, and no `200:0` or `cannot` in the output
(any path that reached the sequencer would end at the dead port and print `port 200:0`). `get` and
`set` also check every key against the parameter table before the device, and `set` checks its
value: an unknown scope or param (`set nosuch.param 1`, `get nosuch.param`) or a value that does not
parse (`set ph12.volume abc`) prints one error line on stderr, nothing on stdout, and exits 2 without
opening the ALSA sequencer (step 4V). Only a valid key gets past the checks: `get ph12.volume` opens
the sequencer and ends at the dead port (exit 1, the last 4V step). Keep the
`ADI2_SEQ_PORT` guard on every `adi2` run anyway: if a regression moved `Dev()` ahead of the
argument checks, the guard is what keeps it off the unit.

### The block

Run it as a script from the root of the worktree you changed (it ends with `exit`, so do not paste
it into your interactive shell). Extract it with patterns anchored to whole lines, so the extract
command itself can never fall inside the range, into a fresh `mktemp` file removed at exit:

```bash
F=$(mktemp) && trap 'rm -f -- "$F"' EXIT
sed -n '/^# --- offline tier begin ---$/,/^# --- offline tier end ---$/p' .claude/skills/verify/SKILL.md >"$F"
grep -c '^# --- offline tier begin ---$' .claude/skills/verify/SKILL.md   # must print 1
head -3 "$F"    # must be the begin marker and the recursion guard, never a sed line
if grep -nE 'SKILL\.md|\$F|\$0|BASH_SOURCE' "$F"; then echo "STOP: the block refers to itself, not run"
else PRIV_PATTERNS=/path/outside/the/repo/private-patterns.txt \
  systemd-run --user --scope -q -p TasksMax=2000 timeout 600 bash "$F"; echo "block exit $?"; fi
```

The block reads nothing from this file and never starts itself; its first lines are a recursion
guard (`VERIFY_OFFLINE_RUNNING`, exit 2 when already set). Read the extracted file once before the
first run. The `systemd-run` scope caps the run at 2000 tasks and `timeout` at 10 minutes, so a
mistake cannot spread. Without a systemd user session, use
`(ulimit -u $(( $(ps -u "$(id -u)" -L --no-headers | wc -l) + 2000 )); timeout 600 bash "$F")`:
`ulimit -u` counts every thread the user already runs, so a flat `ulimit -u 2000` blocks all forks on
a busy desktop.

`PRIV_PATTERNS` is optional: a file of your own private values, one per line (home and mount
paths, host and tailnet names, mail domain, keyring account, the unit's USB serial from
`/sys/bus/usb/devices/*/serial`), kept outside the repo. Leave out the repo owner's public handle:
it is in LICENSE and the README clone URL on purpose. Step 7e greps every tracked file for those
values; without the file it prints that it was skipped.

The block prints every command, its first output lines and `exit N` (the command's own code), then a
summary, and exits 0 only when every step passed (1 when any failed). Paste that output into the
evidence; it already writes the worktree as `<worktree>`, the scratch dir as `<scratch>` and the
home dir as `~`.

```bash
# --- offline tier begin ---
if [ -n "${VERIFY_OFFLINE_RUNNING:-}" ]; then echo "offline block: already running (recursion guard), refusing" >&2; exit 2; fi
export VERIFY_OFFLINE_RUNNING=1
W=$(git rev-parse --show-toplevel) || exit 1
# Version manager shims (mise) refuse to run under a scratch HOME: resolve the real interpreters now
for b in python3 bash; do
  r=$( { mise which "$b" 2>/dev/null || true; } | head -1); [ -x "${r:-}" ] || r=$(command -v "$b")
  case "$r" in */shims/*) r=/usr/bin/$b ;; esac
  [ -x "$r" ] && PATH="$(dirname "$r"):$PATH"
done; export PATH
S=$(mktemp -d /tmp/verify-offline.XXXXXX) || exit 1
mkdir -p "$S/home/.config" "$S/home/.local/bin" "$S/guard"; : >"$S/guard/called"
for t in sudo amidi aplay pw-play pw-cat systemctl wpctl pactl; do
  printf '#!/bin/sh\necho "%s $*" >>"%s/guard/called"\nexit 1\n' "$t" "$S" >"$S/guard/$t"; chmod +x "$S/guard/$t"
done
export ADI2_SEQ_PORT=200:0   # no such sequencer client (ALSA allows 0..191): device paths fail closed
G=(env PATH="$S/guard:$PATH")
GH=("${G[@]}" HOME="$S/home" XDG_CONFIG_HOME="$S/home/.config" XDG_BIN_HOME="$S/home/.local/bin" XDG_STATE_HOME="$S/home/.local/state" XDG_DATA_HOME="$S/home/.local/share")
RES=()
scrub() { sed "s|$W|<worktree>|g; s|$S|<scratch>|g; s|$HOME|~|g"; }
step() {  # step "N label" OK_CODES cmd...  (OK_CODES like 0 or 0,1)
  local label=$1 okc=$2 o r a show=() lead=1; shift 2
  for a in "$@"; do  # print the command without the env assignments (they hold local paths)
    if [ $lead = 1 ] && { [ "$a" = env ] || [[ $a == [A-Z_]*=* ]]; }; then continue; fi; lead=0; show+=("$a"); done
  echo; echo "== $label: ${show[*]}" | scrub
  o=$("$@" 2>&1); r=$?
  { echo "$o" | head -3; [ "$(echo "$o" | wc -l)" -gt 5 ] && echo "..."; echo "$o" | tail -n +4 | tail -2; } | scrub | sed 's/^/   | /'
  echo "   exit $r"
  case ",$okc," in *",$r,"*) RES+=("PASS $label (exit $r)") ;; *) RES+=("FAIL $label (exit $r)") ;; esac
}
# $S/expect TEXT cmd...: run cmd, print its output, exit 0 only when TEXT is in it (exit 3 when not)
cat >"$S/expect" <<'EOS'
#!/bin/sh
want=$1; shift; o=$("$@" 2>&1); r=$?; echo "command exit $r"; printf '%s\n' "$o"
case "$o" in *"$want"*) exit 0 ;; *) echo "missing: $want"; exit 3 ;; esac
EOS
chmod +x "$S/expect"; X="$S/expect"
# $S/nodev CODE TEXT cmd...: exit 0 only when cmd exits CODE, prints TEXT, and never got near the
# sequencer (no "200:0" and no "cannot" in its output; the dead port would print both)
cat >"$S/nodev" <<'EOS'
#!/bin/sh
code=$1 want=$2; shift 2; o=$("$@" 2>&1); r=$?; echo "command exit $r"; printf '%s\n' "$o"
[ "$r" = "$code" ] || { echo "wrong exit: $r, want $code"; exit 3; }
case "$o" in *"$want"*) ;; *) echo "missing: $want"; exit 3 ;; esac
case "$o" in *200:0*|*cannot*) echo "reached the sequencer"; exit 3 ;; esac
exit 0
EOS
# $S/isjson KEY cmd...: exit 0 only when cmd exits 0, its stdout is one JSON value and KEY is in it
cat >"$S/isjson" <<'EOS'
#!/bin/sh
want=$1; shift; o=$("$@"); r=$?; echo "command exit $r"
[ "$r" = 0 ] || exit 3
printf '%s' "$o" | python3 -I -c 'import json,sys; d=json.load(sys.stdin); print("json", type(d).__name__, len(d), "items")' || { echo "not JSON"; exit 3; }
case "$o" in *"$want"*) exit 0 ;; *) echo "missing: $want"; exit 3 ;; esac
EOS
chmod +x "$S/nodev" "$S/isjson"; N="$S/nodev"; JS="$S/isjson"
cd "$W" || exit 1
mapfile -t SH < <(git ls-files | while read -r f; do [ -f "$f" ] && head -1 "$f" | grep -qE '^#!.*(bash|/sh)' && echo "$f"; done)
mapfile -t PY < <(git ls-files | while read -r f; do [ -f "$f" ] && { [[ $f == *.py ]] || head -1 "$f" | grep -qE '^#!.*python'; } && echo "$f"; done)
# 0 the dead sequencer port really is dead
step "0 no sequencer client 200" 0 sh -c '! grep -qE "^Client +200 " /proc/asound/seq/clients 2>/dev/null'
# 1 syntax
step "1a bash -n (${#SH[@]} shell files)" 0 bash -c 'r=0; for f; do bash -n "$f" || r=1; done; exit $r' _ "${SH[@]}"
step "1b python ast.parse (${#PY[@]} files)" 0 python3 -I -c 'import ast,sys
for f in sys.argv[1:]: ast.parse(open(f).read(), f)' "${PY[@]}"
# 2 shellcheck at error level (SC1087 excluded, as the merge gate does)
step "2 shellcheck -S error" 0 shellcheck -S error -e SC1087 "${SH[@]}"
# 3 the offline test suites (fake device; synthetic images in the scratch HOME)
step "3a tools/test_adi2_cli.py"   0 "${GH[@]}" python3 -I "$W/tools/test_adi2_cli.py"
step "3b tools/test_adi2_flash.py" 0 "${GH[@]}" python3 -I "$W/tools/test_adi2_flash.py"
# 4 every command from the worktree, no-device modes only
step "4a adi2 --help"                   0 "${GH[@]}" "$X" "adi2 profile load NAME" "$W/adi2" --help
step "4b adi2 list"                     0 "${GH[@]}" "$X" "device.basic_mode" "$W/adi2" list
step "4c adi2 list ph12"                0 "${GH[@]}" "$X" "ph12.volume" "$W/adi2" list ph12
step "4d adi2 profile list"             0 "${GH[@]}" "$X" "(example)" "$W/adi2" profile list
step "4e adi2 profile show usb"         0 "${GH[@]}" "$X" "Computer playback" "$W/adi2" profile show usb
step "4f adi2 profile show analog-to-line" 0 "${GH[@]}" "$X" "device.basic_mode" "$W/adi2" profile show analog-to-line
step "4g adi2 profile show no-such (expect 1)" 1 "${GH[@]}" "$W/adi2" profile show no-such
step "4h adi2 profile load a/b (bad name, before the device)" 0 "${GH[@]}" "$X" "bad profile name" "$W/adi2" profile load a/b
step "4i adi2 dump (dead port, expect cannot connect)" 0 "${GH[@]}" "$X" "port 200:0" "$W/adi2" dump
step "4j adi2 --no-such-flag (expect 2, before the sequencer)" 0 "${GH[@]}" "$N" 2 "unknown command --no-such-flag" "$W/adi2" --no-such-flag
step "4k install.sh --help"             0 "${GH[@]}" "$X" "--pipewire" "$W/install.sh" --help
step "4l install.sh --bogus (expect 2)" 2 "${GH[@]}" "$W/install.sh" --bogus
step "4m install.sh (scratch HOME)"     0 "${GH[@]}" "$X" "linked" "$W/install.sh"
step "4n installed link points at the worktree" 0 sh -c '[ "$(readlink "$1")" = "$2" ]' _ "$S/home/.local/bin/adi2" "$W/adi2"
step "4o installed adi2 profile list"   0 "${GH[@]}" "$X" "(example)" "$S/home/.local/bin/adi2" profile list
step "4p adi2_readback.py --plan"       0 "${GH[@]}" "$X" "0x0001" python3 -I "$W/tools/adi2_readback.py" --groups A,B,C --plan
step "4q readback plan: no OUT but 0x40/0x18/0x0001 (expect 1)" 1 sh -c 'python3 -I "$1" --groups A,B,C --plan | grep "^OUT" | grep -vE "^OUT[[:space:]]+0x40[[:space:]]+0x18[[:space:]]+0x0001[[:space:]]"' _ "$W/tools/adi2_readback.py"
step "4r adi2_readback.py --groups X (expect 1)" 1 "${GH[@]}" python3 -I "$W/tools/adi2_readback.py" --groups X --plan
step "4s adi2_flash.py --help"          0 "${GH[@]}" "$X" "dry-run" python3 -I "$W/tools/adi2_flash.py" --help
# 4H subcommand help: usage on stdout, exit 0, before the sequencer (also when the rest names a write)
for c in dump get set status watch list preset factory raw profile; do
  step "4H adi2 $c --help" 0 "${GH[@]}" "$N" 0 "usage: adi2 $c" "$W/adi2" "$c" --help
done
for c in list show save load; do
  step "4H adi2 profile $c -h" 0 "${GH[@]}" "$N" 0 "usage: adi2 profile $c" "$W/adi2" profile "$c" -h
done
step "4H adi2 help set"                  0 "${GH[@]}" "$N" 0 "usage: adi2 set" "$W/adi2" help set
step "4H adi2 help profile load"         0 "${GH[@]}" "$N" 0 "usage: adi2 profile load" "$W/adi2" help profile load
step "4H adi2 set ph12.volume 0 --help"  0 "${GH[@]}" "$N" 0 "usage: adi2 set" "$W/adi2" set ph12.volume 0 --help
step "4H adi2 profile load usb --help"   0 "${GH[@]}" "$N" 0 "usage: adi2 profile load" "$W/adi2" profile load usb --help
step "4H adi2 factory --yes --help"      0 "${GH[@]}" "$N" 0 "usage: adi2 factory" "$W/adi2" factory --yes --help
# 4U bad arguments: usage on stderr, exit 2, before the sequencer
step "4U adi2 frobnicate"                0 "${GH[@]}" "$N" 2 "unknown command frobnicate" "$W/adi2" frobnicate
step "4U adi2 help nosuch"               0 "${GH[@]}" "$N" 2 "unknown command nosuch" "$W/adi2" help nosuch
step "4U adi2 dump --bogus"              0 "${GH[@]}" "$N" 2 "usage: adi2 dump" "$W/adi2" dump --bogus
step "4U adi2 status --json --bogus"     0 "${GH[@]}" "$N" 2 "usage: adi2 status" "$W/adi2" status --json --bogus
step "4U adi2 get --json (no key)"       0 "${GH[@]}" "$N" 2 "usage: adi2 get" "$W/adi2" get --json
step "4U adi2 set ph12.volume (no value)" 0 "${GH[@]}" "$N" 2 "usage: adi2 set" "$W/adi2" set ph12.volume
step "4U adi2 set --bogus 1"             0 "${GH[@]}" "$N" 2 "usage: adi2 set" "$W/adi2" set --bogus 1
step "4U adi2 watch --json"              0 "${GH[@]}" "$N" 2 "usage: adi2 watch" "$W/adi2" watch --json
step "4U adi2 preset load 10"            0 "${GH[@]}" "$N" 2 "usage: adi2 preset" "$W/adi2" preset load 10
step "4U adi2 factory (no --yes)"        0 "${GH[@]}" "$N" 2 "factory --yes" "$W/adi2" factory
step "4U adi2 raw zz"                    0 "${GH[@]}" "$N" 2 "usage: adi2 raw" "$W/adi2" raw zz
step "4U adi2 list --bogus"              0 "${GH[@]}" "$N" 2 "usage: adi2 list" "$W/adi2" list --bogus
step "4U adi2 list nosuch"               0 "${GH[@]}" "$N" 2 "unknown scope nosuch" "$W/adi2" list nosuch
step "4U adi2 profile list --bogus"      0 "${GH[@]}" "$N" 2 "usage: adi2 profile list" "$W/adi2" profile list --bogus
step "4U adi2 profile load (no name)"    0 "${GH[@]}" "$N" 2 "usage: adi2 profile load" "$W/adi2" profile load
step "4U adi2 profile save x --bogus"    0 "${GH[@]}" "$N" 2 "unknown option --bogus" "$W/adi2" profile save x --bogus
# 4V where the pre-device checks end: get and set validate keys and set values (exit 2, before the
# sequencer, nothing on stdout); only a valid key reaches the dead port
step "4V adi2 set nosuch.param 1 (expect 2, before the sequencer)" 0 "${GH[@]}" "$N" 2 "unknown scope nosuch" "$W/adi2" set nosuch.param 1
step "4V adi2 get nosuch.param (expect 2, before the sequencer)" 0 "${GH[@]}" "$N" 2 "unknown scope nosuch" "$W/adi2" get nosuch.param
step "4V adi2 set ph12.volume abc (expect 2, before the sequencer)" 0 "${GH[@]}" "$N" 2 "invalid number 'abc'" "$W/adi2" set ph12.volume abc
step "4V stdout empty on all three rejects" 0 "${GH[@]}" sh -c 'for a in "set nosuch.param 1" "get nosuch.param" "set ph12.volume abc"; do o=$("$1" $a 2>/dev/null); [ -z "$o" ] || { echo "stdout from $a: $o"; exit 1; }; done' _ "$W/adi2"
step "4V adi2 get ph12.volume (valid key, reaches the dead port)" 0 "${GH[@]}" "$X" "port 200:0" "$W/adi2" get ph12.volume
# 4J offline --json: stdout parses as JSON and holds the expected key; dump --json still needs the device
step "4J1 adi2 list --json"              0 "${GH[@]}" "$JS" '"device"' "$W/adi2" list --json
step "4J2 adi2 list ph12 --json"         0 "${GH[@]}" "$JS" '"volume"' "$W/adi2" list ph12 --json
step "4J3 adi2 profile list --json"      0 "${GH[@]}" "$JS" '"name": "usb"' "$W/adi2" profile list --json
step "4J4 adi2 profile show usb --json"  0 "${GH[@]}" "$JS" '"settings"' "$W/adi2" profile show usb --json
step "4J5 adi2 dump --json (dead port, expect cannot connect)" 0 "${GH[@]}" "$X" "port 200:0" "$W/adi2" dump --json
# 5 nothing in the scratch HOME outside what install.sh links
step "5 scratch HOME holds only the adi2 link" 0 sh -c 'out=$(cd "$1" && find . \( -type f -o -type l \) ! -path ./.local/bin/adi2); [ -z "$out" ] || { echo "$out"; exit 1; }' _ "$S/home"
# 6 nothing that plays audio, reaches the device or changes the system was called
step "6 guard stubs unused" 0 sh -c '! [ -s "$1" ] || { cat "$1"; exit 1; }' _ "$S/guard/called"
# 7 privacy over every tracked file (each pattern is bracketed so it cannot match its own text)
P_HOME="(^|[[:space:]\"'=(])/(hom[e]|mn[t]|Users|roo[t])/"
P_IP4='(^|[^0-9.-])[0-9]{1,3}([.][0-9]{1,3}){3}([^0-9.]|$)'
P_HOST='[.]ts[.]ne[t]|[.]loca[l]([[:space:]]|$)'
P_CARD='RME_ADI-2_Pr[o]__[^<_]'
GG=(git grep --untracked -n -I -E)   # tracked and new (not ignored) files; exit 1 = no hit
step "7a no absolute home or mount paths" 1 "${GG[@]}" "$P_HOME"
step "7b no IPv4 addresses"               1 "${GG[@]}" "$P_IP4"
step "7c no tailnet or mDNS host names" 1 "${GG[@]}" "$P_HOST"
step "7d no real RME card names (serial)" 1 "${GG[@]}" "$P_CARD"
if [ -n "${PRIV_PATTERNS:-}" ] && [ -s "$PRIV_PATTERNS" ]; then
  step "7e no private values (PRIV_PATTERNS)" 1 git grep --untracked -n -i -I -F -f "$PRIV_PATTERNS"
else echo; echo "== 7e private values: skipped (PRIV_PATTERNS not set)"; fi
echo; echo "== summary"; printf '  %s\n' "${RES[@]}"
if printf '%s\n' "${RES[@]}" | grep -q '^FAIL'; then RC=1; echo "OFFLINE TIER RED"; else RC=0; echo "OFFLINE TIER GREEN"; fi
rm -rf -- "$S"
exit "$RC"   # nonzero whenever any step failed
# --- offline tier end ---
```

Step 7 expects exit 1 (grep found nothing); exit 0 means a hit, and the hit lines are in the output.
Step 7b skips digits joined by a `-` so USB port paths in kernel log excerpts (`usb 1-6.3.4.3`) are
not read as addresses. When a step fails, rerun that one command by hand from the worktree and read
the full output. Do not edit the block to make a step pass; fix the change, or report the step as a
finding.

If your change adds a command, a flag or a safe mode, add it to the table and a step to the block in
the same change.

### Then the merge gate

```bash
/path/to/verify-gate.sh     # the board's gate, if your setup has one; expect VERIFY GREEN
```

It repeats steps 1 to 3 the way the board does on every submit (with the real HOME, so the flash tests
use the extracted images when your cache has them). Green there is required, not sufficient.

## 2. Hardware tier (GATED, read only)

Run nothing in this section until both are true, and name the board note in your evidence:

1. A board note from the orchestrator (Conductor) names you the RME device holder. The ADI-2 is one
   shared device with one holder at a time. No holder note, no hardware tier, whatever else is true.
   When your session ends, post a progress note that you released it.
2. The unit is detected: an ADI-2 Pro on USB (`lsusb -d 2a39:3fd2` exits 0) and its MIDI port in
   the sequencer (`grep -q 'ADI-2 Pro' /proc/asound/seq/clients`). If either fails (unplugged, off,
   standby), skip the tier, run no `adi2` command against the unit, and say so in the evidence.

MIDI and USB reads are allowed under the AUDIO HOLD; this tier plays nothing. Run with
`ADI2_SEQ_PORT` unset (so `adi2` finds the real port) and a scratch `XDG_CONFIG_HOME`, so no profile
of the user's is read or written:

```bash
W=$(git rev-parse --show-toplevel) || exit 1
unset ADI2_SEQ_PORT
X=$(mktemp -d) && trap 'rm -rf -- "$X"' EXIT
export XDG_CONFIG_HOME="$X/config"
"$W/adi2" status;               echo "exit $?"
"$W/adi2" dump --json >"$X/a.json"; echo "exit $?"
"$W/adi2" get device.basic_mode line.source ph12.volume; echo "exit $?"
"$W/adi2" dump --json >"$X/b.json"; echo "exit $?"
python3 -I -c 'import json,sys; a,b=(json.load(open(p)) for p in sys.argv[1:]); [d.pop("_status",None) for d in (a,b)]; print("settings identical" if a==b else "DIFFER"); sys.exit(a!=b)' "$X/a.json" "$X/b.json"; echo "exit $?"
"$W/adi2" profile save verify-snapshot --with-levels; echo "exit $?"   # reads the unit, writes only into $X
"$W/adi2" profile show verify-snapshot | head -5; echo "exit $?"
```

- Every command reads: `status`, `dump`, `get` and `profile save` send only the 0x03 request. Never
  `set`, `profile load`, `preset`, `factory`, `raw` or `watch` left running; never a USB vendor
  tool. This tier does not prove a write path; `set`, `profile load` and `reconnect` are proven
  offline by `tools/test_adi2_cli.py` only.
- The two dumps must be identical apart from the status word (`_status`). A difference means the unit
  changed under you (someone turned a knob, or a program wrote to it): report it, do not retry until
  it matches.
- If a DAW holds the port as raw MIDI, `adi2` names the holder and exits 1. That is the expected
  result: report it and stop. Never close or kill the other program.
- `NO_REPLY` (`no reply from the device`) is a finding, not a reason to loop.
- Scrub before pasting: the dump has no serial, but `status` and error lines may name the card
  (`hw:N`) and the shell may show paths. Write the worktree as `<worktree>` and anything naming the
  unit's serial as `<serial>`.

`tools/adi2_fw.py` and `tools/adi2_readback.py` on the unit (usbfs, root, a vendor OUT 0x18 read
page command) are not part of this skill. They need their own bounty that names them and a board
note that allows that exact run.

## Evidence for `bounty submit --evidence`

- The branch and commit you verified, and that every command ran from the worktree by path
  (`<worktree>/adi2`, never a real home path).
- The offline block's output, both runs: every step with its `exit N`, the summary and
  `OFFLINE TIER GREEN`. `EXAMPLE-RUN.md` next to this file shows a recorded passing run. Name the
  steps expected to be non zero (4g and 4r exit 1, 4l exits 2, 4q and 7a to 7e exit 1 for no hit) and why,
  and that 4j, every 4U step and the first three 4V steps show `command exit 2` with no `200:0`,
  every 4H step `command exit 0`.
- The merge gate's last line (`VERIFY GREEN`).
- The hardware tier: either "not run: not the device holder" (or "unit not detected"), or the
  holder note, both dumps' comparison and the exit of every command.
- What you did not verify, and why.

No private data in the evidence or in committed files: no home or vault paths, hostnames, IPs,
device serials, keyring account names, session ids or real names. Use `~`, `<worktree>`, `<host>`,
`<serial>` and placeholders. Raw logs that still hold such values stay outside the repo.
