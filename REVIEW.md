# REVIEW.md: what a reviewer checks in an adi2-control diff

adi2-control drives an RME ADI-2 Pro on a stranger's Linux machine: `adi2` talks RME SysEx over
the unit's USB MIDI port, `tools/` holds the firmware research (a flash simulator, two read only
USB readers). The unit is someone's live studio interface, possibly playing into headphones. Each
rule below is checked against the lines a diff adds or changes. A diff that breaks one is a
reject. The rules describe master as it stands; a diff may tighten them, never loosen them.

## 1. Firmware: no write path, ever

- `tools/adi2_flash.py` has no device I/O: no `fcntl`, `ctypes`, `usb`, `socket`, `mmap` or
  `subprocess` import, no `ioctl`, no `open` of anything under `/dev`. Its write sequence is a list
  of `Packet` records and nothing in the repo turns a `Packet` into a USB transfer. A diff that adds
  such a path, or code that replays a dry-run log to a device, is a reject.
- The planner never names the fallback sectors 0x00 to 0x07 (multiboot header and golden image).
  `REGIONS` is the only list of sectors it may touch; a diff may not widen it.
- The readers (`tools/adi2_readback.py`, `tools/adi2_fw.py`) send only the requests their
  docstrings list: vendor IN 0x1C (revision), vendor IN 0x19 (busy poll), bulk IN EP 0x88, and the
  one vendor OUT 0x18 with wValue 0x0001 (read page). Any other vendor OUT, any other wValue on
  0x18 (0x0002, 0x0003 and 0x0033 are program and erase), 0x17, 0x21, or any bulk OUT is a reject.
- In `tools/adi2_readback.py` the setup bytes are constants in `_ctrl_in4` and `_cmd_read_page`;
  only wIndex (the page) is a variable, range checked before the `ioctl`. `tools/adi2_fw.py` goes
  through a generic `ctrl()` helper with one fixed page (0x17FF) and is not covered by the AST
  scans: every call a diff adds or changes there is read against the list above by hand, and the
  arguments stay literal constants.
- Every vendor request a diff adds is a known IN (read) request with a comment naming what it
  reads, and comes with a matching assertion in `tools/test_adi2_flash.py`.
- `tools/test_adi2_flash.py` enforces this for `adi2_flash.py` and `adi2_readback.py` with AST
  scans (`SimulatorHasNoDeviceIO`, `ReaderCanOnlyRead`). A diff that relaxes one of those scans, or moves device code where the scan
  does not look, is a reject.
- RME firmware images are not redistributed: nothing from the flash tool archive (images,
  binaries, extracted blobs) is committed. They live in the cache dir.

## 2. MIDI and USB safety of the `adi2` CLI

- Volume guard: `adi2 set` refuses a line or phones volume raise over 6.0 dB in one step, and
  refuses when the current volume is unknown, unless `--force`. `profile load` never raises a
  volume over 6 dB and never sets one blind; it skips that key and says so. A diff may not raise
  `MAX_RAISE_TENTHS`, add a path that sends a volume without the guard, or let `profile load`
  take `--force`.
- Profile load order: quieter first (mute or dim on, volume down), then `device.basic_mode`, then
  routing, then anything that can get louder (volume up, mute or dim off, ref levels, the line vs
  phones mutes). A key that can make the unit louder goes in the last group.
- Validate before setting: a bad key, value or profile name exits non zero with no 0x02 (set)
  message sent (`canon` and `profile_path` run before the first set; `profile load` may already
  have sent the 0x03 read request). A file never half applies.
- `profile save` stores routing and mode only; volumes, ref levels, mute and dim only with
  `--with-levels`. A profile loaded later must not make anything louder by default.
- Destructive commands stay explicit: `factory` needs `--yes`, `preset save` names a slot, `raw`
  sends exactly the bytes given. No command sends SysEx 0x04 (preset, factory) or a raw message as
  a side effect of another command.
- The port is shared, never seized: `adi2` uses the ALSA sequencer so it coexists with a DAW. A
  raw MIDI open (`amidi`, `/dev/snd/midi*`) or an exclusive grab is a reject. When another program
  holds the port raw, `adi2` names it and exits; it never kills it.
- `ADI2_SEQ_PORT` is a test hook only (a virtual or absent port). Code may not depend on it in
  normal use, and tests may not point it at the real unit.
- Nothing plays audio: no stream, tone or sweep, in the CLI, the installer or a test.
- `install.sh` restarts PipeWire only with `--pipewire --restart`, asked for by the user. No other
  path restarts, stops or kills `pipewire` or `pipewire-pulse`, and no test runs `--pipewire`
  outside a scratch HOME or `--restart` at all. Files it replaces are backed up first.

## 3. Reconnect and profile load: verified, not assumed

- A `device.basic_mode` change makes the unit re-enumerate on USB. It is sent alone, then
  `reconnect` waits for the drop, reopens until the unit answers with the new mode, and fails with
  a non zero exit and a reason after its timeout. A diff may not send other keys in the same
  message as `basic_mode`, drop the wait, or treat a timeout as success.
- After `set` and `profile load`, every key is read back from the device. A key that did not take
  is printed with `<- did not take` and the command exits 1. `profile load` re-reads every key in
  the profile (a mode switch can move others by itself), retries the drift once, then reports it.
  Removing the read back, the retry limit or the non zero exit is a reject; a second retry loop is
  a reject too (it hides a real fault).
- No reply from the unit is an error (`NO_REPLY`, exit non zero), never an empty success.

## 4. Tests must prove they ran

- Device behaviour is tested against the fake device in `tools/test_adi2_cli.py` (`Fake`,
  patched `Dev` and `read_all`), asserting on what was sent (the 0x02 payloads) and the exit code.
  No test opens MIDI, a sequencer port or a USB device, and no test writes to a real unit.
- A diff that changes the volume guard, the load order, `reconnect`, the read back or a command's
  validation adds or extends a test that fails without the change.
- A test asserts on real output or state (bytes sent, exit status, files written), not on a
  function merely returning. A test that would pass with the code missing is a reject.
- No weakening: a diff may not loosen an assertion, delete a check, widen a match, add
  `|| true`, skip a case, add sleeps, raise timeouts or retry to get green. A flaky test is fixed at
  its root cause; deleting or disabling it is a reject.
- Tests run with `python3 -I` and need no network and no device; the flash tests fall back to
  synthetic images when the cache has none.

## 5. Privacy

- No home or vault paths, hostnames, IPs, device serials, keyring account names, session ids or
  real names in code, docs, tests, fixtures, profiles or recorded logs. Use `~`, `<host>`,
  `<serial>` and placeholders.
- The unit's serial is in its ALSA card and PipeWire node names
  (`alsa_card.usb-RME_ADI-2_Pro__<serial>__<usb-id>-00`). Configs keep the placeholder and
  `install.sh` fills it in on the user's machine; a committed file with a real card name is a
  reject. The same goes for `dump --json` output, read back dumps and dry-run logs pasted into docs.
- The author's public handle appears only in the LICENSE copyright line and the README clone URL
  (both predate this file); a diff adds it nowhere else.
