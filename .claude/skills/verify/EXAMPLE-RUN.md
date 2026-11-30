# Example run: the offline tier on this branch

A recorded run of the offline block in `SKILL.md`, so a reader (and the reviewer) can see what a
passing run looks like and that every step really ran. Recorded on the branch that brought the block
up to date with the argument checks and `--json` modes of the current `adi2`
(`b31-adi2-control-update-claude-skills-ve`), and recorded again after #36 moved the `get` and
`set` key and value checks ahead of the device (`b37-adi2-control-update-claude-skills-ve`), from
its worktree root, with the block extracted unedited exactly as its "The block" section says:

```bash
F=$(mktemp) && trap 'rm -f -- "$F"' EXIT
sed -n '/^# --- offline tier begin ---$/,/^# --- offline tier end ---$/p' .claude/skills/verify/SKILL.md >"$F"
grep -c '^# --- offline tier begin ---$' .claude/skills/verify/SKILL.md   # printed 1
head -3 "$F"    # the begin marker and the recursion guard
if grep -nE 'SKILL\.md|\$F|\$0|BASH_SOURCE' "$F"; then echo "STOP: the block refers to itself, not run"
else PRIV_PATTERNS=<private-patterns> \
  systemd-run --user --scope -q -p TasksMax=2000 timeout 600 bash "$F" >run.txt 2>&1; echo "block exit $?"; fi
```

The extracted file was 154 lines: the begin marker, the recursion guard, and nothing that reads
`SKILL.md` or starts itself (the self-reference grep found nothing). It ran under the 2000 task cap
and the 10 minute timeout and printed `block exit 0`. It was run twice; both runs gave the same 77
PASS lines, no FAIL and `block exit 0`. The output below is the second run. The two outputs differ only
in the name of a temp file the flash test prints.

The machine has an RME ADI-2 Pro on USB. The block never reached it: every step ran with
`ADI2_SEQ_PORT=200:0` (step 0 confirmed no such sequencer client), so the only three steps that open
the device (4i `dump`, 4V `get ph12.volume`, 4J5 `dump --json`) failed with
`cannot connect ... port 200:0` before sending a byte, and step 6 shows no stub for `sudo`, `amidi`, `aplay`, `pw-play`, `pw-cat`, `systemctl`,
`wpctl` or `pactl` was called. Step 4j (an unknown flag), the 4H steps (`-h`/`--help` on every
subcommand and profile action, `help CMD`, and help after the arguments of `set`, `profile load` and
`factory --yes`) and the 4U steps (bad arguments to every command) all ended at the argument check:
the right exit code (0 for help, 2 for bad arguments), the usage line, and no `200:0` or `cannot` in
the output. 4V records where the checks before the device end: `set nosuch.param 1`,
`get nosuch.param` and `set ph12.volume abc` each exit 2 with one error line on stderr and nothing
on stdout, before the sequencer, while `get ph12.volume` (a valid key) reaches the dead port. The 4J
steps parsed the stdout of `list --json`, `list ph12 --json`, `profile list --json` and `profile show usb --json` as JSON. The hardware tier was not run: no board note names this worker
the RME device holder.

Checked separately, so the guards and the new helpers are known to bite (not part of the block):

- `nodev` helper: run on `adi2 dump` (reaches the dead port, exit 1) it printed
  `wrong exit: 1, want 2` and exited 3; on `adi2 dump --help` with a wanted exit 2 it printed
  `wrong exit: 0, want 2`; with the wrong usage text it printed `missing: usage: adi2 set`. Each exited 3.
- `isjson` helper: on the plain text output of `adi2 list` it failed with a `JSONDecodeError` and
  exited 3; on `adi2 dump --json` against the dead port (exit 1) it exited 3.
