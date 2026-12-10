# Author: David M. Anderson
# Built with AI assistance (Claude, Anthropic)

import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest

TOOLS = pathlib.Path(__file__).parent
REPO = TOOLS.parent
EXAMPLES = REPO / "records" / "examples"


def run(tool: str, *args) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOLS / tool), *map(str, args)],
        capture_output=True,
        text=True,
    )


def record(case: pathlib.Path) -> tuple[str, str]:
    doc = tomllib.loads((case / "slipcase.flyleaf.toml").read_text())
    return doc["records"]["id"], doc["records"]["events_head"]


class VerifyLog(unittest.TestCase):
    def test_the_conventions_example_is_intact(self):
        got = run("verify-log.py", REPO / "examples" / "conventions" / "events.toml",
                  "event", "01927c3e-8b2a-7d41-9f3c-2a6e5b1c4d7f")
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertTrue(got.stdout.startswith("intact: 2 entries"), got.stdout)

    def test_every_valid_record_log_hashes_to_its_head(self):
        for case in sorted((EXAMPLES / "valid").iterdir()):
            log = case / "records" / "events.toml"
            if not log.exists():
                continue
            seed, head = record(case)
            with self.subTest(case.name):
                got = run("verify-log.py", log, "event", seed, head)
                self.assertEqual(got.returncode, 0, got.stderr)

    def test_each_broken_chain_is_refused(self):
        cases = {
            "events-chain-broken": "broken at entry",
            "events-wrong-seed": "broken at entry 1",
            "events-head-wrong": "recorded head",
            "events-crlf": "CR",
        }
        for name, said in cases.items():
            case = EXAMPLES / "invalid" / name
            seed, head = record(case)
            with self.subTest(name):
                got = run("verify-log.py", case / "records" / "events.toml", "event", seed, head)
                self.assertNotEqual(got.returncode, 0)
                self.assertIn(said, got.stderr)


class VerifyRegister(unittest.TestCase):
    def test_the_example_register_is_intact_with_one_unfinished_intent(self):
        got = run("verify-register.py", EXAMPLES / "register")
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn("000001: final", got.stdout)
        self.assertIn("000002: unfinished intent", got.stdout)
        self.assertTrue(got.stdout.endswith("chain intact\n"), got.stdout)

    def test_a_changed_journal_breaks_the_chain(self):
        with tempfile.TemporaryDirectory() as dir:
            register = pathlib.Path(dir) / "register"
            shutil.copytree(EXAMPLES / "register", register)
            with open(register / "000001.journal", "ab") as journal:
                journal.write(b"\n")
            got = run("verify-register.py", register)
            self.assertNotEqual(got.returncode, 0)
            self.assertIn("broken at 000001: journal_sha256 does not match", got.stderr)

    def test_a_missing_intent_is_a_gap(self):
        with tempfile.TemporaryDirectory() as dir:
            register = pathlib.Path(dir) / "register"
            shutil.copytree(EXAMPLES / "register", register)
            shutil.copytree(register / "000002.intent.slpc", register / "000003.intent.slpc")
            shutil.rmtree(register / "000002.intent.slpc")
            got = run("verify-register.py", register)
            self.assertIn("broken at 000002: no intent", got.stderr)

    def test_a_directory_without_intents_is_not_a_register(self):
        with tempfile.TemporaryDirectory() as dir:
            got = run("verify-register.py", dir)
            self.assertIn("not a register", got.stderr)


class CheckSchedule(unittest.TestCase):
    def test_each_schedule_example_reaches_its_verdict(self):
        schedules = EXAMPLES / "schedule"
        manifest = tomllib.loads((schedules / "manifest.toml").read_text())
        for case in manifest["case"]:
            with self.subTest(case["file"]):
                got = run("check-schedule.py", schedules / case["file"])
                if case["verdict"] == "loads":
                    self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
                    self.assertTrue(got.stdout.startswith("loaded "), got.stdout)
                else:
                    self.assertEqual(got.returncode, 1, got.stdout + got.stderr)
                    self.assertTrue(got.stdout.startswith("row "), got.stdout)

    def test_the_nara_fixture_loads_all_its_rows(self):
        got = run("check-schedule.py", EXAMPLES / "schedule" / "grs-transmittal36.csv")
        self.assertTrue(got.stdout.startswith("loaded 308 rows"), got.stdout)


class CheckDublin(unittest.TestCase):
    def test_every_example_gets_the_manifests_verdict(self):
        got = run("check-dublin.py", "--examples")
        self.assertEqual(got.returncode, 0, got.stdout)
        self.assertTrue(got.stdout.endswith("12 cases, 0 disagreeing\n"), got.stdout)

    def test_each_rule_refuses_what_breaks_it(self):
        head = 'slipcase_version = "1.1"\n[content]\nfile = "a.txt"\n'
        table = ('[dublin]\nprofile = "https://slipcaseformat.org/profiles/dublin"\n'
                 'profile_version = "1.0"\nkind = "resource"\n')
        cases = {
            table + 'title = ["A"]\n': "conformant",
            table + 'title = "A"\n': "non-conformant (2.3)",
            table + 'title = []\n': "non-conformant (2.3)",
            table + 'title = [""]\n': "non-conformant (2.3)",
            table + 'date = [2024-05-02]\n': "non-conformant (2.3)",
            table + 'note = 1\n': "conformant",
            table.replace('"resource"', '"thing"'): "non-conformant (FRAMEWORK 5)",
            table.replace('"1.0"', '"2.0"'): "out-of-scope (FRAMEWORK 6)",
            table.replace("dublin]", "elsewhere]"): "non-conformant (FRAMEWORK 3)",
            '[other]\nprofile = "https://example.com/p"\n': "not-dublin",
        }
        with tempfile.TemporaryDirectory() as tmp:
            for i, (text, verdict) in enumerate(cases.items()):
                path = pathlib.Path(tmp) / f"{i}.toml"
                path.write_text(head + text)
                with self.subTest(text=text):
                    got = run("check-dublin.py", path)
                    self.assertEqual(got.stdout, f"{path}: {verdict}\n", got.stderr)


if __name__ == "__main__":
    unittest.main()
