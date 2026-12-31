"""Exercise the actual provisioner fragment without installing or starting T3."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest


class ProvisionMemoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.claude = self.home / ".claude/settings.json"
        self.codex = self.home / ".codex/config.toml"
        script = Path(__file__).with_name("provision.sh").read_text()
        self.block = script[script.index("python3 -I - <<'BOAT_MEMORY_PY'"):script.index('"$t3" service install')]

    def run_block(self, restart=1):
        script = 'set -euo pipefail\nunits="$HOME/units"\nrestart_t3=0\n' + self.block
        subprocess.run(["bash", "-c", script + f'test "$restart_t3" = {restart}'],
                       env=dict(os.environ, HOME=str(self.home)), check=True, capture_output=True)

    def test_fresh_and_repeat(self):
        self.run_block()
        self.assertEqual(json.loads(self.claude.read_text()), {"autoMemoryEnabled": False})
        self.assertEqual(tomllib.loads(self.codex.read_text()), {"features": {"memories": False}})
        dropin = self.home / "units/t3code.service.d/30-auto-memory.conf"
        self.assertEqual(dropin.read_text(), "[Service]\nEnvironment=CLAUDE_CODE_DISABLE_AUTO_MEMORY=1\n")
        before = [f.stat().st_ino for f in (dropin, self.claude, self.codex)]
        self.run_block(restart=0)
        self.assertEqual(before, [f.stat().st_ino for f in (dropin, self.claude, self.codex)])

    def test_upgrade(self):
        self.claude.parent.mkdir()
        self.claude.write_text('{"autoMemoryEnabled":true,"other":3}')
        self.codex.parent.mkdir()
        text = "[features]\nmemories = true # old\nother=true\n[project]\nmemories=true"
        self.codex.write_text(text)
        self.run_block()
        self.assertEqual(self.codex.read_text(), text.replace(" = true", " = false"))
        self.assertEqual(json.loads(self.claude.read_text()), {"autoMemoryEnabled": False, "other": 3})

    def test_malformed_config(self):
        self.codex.parent.mkdir()
        self.codex.write_text("[invalid")
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_block()
        self.assertFalse(self.claude.exists())
        self.assertEqual(self.codex.read_text(), "[invalid")