- No sequencer open before the argument check, seen with `strace -f -e trace=openat,open`:
  `adi2 --no-such-flag`, `frobnicate`, `set ph12.volume`, `factory`, `raw zz` (all exit 2),
  `set ph12.volume 0 --help`, `profile load usb --help`, `dump --help` and `list --json` (all exit 0)
  opened `/dev/snd/seq` 0 times, and so did `set nosuch.param 1`, `get nosuch.param` and
  `set ph12.volume abc` (exit 2), `profile save a/b` and `profile load nosuch` (exit 1);
  `adi2 dump` and `get ph12.volume` (exit 1, dead port) opened it once each, so the trace sees it
  when it happens.
- The new 4V steps bite: run with the `nodev` helper against `adi2` as it was before #36, all three
  exited 3 with `wrong exit: 1, want 2` (`set nosuch.param 1` stopped at the scope check with exit 1,
  `get nosuch.param` reached the dead port, `set ph12.volume abc` died in a Python `ValueError`).
- Recursion guard: the extracted block run with `VERIFY_OFFLINE_RUNNING=1` printed
  `offline block: already running (recursion guard), refusing` and exited 2.
- Task cap: the same `systemd-run` scope with `TasksMax=5` around 10 background `sleep` jobs gave
  `bash: fork: retry: Resource temporarily unavailable`.

Scrubbing: the block itself writes the worktree as `<worktree>`, its scratch dir as `<scratch>` and
the home dir as `~`. Two more substitutions were made here: the private pattern file's path is
`<private-patterns>` and a Python temp dir is `<tmp>`. Trailing spaces were stripped.

## Block output

Expected non zero exits: 4g `profile show no-such` and 4r an unknown readback group exit 1, 4l an
unknown installer flag exits 2, 4q and 7a to 7e exit 1 because their grep found nothing. 4a to 4j,
4m, 4o, 4p, 4s and every 4H, 4U and 4J step run through a helper (`expect`, `nodev` or `isjson`):
its first line `command exit N` is the command's own exit code, and the step passes only when that
code, the expected text and (for `nodev`) the absence of `200:0` and `cannot` all hold. So 4h, 4i,
the last 4V step and 4J5 show the command itself exiting 1, and 4j, the 4U steps and the first three
4V steps show it exiting 2, which is the point of those steps.

