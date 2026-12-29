import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from fake_pico import Pico, as_text
from picostudio import device, macro


class Drive(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root, self.backups = Path(temp.name) / "pico", Path(temp.name) / "backups"
        self.root.mkdir()

        @contextmanager
        def here(dev, read_only=False):
            yield self.root
        self.plug = "first"
        for name, value in (("mounted", here), ("plug_id", lambda dev: self.plug)):
            patch = mock.patch.object(device, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def names(self):
        return sorted(p.name for p in self.root.iterdir())

    def test_write_then_read(self):
        self.assertEqual(device.read("x"), device.Contents())
        m = macro.default_macro()
        now, backups = device.write("x", m, self.backups, test=True)
        self.assertEqual((now, backups), (device.Contents(m, "current"), []))
        self.assertEqual(device.read("x"), now)
        self.assertEqual(self.names(), ["code.py", "macro.json"])
        self.assertEqual(len(json.loads((self.root / "macro.json").read_text())["test"]), 8)

    def test_other_programs_are_kept(self):
        for name, steps in (("code.py", []), ("boot.py", [{**macro.new_step("mouse"), "action": "move"}])):
            m = {**macro.default_macro(), "steps": steps}
            (self.root / name).write_text("print('mine')")
            (self.root / "macro.json").unlink(missing_ok=True)
            with self.assertRaises(device.DeviceError):
                device.write("x", m, self.backups)
            self.assertEqual((self.root / name).read_text(), "print('mine')")
            self.assertFalse((self.root / "macro.json").exists())
            now, (backup,) = device.write("x", m, self.backups, replace_foreign=True)
            self.assertEqual(backup.read_text(), "print('mine')")
            self.assertEqual((self.root / name).read_bytes(), device.OURS[name])

    def test_someone_elses_boot_file_is_left_alone_when_not_needed(self):
        (self.root / "boot.py").write_text("print('mine')")
        now, backups = device.write("x", macro.default_macro(), self.backups)
        self.assertEqual((now.boot, backups), ("foreign", []))

    def test_old_firmware_is_updated(self):
        (self.root / "code.py").write_bytes(device.MARKS["code.py"] + b" 0\n")
        self.assertEqual(device.read("x").code, "outdated")
        now, backups = device.write("x", macro.default_macro(), self.backups)
        self.assertEqual((now.code, backups), ("current", []))

    def test_damaged_script_reads_as_none(self):
        (self.root / "macro.json").write_text("{oops")
        self.assertIsNone(device.read("x").macro)

    def test_knowing_when_the_mouse_can_be_moved(self):
        m = {**macro.default_macro(), "steps": [{**macro.new_step("mouse"), "action": "move"}]}
        (self.root / "boot_out.txt").write_text("Adafruit CircuitPython\nboot.py output:\nUSB drive enabled\n")
        now, _ = device.write("x", m, self.backups)
        self.assertEqual((now.boot, now.pointer_ready), ("current", False))
        (self.root / "boot_out.txt").write_text("Adafruit CircuitPython\nboot.py output:\npico-studio boot 1\n")
        self.assertTrue(device.read("x").pointer_ready)

    def test_skipping_the_next_time(self):
        pico, m = Pico(), macro.default_macro()

        def plug_in():
            self.plug = str(int(self.plug, 36) + 1)
            return as_text(pico.run((self.root / "macro.json").read_text()))
        self.plug = "0"
        with self.assertRaises(device.DeviceError):
            device.set_skip("x", True)
        device.write("x", m, self.backups)
        self.assertEqual(plug_in(), "hello")
        self.assertTrue(device.set_skip("x", True).skipping)
        self.assertEqual(device.read("x").macro, m)
        m["steps"][0]["text"] = "changed"
        self.assertTrue(device.write("x", m, self.backups)[0].skipping)     # saving keeps it
        self.assertEqual(plug_in(), "")
        self.assertFalse(device.read("x").skipping)     # used up
        self.assertEqual(plug_in(), "changed")
        device.write("x", m, self.backups)
        self.assertNotIn("skip", json.loads((self.root / "macro.json").read_text()))
        device.set_skip("x", True)
        self.assertFalse(device.set_skip("x", False).skipping)      # changed my mind
        self.assertEqual(plug_in(), "changed")
        device.set_skip("x", True)
        self.assertEqual([plug_in(), plug_in()], ["", "changed"])

    def test_skipping_needs_a_pico_program_that_knows_how(self):
        device.write("x", macro.default_macro(), self.backups)
        (self.root / "code.py").write_bytes(device.MARKS["code.py"] + b" 2\n")
        self.assertEqual(device.set_skip("x", True).code, "current")


class OnWindows(unittest.TestCase):
    """The parts that differ there, with what Windows says made up."""

    def test_finding_and_saving(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(device, "WINDOWS", True), \
                mock.patch.object(device.windows, "plugged_in", lambda: self.when), \
                mock.patch.object(device.windows, "drive", lambda label: self.drives.get(label)):
            self.when, self.drives = 0x1DC78, {}
            self.assertEqual(device.detect(), ("none", ""))
            self.drives = {"RPI-RP2": "F:\\"}
            self.assertEqual(device.detect(), ("bootloader", "F:\\"))
            self.drives = {"CIRCUITPY": folder}
            self.assertEqual(device.detect(), ("ready", folder))
            m = {**macro.default_macro(), "steps": [{**macro.new_step("mouse"), "action": "move"}]}
            now, _ = device.write(folder, m, Path(folder) / "backups")
            self.assertEqual((now.macro, now.code, now.boot), (m, "current", "current"))
            self.assertTrue(device.set_skip(folder, True).skipping)
            self.assertTrue(device.read(folder).skipping)
            self.when += 1      # plugged in again
            self.assertFalse(device.read(folder).skipping)
            with self.assertRaises(device.DeviceError):
                device.write(folder + "/gone", m, Path(folder) / "backups")


if __name__ == "__main__":
    unittest.main()
