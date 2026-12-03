from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools import health_check

POST = """---
layout: article
title: Test
date: 2026-01-01 00:00:00 +0000
lang: {lang}
categories: [architecture]
description: Test
translations:
  - lang: en
  - lang: de
  - lang: es
---
<p class="note">safe</p>
"""


class HealthCheckTests(unittest.TestCase):
    def write(self, root: Path, langs=("en", "de", "es"), text=POST) -> None:
        (root / "_posts").mkdir(exist_ok=True)
        for lang in langs:
            (root / f"_posts/2026-01-01-{lang}-test.md").write_text(text.format(lang=lang), encoding="utf-8")

    def test_repository_validates_itself(self):
        self.assertEqual(health_check.problems(), [])

    def test_complete_publication_set_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(Path(tmp))
            self.assertEqual(health_check.problems(Path(tmp)), [])

    def test_missing_language_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(Path(tmp), langs=("en", "de"))
            self.assertTrue(any("EN/DE/ES" in p for p in health_check.problems(Path(tmp))))

    def test_missing_anonymization_note_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(Path(tmp), text=POST.replace('<p class="note">safe</p>', "body"))
            self.assertEqual(len(health_check.problems(Path(tmp))), 3)

    def test_a_workflow_action_not_pinned_to_a_sha_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(Path(tmp))
            flows = Path(tmp) / ".github/workflows"
            flows.mkdir(parents=True)
            (flows / "ci.yml").write_text("steps:\n  - uses: actions/checkout@v4\n"
                                          "  - uses: actions/setup-python@" + "a" * 40 + " # v5\n  - uses: ./local\n")
            self.assertEqual([p.split(":")[1].strip() for p in health_check.problems(Path(tmp))],
                             ["actions/checkout@v4 is not pinned"])

    def test_pins_are_read_as_yaml_quoted_flow_and_docker_digest(self):
        sha, digest = "b" * 40, "c" * 64
        with tempfile.TemporaryDirectory() as tmp:
            self.write(Path(tmp))
            flows = Path(tmp) / ".github/workflows"
            flows.mkdir(parents=True)
            (flows / "ci.yml").write_text(
                "jobs:\n  t:\n    steps:\n"
                f'      - uses: "actions/checkout@{sha}"  # v4\n'
                f"      - uses: 'actions/cache@{sha}'\n"
                f"      - uses: docker://alpine@sha256:{digest}\n"
                "      - {uses: actions/setup-node@v4}\n"
                "      - uses: docker://alpine:3\n")
            self.assertEqual([p.split(": ")[1] for p in health_check.problems(Path(tmp))],
                             ["actions/setup-node@v4 is not pinned", "docker://alpine:3 is not pinned"])

    def test_invalid_yaml_is_a_problem_not_a_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(Path(tmp), text="---\ntitle: [unclosed\n---\nbody\n")
            self.assertTrue(all("not valid YAML" in p for p in health_check.problems(Path(tmp))))


class EntryPointTests(unittest.TestCase):
    """-h exits 0 doing nothing else; an unknown flag exits 2 naming it (jekyll_build.sh before Docker starts)."""
    TOOLS = Path(__file__).resolve().parents[1] / "tools"

    def run_tool(self, *command: str) -> subprocess.CompletedProcess:
        return subprocess.run(list(command), capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)

    def test_help_and_unknown_flag(self):
        for command in (["sh", str(self.TOOLS / "jekyll_build.sh")], [sys.executable, str(self.TOOLS / "health_check.py")]):
            with self.subTest(command[-1]):
                done = self.run_tool(*command, "--help")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertNotIn("HEALTH", done.stdout)
                done = self.run_tool(*command, "--bogus")
                self.assertEqual(done.returncode, 2)
                self.assertIn("--bogus", done.stderr)


if __name__ == "__main__":
    unittest.main()