```text

== 0 no sequencer client 200: sh -c ! grep -qE "^Client +200 " /proc/asound/seq/clients 2>/dev/null
   |
   exit 0

== 1a bash -n (1 shell files): bash -c r=0; for f; do bash -n "$f" || r=1; done; exit $r _ install.sh
   |
   exit 0

== 1b python ast.parse (7 files): python3 -I -c import ast,sys
for f in sys.argv[1:]: ast.parse(open(f).read(), f) adi2 tools/adi2_flash.py tools/adi2_fw.py tools/adi2_readback.py tools/test_adi2_cli.py tools/test_adi2_flash.py tools/unpack_capi.py
   |
   exit 0

== 2 shellcheck -S error: shellcheck -S error -e SC1087 install.sh
   |
   exit 0

== 3a tools/test_adi2_cli.py: python3 -I <worktree>/tools/test_adi2_cli.py
   | ...........unknown param line.bogus  (try: adi2 list line)
   | ...........
   | ----------------------------------------------------------------------
   | ...
   | line.volume = -8.5   <- did not take
   | line.volume = -8.5   <- did not take
   exit 0

== 3b tools/test_adi2_flash.py: python3 -I <worktree>/tools/test_adi2_flash.py
   | <worktree>/tools/test_adi2_flash.py:191: ResourceWarning: unclosed file <_io.BufferedWriter name='<tmp>/pass1_A.bin'>
   |   open(os.path.join(d, f"pass1_{g}.bin"), "wb").write(dump)
   | ResourceWarning: Enable tracemalloc to get the object allocation traceback
   | ...
   |
   | OK
   exit 0

== 4a adi2 --help: <scratch>/expect adi2 profile load NAME <worktree>/adi2 --help
   | command exit 0
   | adi2: control an RME ADI-2 Pro over its USB MIDI port (RME SysEx protocol v1.2).
   |
   | ...
   |
   | Pass -h / --help to any subcommand for usage (exits 0 without opening MIDI).
   exit 0

== 4b adi2 list: <scratch>/expect device.basic_mode <worktree>/adi2 list
   | command exit 0
   | input.ref_level                ['+4dBu', '+13dBu', '+19dBu', '+24dBu']
   | input.auto_ref_level           ['off', 'on']
   | ...
   | device.optical_out_source       ['spdif', 'adat']
   | device.load_volume              ['off', 'on']
   exit 0

== 4c adi2 list ph12: <scratch>/expect ph12.volume <worktree>/adi2 list ph12
   | command exit 0
   | ph12.source                   ['auto', 'aes', 'spdif', 'analog', 'usb1/2', 'usb3/4']
   | ph12.ref_level                ['lo_power', 'hi_power']
   | ...
   | ph12.loudness_treble          0.5 dB steps
   | ph12.loudness_low_vol_ref     0.5 dB steps
   exit 0

== 4d adi2 profile list: <scratch>/expect (example) <worktree>/adi2 profile list
   | command exit 0
   | analog-to-line   (example) Analog in 1/2 straight to the XLR/TRS line outs (DJ controller, mixer, turntable preamp); computer audio on Phones 3/4
   | usb              (example) Computer playback: USB basic mode, line outs follow USB (source auto)
   exit 0

== 4e adi2 profile show usb: <scratch>/expect Computer playback <worktree>/adi2 profile show usb
   | command exit 0
   | # Computer playback: USB basic mode, line outs follow USB (source auto)
   | device.basic_mode            usb
   | line.source                  auto
   exit 0

== 4f adi2 profile show analog-to-line: <scratch>/expect device.basic_mode <worktree>/adi2 profile show analog-to-line
   | command exit 0
   | # Analog in 1/2 straight to the XLR/TRS line outs (DJ controller, mixer, turntable preamp); computer audio on Phones 3/4
   | device.basic_mode            ad/da
   | ...
   | device.dual_phones           on
   | ph34.source                  usb1/2
   exit 0

== 4g adi2 profile show no-such (expect 1): <worktree>/adi2 profile show no-such
   | no profile 'no-such' (adi2 profile list)
   exit 1

== 4h adi2 profile load a/b (bad name, before the device): <scratch>/expect bad profile name <worktree>/adi2 profile load a/b
   | command exit 1
   | bad profile name 'a/b'
   exit 0

== 4i adi2 dump (dead port, expect cannot connect): <scratch>/expect port 200:0 <worktree>/adi2 dump
   | command exit 1
   | cannot connect to ADI-2 Pro MIDI port 200:0: Invalid argument
   exit 0

== 4j adi2 --no-such-flag (expect 2, before the sequencer): <scratch>/nodev 2 unknown command --no-such-flag <worktree>/adi2 --no-such-flag
   | command exit 2
   | unknown command --no-such-flag
   | adi2: control an RME ADI-2 Pro over its USB MIDI port (RME SysEx protocol v1.2).
   | ...
   |
   | Pass -h / --help to any subcommand for usage (exits 0 without opening MIDI).
   exit 0

== 4k install.sh --help: <scratch>/expect --pipewire <worktree>/install.sh --help
   | command exit 0
   | # adi2-control installer.
   | #   ./install.sh               put `adi2` on your PATH (~/.local/bin) and check dependencies
   | ...
   | #   ./install.sh --pipewire --restart   ...and restart PipeWire (running apps may need a restart too)
   | # Nothing here needs root. Files it replaces are backed up next to themselves (*.bak.<time>) first.
   exit 0

== 4l install.sh --bogus (expect 2): <worktree>/install.sh --bogus
   | unknown option --bogus (see --help)
   exit 2

== 4m install.sh (scratch HOME): <scratch>/expect linked <worktree>/install.sh
   | command exit 0
   | linked <scratch>/home/.local/bin/adi2 -> <worktree>/adi2
   | note: <scratch>/home/.local/bin is not on your PATH; add it, or run <worktree>/adi2
   | done. Try: adi2 status
   exit 0

== 4n installed link points at the worktree: sh -c [ "$(readlink "$1")" = "$2" ] _ <scratch>/home/.local/bin/adi2 <worktree>/adi2
   |
   exit 0

== 4o installed adi2 profile list: <scratch>/expect (example) <scratch>/home/.local/bin/adi2 profile list
   | command exit 0
   | analog-to-line   (example) Analog in 1/2 straight to the XLR/TRS line outs (DJ controller, mixer, turntable preamp); computer audio on Phones 3/4
   | usb              (example) Computer playback: USB basic mode, line outs follow USB (source auto)
   exit 0

== 4p adi2_readback.py --plan: <scratch>/expect 0x0001 python3 -I <worktree>/tools/adi2_readback.py --groups A,B,C --plan
   | command exit 0
   | IN	0xC0	0x1C	0x0000	0x0000	4	1
   | OUT	0x40	0x18	0x0001	0x0800..0x0fff	0	4096
   | ...
   | IN	0xC0	0x19	0x0000	0x0000	4	>= 6656
   | bulk IN EP 0x88					256	6656
   exit 0

== 4q readback plan: no OUT but 0x40/0x18/0x0001 (expect 1): sh -c python3 -I "$1" --groups A,B,C --plan | grep "^OUT" | grep -vE "^OUT[[:space:]]+0x40[[:space:]]+0x18[[:space:]]+0x0001[[:space:]]" _ <worktree>/tools/adi2_readback.py
   |
   exit 1

== 4r adi2_readback.py --groups X (expect 1): python3 -I <worktree>/tools/adi2_readback.py --groups X --plan
   | unknown group X
   exit 1

== 4s adi2_flash.py --help: <scratch>/expect dry-run python3 -I <worktree>/tools/adi2_flash.py --help
   | command exit 0
   | usage: adi2_flash.py [-h] [--cache CACHE] {fetch,extract,dry-run,compare} ...
   |
   | ...
   |   -h, --help            show this help message and exit
   |   --cache CACHE         download/image dir (default ~/.cache/adi2-control/fut)
   exit 0

== 4H adi2 dump --help: <scratch>/nodev 0 usage: adi2 dump <worktree>/adi2 dump --help
   | command exit 0
   | usage: adi2 dump [--json]
   exit 0

== 4H adi2 get --help: <scratch>/nodev 0 usage: adi2 get <worktree>/adi2 get --help
   | command exit 0
   | usage: adi2 get [--json] scope.param [scope.param ...]
   exit 0

== 4H adi2 set --help: <scratch>/nodev 0 usage: adi2 set <worktree>/adi2 set --help
   | command exit 0
   | usage: adi2 set [--force] scope.param value [scope.param value ...]
   exit 0

== 4H adi2 status --help: <scratch>/nodev 0 usage: adi2 status <worktree>/adi2 status --help
   | command exit 0
   | usage: adi2 status [--json]
   exit 0

== 4H adi2 watch --help: <scratch>/nodev 0 usage: adi2 watch <worktree>/adi2 watch --help
   | command exit 0
   | usage: adi2 watch
   exit 0

== 4H adi2 list --help: <scratch>/nodev 0 usage: adi2 list <worktree>/adi2 list --help
   | command exit 0
   | usage: adi2 list [scope] [--json]
   exit 0

== 4H adi2 preset --help: <scratch>/nodev 0 usage: adi2 preset <worktree>/adi2 preset --help
   | command exit 0
   | usage: adi2 preset load|save 1..9
   exit 0

== 4H adi2 factory --help: <scratch>/nodev 0 usage: adi2 factory <worktree>/adi2 factory --help
   | command exit 0
   | usage: adi2 factory --yes
   exit 0

== 4H adi2 raw --help: <scratch>/nodev 0 usage: adi2 raw <worktree>/adi2 raw --help
   | command exit 0
   | usage: adi2 raw F0 ... F7
   exit 0

== 4H adi2 profile --help: <scratch>/nodev 0 usage: adi2 profile <worktree>/adi2 profile --help
   | command exit 0
   | usage: adi2 profile list [--json] | show NAME [--json] | save NAME [--with-levels] [--note TEXT] [scope.param ...] | load NAME
   exit 0

== 4H adi2 profile list -h: <scratch>/nodev 0 usage: adi2 profile list <worktree>/adi2 profile list -h
   | command exit 0
   | usage: adi2 profile list [--json]
   exit 0

== 4H adi2 profile show -h: <scratch>/nodev 0 usage: adi2 profile show <worktree>/adi2 profile show -h
   | command exit 0
   | usage: adi2 profile show NAME [--json]
   exit 0

== 4H adi2 profile save -h: <scratch>/nodev 0 usage: adi2 profile save <worktree>/adi2 profile save -h
   | command exit 0
   | usage: adi2 profile save NAME [--with-levels] [--note TEXT] [scope.param ...]
   exit 0

== 4H adi2 profile load -h: <scratch>/nodev 0 usage: adi2 profile load <worktree>/adi2 profile load -h
   | command exit 0
   | usage: adi2 profile load NAME
   exit 0

== 4H adi2 help set: <scratch>/nodev 0 usage: adi2 set <worktree>/adi2 help set
   | command exit 0
   | usage: adi2 set [--force] scope.param value [scope.param value ...]
   exit 0

== 4H adi2 help profile load: <scratch>/nodev 0 usage: adi2 profile load <worktree>/adi2 help profile load
   | command exit 0
   | usage: adi2 profile load NAME
   exit 0

== 4H adi2 set ph12.volume 0 --help: <scratch>/nodev 0 usage: adi2 set <worktree>/adi2 set ph12.volume 0 --help
   | command exit 0
   | usage: adi2 set [--force] scope.param value [scope.param value ...]
   exit 0

== 4H adi2 profile load usb --help: <scratch>/nodev 0 usage: adi2 profile load <worktree>/adi2 profile load usb --help
   | command exit 0
   | usage: adi2 profile load NAME
   exit 0

== 4H adi2 factory --yes --help: <scratch>/nodev 0 usage: adi2 factory <worktree>/adi2 factory --yes --help
   | command exit 0
   | usage: adi2 factory --yes
   exit 0

== 4U adi2 frobnicate: <scratch>/nodev 2 unknown command frobnicate <worktree>/adi2 frobnicate
   | command exit 2
   | unknown command frobnicate
   | adi2: control an RME ADI-2 Pro over its USB MIDI port (RME SysEx protocol v1.2).
   | ...
   |
   | Pass -h / --help to any subcommand for usage (exits 0 without opening MIDI).
   exit 0

== 4U adi2 help nosuch: <scratch>/nodev 2 unknown command nosuch <worktree>/adi2 help nosuch
   | command exit 2
   | unknown command nosuch
   | adi2: control an RME ADI-2 Pro over its USB MIDI port (RME SysEx protocol v1.2).
   | ...
   |
   | Pass -h / --help to any subcommand for usage (exits 0 without opening MIDI).
   exit 0

== 4U adi2 dump --bogus: <scratch>/nodev 2 usage: adi2 dump <worktree>/adi2 dump --bogus
   | command exit 2
   | usage: adi2 dump [--json]
   exit 0

== 4U adi2 status --json --bogus: <scratch>/nodev 2 usage: adi2 status <worktree>/adi2 status --json --bogus
   | command exit 2
   | usage: adi2 status [--json]
   exit 0

== 4U adi2 get --json (no key): <scratch>/nodev 2 usage: adi2 get <worktree>/adi2 get --json
   | command exit 2
   | usage: adi2 get [--json] scope.param [scope.param ...]
   exit 0

== 4U adi2 set ph12.volume (no value): <scratch>/nodev 2 usage: adi2 set <worktree>/adi2 set ph12.volume
   | command exit 2
   | usage: adi2 set [--force] scope.param value [scope.param value ...]
   exit 0

== 4U adi2 set --bogus 1: <scratch>/nodev 2 usage: adi2 set <worktree>/adi2 set --bogus 1
   | command exit 2
   | usage: adi2 set [--force] scope.param value [scope.param value ...]
   exit 0

== 4U adi2 watch --json: <scratch>/nodev 2 usage: adi2 watch <worktree>/adi2 watch --json
   | command exit 2
   | usage: adi2 watch
   exit 0

== 4U adi2 preset load 10: <scratch>/nodev 2 usage: adi2 preset <worktree>/adi2 preset load 10
   | command exit 2
   | usage: adi2 preset load|save 1..9
   exit 0

== 4U adi2 factory (no --yes): <scratch>/nodev 2 factory --yes <worktree>/adi2 factory
   | command exit 2
   | factory reset wipes device settings: adi2 factory --yes
   exit 0

== 4U adi2 raw zz: <scratch>/nodev 2 usage: adi2 raw <worktree>/adi2 raw zz
   | command exit 2
   | usage: adi2 raw F0 ... F7 (hex bytes 00..FF)
   exit 0

== 4U adi2 list --bogus: <scratch>/nodev 2 usage: adi2 list <worktree>/adi2 list --bogus
   | command exit 2
   | usage: adi2 list [scope] [--json]
   exit 0

== 4U adi2 list nosuch: <scratch>/nodev 2 unknown scope nosuch <worktree>/adi2 list nosuch
   | command exit 2
   | unknown scope nosuch; scopes: input, input_eq_l, input_eq_r, line, line_eq_l, line_eq_r, ph12, ph12_eq_l, ph12_eq_r, ph34, ph34_eq_l, ph34_eq_r, device
   exit 0

== 4U adi2 profile list --bogus: <scratch>/nodev 2 usage: adi2 profile list <worktree>/adi2 profile list --bogus
   | command exit 2
   | usage: adi2 profile list [--json]
   exit 0

== 4U adi2 profile load (no name): <scratch>/nodev 2 usage: adi2 profile load <worktree>/adi2 profile load
   | command exit 2
   | usage: adi2 profile load NAME
   exit 0

== 4U adi2 profile save x --bogus: <scratch>/nodev 2 unknown option --bogus <worktree>/adi2 profile save x --bogus
   | command exit 2
   | unknown option --bogus
   | usage: adi2 profile save NAME [--with-levels] [--note TEXT] [scope.param ...]
   exit 0

== 4V adi2 set nosuch.param 1 (expect 2, before the sequencer): <scratch>/nodev 2 unknown scope nosuch <worktree>/adi2 set nosuch.param 1
   | command exit 2
   | unknown scope nosuch; scopes: input, input_eq_l, input_eq_r, line, line_eq_l, line_eq_r, ph12, ph12_eq_l, ph12_eq_r, ph34, ph34_eq_l, ph34_eq_r, device
   exit 0

== 4V adi2 get nosuch.param (expect 2, before the sequencer): <scratch>/nodev 2 unknown scope nosuch <worktree>/adi2 get nosuch.param
   | command exit 2
   | unknown scope nosuch; scopes: input, input_eq_l, input_eq_r, line, line_eq_l, line_eq_r, ph12, ph12_eq_l, ph12_eq_r, ph34, ph34_eq_l, ph34_eq_r, device
   exit 0

== 4V adi2 set ph12.volume abc (expect 2, before the sequencer): <scratch>/nodev 2 invalid number 'abc' <worktree>/adi2 set ph12.volume abc
   | command exit 2
   | ph12.volume: invalid number 'abc'
   exit 0

== 4V stdout empty on all three rejects: sh -c for a in "set nosuch.param 1" "get nosuch.param" "set ph12.volume abc"; do o=$("$1" $a 2>/dev/null); [ -z "$o" ] || { echo "stdout from $a: $o"; exit 1; }; done _ <worktree>/adi2
   |
   exit 0

== 4V adi2 get ph12.volume (valid key, reaches the dead port): <scratch>/expect port 200:0 <worktree>/adi2 get ph12.volume
   | command exit 1
   | cannot connect to ADI-2 Pro MIDI port 200:0: Invalid argument
   exit 0

== 4J1 adi2 list --json: <scratch>/isjson "device" <worktree>/adi2 list --json
   | command exit 0
   | json dict 13 items
   exit 0

== 4J2 adi2 list ph12 --json: <scratch>/isjson "volume" <worktree>/adi2 list ph12 --json
   | command exit 0
   | json dict 1 items
   exit 0

== 4J3 adi2 profile list --json: <scratch>/isjson "name": "usb" <worktree>/adi2 profile list --json
   | command exit 0
   | json list 2 items
   exit 0

== 4J4 adi2 profile show usb --json: <scratch>/isjson "settings" <worktree>/adi2 profile show usb --json
   | command exit 0
   | json dict 3 items
   exit 0

== 4J5 adi2 dump --json (dead port, expect cannot connect): <scratch>/expect port 200:0 <worktree>/adi2 dump --json
   | command exit 1
   | cannot connect to ADI-2 Pro MIDI port 200:0: Invalid argument
   exit 0

== 5 scratch HOME holds only the adi2 link: sh -c out=$(cd "$1" && find . \( -type f -o -type l \) ! -path ./.local/bin/adi2); [ -z "$out" ] || { echo "$out"; exit 1; } _ <scratch>/home
   |
   exit 0

== 6 guard stubs unused: sh -c ! [ -s "$1" ] || { cat "$1"; exit 1; } _ <scratch>/guard/called
   |
   exit 0

== 7a no absolute home or mount paths: git grep --untracked -n -I -E (^|[[:space:]"'=(])/(hom[e]|mn[t]|Users|roo[t])/
   |
   exit 1

== 7b no IPv4 addresses: git grep --untracked -n -I -E (^|[^0-9.-])[0-9]{1,3}([.][0-9]{1,3}){3}([^0-9.]|$)
   |
   exit 1

== 7c no tailnet or mDNS host names: git grep --untracked -n -I -E [.]ts[.]ne[t]|[.]loca[l]([[:space:]]|$)
   |
   exit 1

== 7d no real RME card names (serial): git grep --untracked -n -I -E RME_ADI-2_Pr[o]__[^<_]
   |
   exit 1

== 7e no private values (PRIV_PATTERNS): git grep --untracked -n -i -I -F -f <private-patterns>
   |
   exit 1

== summary
  PASS 0 no sequencer client 200 (exit 0)
  PASS 1a bash -n (1 shell files) (exit 0)
  PASS 1b python ast.parse (7 files) (exit 0)
  PASS 2 shellcheck -S error (exit 0)
  PASS 3a tools/test_adi2_cli.py (exit 0)
  PASS 3b tools/test_adi2_flash.py (exit 0)
  PASS 4a adi2 --help (exit 0)
  PASS 4b adi2 list (exit 0)
  PASS 4c adi2 list ph12 (exit 0)
  PASS 4d adi2 profile list (exit 0)
  PASS 4e adi2 profile show usb (exit 0)
  PASS 4f adi2 profile show analog-to-line (exit 0)
  PASS 4g adi2 profile show no-such (expect 1) (exit 1)
  PASS 4h adi2 profile load a/b (bad name, before the device) (exit 0)
  PASS 4i adi2 dump (dead port, expect cannot connect) (exit 0)
  PASS 4j adi2 --no-such-flag (expect 2, before the sequencer) (exit 0)
  PASS 4k install.sh --help (exit 0)
  PASS 4l install.sh --bogus (expect 2) (exit 2)
  PASS 4m install.sh (scratch HOME) (exit 0)
  PASS 4n installed link points at the worktree (exit 0)
  PASS 4o installed adi2 profile list (exit 0)
  PASS 4p adi2_readback.py --plan (exit 0)
  PASS 4q readback plan: no OUT but 0x40/0x18/0x0001 (expect 1) (exit 1)
  PASS 4r adi2_readback.py --groups X (expect 1) (exit 1)
  PASS 4s adi2_flash.py --help (exit 0)
  PASS 4H adi2 dump --help (exit 0)
  PASS 4H adi2 get --help (exit 0)
  PASS 4H adi2 set --help (exit 0)
  PASS 4H adi2 status --help (exit 0)
  PASS 4H adi2 watch --help (exit 0)
  PASS 4H adi2 list --help (exit 0)
  PASS 4H adi2 preset --help (exit 0)
  PASS 4H adi2 factory --help (exit 0)
  PASS 4H adi2 raw --help (exit 0)
  PASS 4H adi2 profile --help (exit 0)
  PASS 4H adi2 profile list -h (exit 0)
  PASS 4H adi2 profile show -h (exit 0)
  PASS 4H adi2 profile save -h (exit 0)
  PASS 4H adi2 profile load -h (exit 0)
  PASS 4H adi2 help set (exit 0)
  PASS 4H adi2 help profile load (exit 0)
  PASS 4H adi2 set ph12.volume 0 --help (exit 0)
  PASS 4H adi2 profile load usb --help (exit 0)
  PASS 4H adi2 factory --yes --help (exit 0)
  PASS 4U adi2 frobnicate (exit 0)
  PASS 4U adi2 help nosuch (exit 0)
  PASS 4U adi2 dump --bogus (exit 0)
  PASS 4U adi2 status --json --bogus (exit 0)
  PASS 4U adi2 get --json (no key) (exit 0)
  PASS 4U adi2 set ph12.volume (no value) (exit 0)
  PASS 4U adi2 set --bogus 1 (exit 0)
  PASS 4U adi2 watch --json (exit 0)
  PASS 4U adi2 preset load 10 (exit 0)
  PASS 4U adi2 factory (no --yes) (exit 0)
  PASS 4U adi2 raw zz (exit 0)
  PASS 4U adi2 list --bogus (exit 0)
  PASS 4U adi2 list nosuch (exit 0)
  PASS 4U adi2 profile list --bogus (exit 0)
  PASS 4U adi2 profile load (no name) (exit 0)
  PASS 4U adi2 profile save x --bogus (exit 0)
  PASS 4V adi2 set nosuch.param 1 (expect 2, before the sequencer) (exit 0)
  PASS 4V adi2 get nosuch.param (expect 2, before the sequencer) (exit 0)
  PASS 4V adi2 set ph12.volume abc (expect 2, before the sequencer) (exit 0)
  PASS 4V stdout empty on all three rejects (exit 0)
  PASS 4V adi2 get ph12.volume (valid key, reaches the dead port) (exit 0)
  PASS 4J1 adi2 list --json (exit 0)
  PASS 4J2 adi2 list ph12 --json (exit 0)
  PASS 4J3 adi2 profile list --json (exit 0)
  PASS 4J4 adi2 profile show usb --json (exit 0)
  PASS 4J5 adi2 dump --json (dead port, expect cannot connect) (exit 0)
  PASS 5 scratch HOME holds only the adi2 link (exit 0)
  PASS 6 guard stubs unused (exit 0)
  PASS 7a no absolute home or mount paths (exit 1)
  PASS 7b no IPv4 addresses (exit 1)
  PASS 7c no tailnet or mDNS host names (exit 1)
  PASS 7d no real RME card names (serial) (exit 1)
  PASS 7e no private values (PRIV_PATTERNS) (exit 1)
OFFLINE TIER GREEN
```

## Privacy grep

Steps 7a to 7e above are the repo wide privacy grep, run over every tracked and new file of the
branch (this file included only after it was written, see the rerun below). The private value list
(home path, mount path, vault name, host name, tailnet name, mail domain, machine name and the USB
serials of the devices on the machine, the RME's included; 17 values) is kept outside the repo and
appears here as `<private-patterns>`. The repo owner's public handle is left out of that list: it is
in LICENSE and in the README clone URL on purpose.

After this file was written and committed the block was run twice more on the final tree (same
command): 77 PASS, `OFFLINE TIER GREEN` and `block exit 0` both times, with 7a to 7e all exiting 1
over every file, this one included. The full private list, the owner's handle added back, was also
grepped over the two files of this skill:

```text
$ git grep -n -i -I -F -f <private-patterns-with-handle> -- .claude/skills/verify/
exit 1
```
