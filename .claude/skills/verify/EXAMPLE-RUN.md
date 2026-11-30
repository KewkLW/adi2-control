# Example run: the offline tier on this branch

A recorded run of the offline block in `SKILL.md`, so a reader (and the reviewer) can see what a
passing run looks like and that every step really ran. Recorded on the branch that added the skill
(`b21-verify-pilot-for-adi2-control-review`), from its worktree root, with the block extracted
unedited exactly as its "The block" section says:

```bash
F=$(mktemp) && trap 'rm -f -- "$F"' EXIT
sed -n '/^# --- offline tier begin ---$/,/^# --- offline tier end ---$/p' .claude/skills/verify/SKILL.md >"$F"
grep -c '^# --- offline tier begin ---$' .claude/skills/verify/SKILL.md   # printed 1
head -3 "$F"    # the begin marker and the recursion guard
if grep -nE 'SKILL\.md|\$F|\$0|BASH_SOURCE' "$F"; then echo "STOP: the block refers to itself, not run"
else PRIV_PATTERNS=<private-patterns> \
  systemd-run --user --scope -q -p TasksMax=2000 timeout 600 bash "$F" >run.txt 2>&1; echo "block exit $?"; fi
```

The extracted file was 93 lines: the begin marker, the recursion guard, and nothing that reads
`SKILL.md` or starts itself (the self-reference grep found nothing). It ran under the 2000 task cap
and the 10 minute timeout and printed `block exit 0`. A first run of the same command gave the same 32
PASS lines and `block exit 0`; the output below is the second run. The two outputs differ only in the
name of a temp file the flash test prints.

The machine has an RME ADI-2 Pro on USB. The block never reached it: every step ran with
`ADI2_SEQ_PORT=200:0` (step 0 confirmed no such sequencer client), so the two steps that open the
device (4i `dump`, 4j an unknown flag) failed with `cannot connect ... port 200:0` before sending a
byte, and step 6 shows no stub for `sudo`, `amidi`, `aplay`, `pw-play`, `pw-cat`, `systemctl`,
`wpctl` or `pactl` was called. The hardware tier was not run: no board note names this worker the
RME device holder.

Checked separately, so the guards are known to bite (not part of the block):

- Recursion guard: the extracted block run with `VERIFY_OFFLINE_RUNNING=1` printed
  `offline block: already running (recursion guard), refusing` and exited 2.
- Task cap: the same `systemd-run` scope with `TasksMax=5` around 10 background `sleep` jobs gave
  `bash: fork: retry: Resource temporarily unavailable`.
- Privacy greps: an untracked file with a home path, an IPv4 address, a tailnet host name and a
  real looking RME card name made each of 7a to 7d exit 0 with the planted line; the file was then
  removed.

Scrubbing: the block itself writes the worktree as `<worktree>`, its scratch dir as `<scratch>` and
the home dir as `~`. Two more substitutions were made here: the private pattern file's path is
`<private-patterns>` and a Python temp dir is `<tmp>`. Trailing spaces were stripped.

## Block output

Expected non zero exits: 4g `profile show no-such` and 4r an unknown readback group exit 1, 4l an
unknown installer flag exits 2, 4q and 7a to 7e exit 1 because their grep found nothing. 4a to 4j and
4m, 4o, 4p, 4s run through the block's `expect` helper: its first line `command exit N` is the
command's own exit code, and the step passes only when the expected text is in the output (4h, 4i and
4j show the command itself exiting 1, which is the point of those steps).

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
   | .......
   | ----------------------------------------------------------------------
   | Ran 7 tests in 0.001s
   | ...
   | line.volume = -8.5   <- did not take
   | line.volume = -8.5   <- did not take
   exit 0

== 3b tools/test_adi2_flash.py: python3 -I <worktree>/tools/test_adi2_flash.py
   | <worktree>/tools/test_adi2_flash.py:190: ResourceWarning: unclosed file <_io.BufferedWriter name='<tmp>/pass1_A.bin'>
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
   |   adi2 profile load NAME      apply it (basic_mode first; phones +6 dB volume guard applies)
   |   adi2 raw F0 ... F7          send raw SysEx, print replies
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

== 4j adi2 --no-such-flag (reaches the dead port): <scratch>/expect port 200:0 <worktree>/adi2 --no-such-flag
   | command exit 1
   | cannot connect to ADI-2 Pro MIDI port 200:0: Invalid argument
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
  PASS 4j adi2 --no-such-flag (reaches the dead port) (exit 0)
  PASS 4k install.sh --help (exit 0)
  PASS 4l install.sh --bogus (expect 2) (exit 2)
  PASS 4m install.sh (scratch HOME) (exit 0)
  PASS 4n installed link points at the worktree (exit 0)
  PASS 4o installed adi2 profile list (exit 0)
  PASS 4p adi2_readback.py --plan (exit 0)
  PASS 4q readback plan: no OUT but 0x40/0x18/0x0001 (expect 1) (exit 1)
  PASS 4r adi2_readback.py --groups X (expect 1) (exit 1)
  PASS 4s adi2_flash.py --help (exit 0)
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

After this file was written the block was run again on the final tree (same command): 32 PASS,
`OFFLINE TIER GREEN`, `block exit 0`, with 7a to 7e all exiting 1 over every file, this one and
`REVIEW.md` included. The full private list, the owner's handle added back, was also grepped over the
three files this branch adds:

```text
$ git grep -n -i -I -F -f <private-patterns-with-handle> -- REVIEW.md .claude/skills/verify/
exit 1
```
