#!/usr/bin/env python3
"""Offline tests for the adi2 CLI safety rules. A fake device stands in for the ADI-2: nothing here
opens MIDI or touches a real unit. Never test volume guards with real writes.

    python3 -I tools/test_adi2_cli.py
"""
import contextlib, importlib.machinery, importlib.util, io, json, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.realpath(__file__))
loader = importlib.machinery.SourceFileLoader("adi2", os.path.join(HERE, "..", "adi2"))
spec = importlib.util.spec_from_loader("adi2", loader)
adi2 = importlib.util.module_from_spec(spec)
loader.exec_module(adi2)


class Fake:
    """Remembers what was sent; read_all returns `state` (patched in per test)."""
    card = -1
    def __init__(self, card=-1):
        self.card = card
        self.sent = []
        self.closed = False
    def send(self, cmd, payload=()): self.sent.append((cmd, list(payload)))
    def close(self): self.closed = True


def _decoded_writes(dev):
    out = []
    for c, p in dev.sent:
        if c == 0x02:
            addr, idx, raw, chan = adi2.decode_container(*p)
            sc, n, v = adi2.to_human(addr, idx, raw, chan)
            out.append((f"{sc}.{n}", v))
    return out


def run(argv, state):
    fake = Fake()
    orig_dev, orig_read = adi2.Dev, adi2.read_all
    adi2.Dev = lambda: fake
    adi2.read_all = lambda dev: (json.loads(json.dumps(state)), None)
    code = 0
    try:
        adi2.main(argv)
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 1
    finally:
        adi2.Dev, adi2.read_all = orig_dev, orig_read
    return code, [p for c, p in fake.sent if c == 0x02]


class VolumeGuard(unittest.TestCase):
    def test_refuses_big_raise_on_line_and_phones(self):
        for sc in ("line", "ph12", "ph34"):
            code, writes = run(["set", f"{sc}.volume", "0"], {sc: {"volume": -8.5}})
            self.assertNotEqual(code, 0); self.assertEqual(writes, [], sc)

    def test_refuses_when_current_volume_unknown(self):
        code, writes = run(["set", "line.volume", "-20"], {"line": {}, "device": {}})
        self.assertNotEqual(code, 0); self.assertEqual(writes, [])

    def test_allows_exactly_6_db_and_any_decrease(self):
        _, writes = run(["set", "line.volume", "-4.3"], {"line": {"volume": -10.3}})
        self.assertEqual(len(writes), 1)  # +6.0 dB exactly (float noise must not refuse it)
        _, writes = run(["set", "line.volume", "-60"], {"line": {"volume": -8.5}})
        self.assertEqual(len(writes), 1)

    def test_force_is_accepted(self):
        _, writes = run(["set", "line.volume", "0", "--force"], {"line": {"volume": -8.5}})
        self.assertEqual(len(writes), 1)


class ProfileLoad(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        adi2.PROFILE_DIR = self.tmp.name
        adi2.time.sleep = lambda s: None

    def tearDown(self): self.tmp.cleanup()

    def write(self, name, settings):
        with open(os.path.join(self.tmp.name, name + ".json"), "w") as f:
            json.dump({"settings": settings}, f)

    def test_bad_key_sends_nothing(self):
        self.write("bad", {"device.meter_color": "cyan", "line.bogus": "x"})
        code, writes = run(["profile", "load", "bad"], {"device": {"meter_color": "green"}})
        self.assertNotEqual(code, 0); self.assertEqual(writes, [])

    def test_volume_raise_in_profile_is_skipped(self):
        self.write("loud", {"line.volume": 0.0})
        code, writes = run(["profile", "load", "loud"], {"line": {"volume": -30.0}})
        self.assertEqual(writes, [])

    def test_quieter_first_routing_before_louder(self):
        self.write("p", {"line.volume": 0.0, "line.source": "analog", "line.mute": "on"})
        state = {"line": {"volume": -3.0, "source": "auto", "mute": "off"}}
        _, writes = run(["profile", "load", "p"], state)
        names = []
        for w in writes:
            addr, idx, raw, chan = adi2.decode_container(*w)
            names.append(adi2.to_human(addr, idx, raw, chan)[1])
        self.assertEqual(names[:2], ["mute", "source"])  # mute on first, then routing, volume last
        self.assertEqual(names[2], "volume")


class CliValidationBeforeDev(unittest.TestCase):
    def setUp(self):
        self._orig_dev = adi2.Dev
        def boom():
            raise AssertionError("Dev() must not be called for invalid commands or flags")
        adi2.Dev = boom

    def tearDown(self):
        adi2.Dev = self._orig_dev

    def test_unknown_commands_and_flags_exit_2_without_opening_dev(self):
        cases = [
            ["--typo"],
            ["bogus"],
            ["list", "--typo"],
            ["list", "line", "extra"],
            ["dump", "--typo"],
            ["get"],
            ["get", "--typo"],
            ["get", "notascope"],
            ["set"],
            ["set", "--typo"],
            ["set", "--typo", "1"],
            ["set", "line.volume"],
            ["status", "--typo"],
            ["watch", "--typo"],
            ["preset", "--typo"],
            ["preset", "load", "99"],
            ["factory"],
            ["factory", "--typo"],
            ["factory", "--yes", "--typo"],
            ["raw"],
            ["raw", "--typo"],
            ["raw", "ZZ"],
            ["raw", "100"],
            ["profile"],
            ["profile", "--typo"],
            ["profile", "list", "--typo"],
            ["profile", "load", "--typo"],
            ["profile", "load", "p", "--extra"],
            ["profile", "save", "p", "--typo"],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                err = io.StringIO()
                with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as cm:
                    adi2.main(argv)
                self.assertEqual(cm.exception.code, 2, argv)
                self.assertTrue(err.getvalue().strip(), argv)

    def test_help_exits_zero_without_opening_dev(self):
        for argv in ([], ["-h"], ["--help"], ["help"]):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                adi2.main(argv)
            self.assertIn("adi2 dump", out.getvalue())

    def test_subcommand_help_exits_zero_without_opening_dev(self):
        cases = [
            ["list", "-h"], ["list", "--help"], ["help", "list"],
            ["dump", "-h"], ["dump", "--help"], ["help", "dump"],
            ["get", "-h"], ["get", "--help"], ["help", "get"],
            ["set", "-h"], ["set", "--help"], ["help", "set"],
            ["status", "-h"], ["status", "--help"], ["help", "status"],
            ["watch", "-h"], ["watch", "--help"], ["help", "watch"],
            ["preset", "-h"], ["preset", "--help"], ["help", "preset"],
            ["factory", "-h"], ["factory", "--help"], ["help", "factory"],
            ["raw", "-h"], ["raw", "--help"], ["help", "raw"],
            ["profile", "-h"], ["profile", "--help"], ["profile", "help"], ["help", "profile"],
            ["profile", "list", "-h"], ["profile", "list", "--help"], ["profile", "help", "list"], ["help", "profile", "list"],
            ["profile", "show", "-h"], ["profile", "show", "--help"], ["profile", "help", "show"], ["help", "profile", "show"],
            ["profile", "save", "-h"], ["profile", "save", "--help"], ["profile", "help", "save"], ["help", "profile", "save"],
            ["profile", "load", "-h"], ["profile", "load", "--help"], ["profile", "help", "load"], ["help", "profile", "load"],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    adi2.main(argv)
                self.assertIn("usage: adi2 ", out.getvalue(), argv)
                self.assertEqual(err.getvalue(), "", argv)

    def test_json_rejects_invalid_and_mutating_commands_before_dev(self):
        cases = [
            ["help", "bogus"],
            ["profile", "help", "bogus"],
            ["list", "bogus"],
            ["list", "bogus", "--json"],
            ["get", "--json"],
            ["set", "--json", "line.source", "auto"],
            ["watch", "--json"],
            ["preset", "--json", "load", "1"],
            ["factory", "--json"],
            ["raw", "--json", "F0", "F7"],
            ["profile", "show", "--json"],
            ["profile", "load", "usb", "--json"],
            ["profile", "save", "p", "--json"],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                err = io.StringIO()
                with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as cm:
                    adi2.main(argv)
                self.assertEqual(cm.exception.code, 2, argv)
                self.assertTrue(err.getvalue().strip(), argv)

    def test_unknown_keys_in_get_and_set_exit_2_before_dev(self):
        cases = [
            (["get", "nosuch.param"], "unknown scope nosuch"),
            (["get", "--json", "nosuch.param"], "unknown scope nosuch"),
            (["get", "ph12.nosuch"], "unknown param ph12.nosuch"),
            (["get", "ph12.volume", "nosuch.param"], "unknown scope nosuch"),
            (["get", "ph12.volume", "ph12.nosuch"], "unknown param ph12.nosuch"),
            (["get", "ph12."], "unknown param ph12."),
            (["get", ".volume"], "unknown scope"),
            (["set", "nosuch.param", "1"], "unknown scope nosuch"),
            (["set", "ph12.nosuch", "1"], "unknown param ph12.nosuch"),
            (["set", "notakey", "1"], "bad key"),
            (["set", "ph12.volume", "-20", "nosuch.param", "1"], "unknown scope nosuch"),
            (["set", "device.sample_rate", "48k"], "display only"),
        ]
        for argv, expected in cases:
            with self.subTest(argv=argv):
                err = io.StringIO()
                with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as cm:
                    adi2.main(argv)
                self.assertEqual(cm.exception.code, 2, argv)
                msg = err.getvalue().strip()
                self.assertIn(expected, msg, argv)
                self.assertNotIn("Traceback", msg, argv)

    def test_invalid_values_in_set_exit_2_before_dev_without_traceback(self):
        cases = [
            # float params
            (["set", "ph12.volume", "abc"], "invalid number"),
            (["set", "ph12.volume", ""], "invalid number"),
            (["set", "ph12.volume", "db"], "invalid number"),
            (["set", "ph12.volume", "nan"], "invalid number"),
            (["set", "ph12.volume", "inf"], "invalid number"),
            (["set", "ph12.volume", "-inf"], "invalid number"),
            (["set", "ph12.volume", "1db2"], "invalid number"),
            (["set", "ph12.volume", "99999"], "out of range"),
            (["set", "line.balance", "nope"], "invalid number"),
            (["set", "ph12.volume", "-20", "line.balance", "abc"], "invalid number"),
            # enum params
            (["set", "ph12.mute", "maybe"], "not in"),
            (["set", "line.source", "bogus"], "not in"),
            (["set", "line.source", "-1"], "not in"),
            (["set", "line.source", "99"], "not in"),
            (["set", "ph12.crossfeed", "6"], "not in"),
            # hz params
            (["set", "line_eq_l.b1_freq", "abc"], "invalid frequency"),
            (["set", "line_eq_l.b1_freq", ""], "invalid frequency"),
            (["set", "line_eq_l.b1_freq", "hz"], "invalid frequency"),
            (["set", "line_eq_l.b1_freq", "khz"], "invalid frequency"),
            (["set", "line_eq_l.b1_freq", "nan"], "invalid frequency"),
            (["set", "line_eq_l.b1_freq", "inf"], "invalid frequency"),
            (["set", "line_eq_l.b1_freq", "-100"], "out of range"),
            (["set", "line_eq_l.b1_freq", "99999"], "out of range"),
            # raw int params
            (["set", "device.ir5", "abc"], "invalid integer"),
            (["set", "device.ir5", ""], "invalid integer"),
            (["set", "device.ir5", "-1"], "out of range"),
            (["set", "device.ir5", "99999"], "out of range"),
        ]
        for argv, expected in cases:
            with self.subTest(argv=argv):
                err = io.StringIO()
                with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as cm:
                    adi2.main(argv)
                self.assertEqual(cm.exception.code, 2, argv)
                msg = err.getvalue().strip()
                self.assertIn(expected, msg, argv)
                self.assertNotIn("Traceback", msg, argv)

    def test_valid_value_parsing_and_readonly_get(self):
        self.assertEqual(adi2.canon("ph12.volume", "-20.5")[3], -20.5)
        self.assertEqual(adi2.canon("ph12.volume", "-20dB")[3], -20.0)
        self.assertEqual(adi2.canon("ph12.mute", "on")[3], "on")
        self.assertEqual(adi2.canon("line_eq_l.b1_freq", "100hz")[3], 100)
        self.assertEqual(adi2.canon("line_eq_l.b1_freq", "2.5k")[3], 2500)
        self.assertEqual(adi2.canon("line_eq_l.b1_freq", "10kHz")[3], 10000)
        self.assertEqual(adi2.canon("device.ir5", "0x10")[3], 16)

        orig_read = adi2.read_all
        adi2.Dev = lambda: Fake()
        adi2.read_all = lambda dev: ({"device": {"sample_rate": "48k"}}, None)
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                adi2.main(["get", "device.sample_rate"])
            self.assertEqual(out.getvalue().strip(), "device.sample_rate = 48k")
        finally:
            adi2.read_all = orig_read


class JsonOutputOfflineAndMocked(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._orig_profile_dir = adi2.PROFILE_DIR
        self._orig_dev = adi2.Dev
        self._orig_read = adi2.read_all
        adi2.PROFILE_DIR = self.tmp.name
        def boom():
            raise AssertionError("Dev() must not be called for offline JSON commands")
        adi2.Dev = boom

    def tearDown(self):
        adi2.PROFILE_DIR = self._orig_profile_dir
        adi2.Dev = self._orig_dev
        adi2.read_all = self._orig_read
        self.tmp.cleanup()

    def _run_json(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            adi2.main(argv)
        self.assertEqual(err.getvalue(), "", argv)
        return json.loads(out.getvalue())

    def test_profile_list_json_offline_precedence_and_bad_file(self):
        with open(os.path.join(self.tmp.name, "usb.json"), "w") as f:
            json.dump({"note": "custom usb override", "settings": {"device.basic_mode": "usb"}}, f)
        with open(os.path.join(self.tmp.name, "broken.json"), "w") as f:
            f.write("{not valid json")

        data = self._run_json(["profile", "list", "--json"])
        self.assertIsInstance(data, list)
        by_name = {row["name"]: row for row in data}
        self.assertEqual(by_name["usb"], {"name": "usb", "source": "user", "note": "custom usb override"})
        self.assertEqual(by_name["broken"], {"name": "broken", "source": "user", "note": "(unreadable JSON)"})
        self.assertEqual(by_name["analog-to-line"]["source"], "example")
        self.assertTrue(by_name["analog-to-line"]["note"])

    def test_profile_show_json_offline(self):
        for argv in (["profile", "show", "usb", "--json"], ["profile", "show", "--json", "usb"]):
            with self.subTest(argv=argv):
                data = self._run_json(argv)
                self.assertEqual(data["name"], "usb")
                self.assertEqual(data["settings"]["device.basic_mode"], "usb")
                self.assertIn("note", data)

    def test_list_json_offline(self):
        all_data = self._run_json(["list", "--json"])
        self.assertIn("device", all_data)
        self.assertIn("ph12", all_data)
        self.assertIn("basic_mode", all_data["device"])
        self.assertIsInstance(all_data["device"]["basic_mode"], list)

        for argv in (["list", "ph12", "--json"], ["list", "--json", "ph12"]):
            with self.subTest(argv=argv):
                scoped = self._run_json(argv)
                self.assertEqual(list(scoped.keys()), ["ph12"])
                self.assertIn("volume", scoped["ph12"])

    def test_dump_status_get_json_with_mocked_dev(self):
        # Synthetic 0x07 status frame: F0 00 20 0D 72 07 <13 payload bytes> F7
        status_msg = bytes([0xF0, 0x00, 0x20, 0x0D, 0x72, 0x07,
                            0x41, 0x00, 0x02, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x02, 0x02, 0x01, 0x00,
                            0xF7])
        class FakeStatus(Fake):
            def messages(self, quiet=1.2, total=8.0, forever=False):
                yield status_msg

        fake = FakeStatus()
        adi2.Dev = lambda: fake
        adi2.read_all = lambda dev: (
            {"device": {"basic_mode": "usb"}, "line": {"source": "auto"}, "ph34": {"volume": -20.0}},
            status_msg,
        )

        dump_data = self._run_json(["dump", "--json"])
        self.assertEqual(dump_data["device"]["basic_mode"], "usb")
        self.assertEqual(dump_data["ph34"]["volume"], -20.0)
        self.assertIn("_status", dump_data)
        self.assertEqual(dump_data["_status"]["protocol_rev"], 2)

        st_default = self._run_json(["status"])
        st_flag = self._run_json(["status", "--json"])
        self.assertEqual(st_default, st_flag)
        self.assertEqual(st_flag["protocol_rev"], 2)
        self.assertTrue(st_flag["phones34_active"])

        for argv in (
            ["get", "--json", "line.source", "ph34.volume", "line.mute"],
            ["get", "line.source", "ph34.volume", "line.mute", "--json"],
        ):
            with self.subTest(argv=argv):
                g = self._run_json(argv)
                self.assertEqual(g, {"line.source": "auto", "ph34.volume": -20.0, "line.mute": None})


class ProfileReconnectAndDrift(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._orig_profile_dir = adi2.PROFILE_DIR
        self._orig_dev = adi2.Dev
        self._orig_read = adi2.read_all
        self._orig_sleep = adi2.time.sleep
        self._orig_time = adi2.time.time
        self._orig_usb_devnum = adi2.usb_devnum
        adi2.PROFILE_DIR = self.tmp.name
        adi2.time.sleep = lambda s: None

    def tearDown(self):
        adi2.PROFILE_DIR = self._orig_profile_dir
        adi2.Dev = self._orig_dev
        adi2.read_all = self._orig_read
        adi2.time.sleep = self._orig_sleep
        adi2.time.time = self._orig_time
        adi2.usb_devnum = self._orig_usb_devnum
        self.tmp.cleanup()

    def write(self, name, settings):
        with open(os.path.join(self.tmp.name, name + ".json"), "w") as f:
            json.dump({"settings": settings}, f)

    def test_profile_load_reconnects_after_basic_mode_change(self):
        self.write("usbmode", {"device.basic_mode": "usb", "line.source": "usb1/2"})
        dev1, dev2, dev3 = Fake(card=2), Fake(card=2), Fake(card=2)
        dev_seq = iter([dev1, SystemExit("ADI-2 Pro MIDI port not found"), dev2, dev3])
        def fake_dev():
            nxt = next(dev_seq)
            if isinstance(nxt, BaseException):
                raise nxt
            return nxt

        usb_seq = iter(["001/005", "001/005", "001/006"])
        adi2.usb_devnum = lambda card: next(usb_seq, "001/006")
        adi2.Dev = fake_dev

        dev3_reads = iter([
            {"device": {"basic_mode": "usb"}, "line": {"source": "analog"}},
            {"device": {"basic_mode": "usb"}, "line": {"source": "usb1/2"}},
        ])
        def fake_read(dev):
            if dev is dev1:
                return {"device": {"basic_mode": "ad_da"}, "line": {"source": "analog"}}, None
            if dev is dev2:
                return None, None
            if dev is dev3:
                return next(dev3_reads), None
            raise AssertionError("unexpected dev")
        adi2.read_all = fake_read

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            adi2.main(["profile", "load", "usbmode"])

        self.assertTrue(dev1.closed)
        self.assertTrue(dev2.closed)
        self.assertEqual(_decoded_writes(dev1), [("device.basic_mode", "usb")])
        self.assertEqual(_decoded_writes(dev2), [])
        self.assertEqual(_decoded_writes(dev3), [("line.source", "usb1/2")])

    def test_reconnect_timeout_exits_and_closes_probed_devs(self):
        old = Fake(card=-1)
        probed = []
        def fake_dev():
            d = Fake(card=-1)
            probed.append(d)
            return d
        clock = [0.0]
        def fake_time():
            clock[0] += 0.4
            return clock[0]
        adi2.Dev = fake_dev
        adi2.time.time = fake_time
        adi2.read_all = lambda dev: ({"device": {"basic_mode": "ad_da"}}, None)

        with self.assertRaises(SystemExit) as cm:
            adi2.reconnect(old, "usb", wait=1.0)
        self.assertIn("did not come back", str(cm.exception))
        self.assertTrue(old.closed)
        self.assertTrue(probed and all(d.closed for d in probed))

    def test_profile_load_drift_retry_recovers(self):
        self.write("driftok", {"line.source": "analog", "ph12.source": "usb1/2"})
        fake = Fake()
        adi2.Dev = lambda: fake
        reads = iter([
            {"line": {"source": "auto"}, "ph12": {"source": "usb1/2"}},    # initial
            {"line": {"source": "analog"}, "ph12": {"source": "auto"}},    # read-back 1: ph12 drifted
            {"line": {"source": "analog"}, "ph12": {"source": "usb1/2"}},  # read-back 2: recovered
        ])
        adi2.read_all = lambda dev: (next(reads), None)

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            adi2.main(["profile", "load", "driftok"])

        self.assertEqual(_decoded_writes(fake), [
            ("line.source", "analog"),
            ("ph12.source", "usb1/2"),
        ])
        self.assertNotIn("did not take", out.getvalue())

    def test_profile_load_persistent_drift_exits_1(self):
        self.write("driftfail", {"line.source": "analog"})
        fake = Fake()
        adi2.Dev = lambda: fake
        adi2.read_all = lambda dev: ({"line": {"source": "auto"}}, None)

        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as cm:
            adi2.main(["profile", "load", "driftfail"])
        self.assertEqual(cm.exception.code, 1)
        self.assertEqual(_decoded_writes(fake), [
            ("line.source", "analog"),
            ("line.source", "analog"),
        ])
        self.assertIn("<- did not take", out.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=1)
