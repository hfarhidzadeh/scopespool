"""In CI the equivalence tests must run, not skip.

test_lean_scan, test_store_speedups and test_prune_details compare the current
store with older commits read from git history and skip when a commit is
missing (a shallow clone, an exported tree). CI checks out full history, so a
change to that would turn them into silent skips. When the ``CI`` environment
variable is "true" this guard fails instead, naming the missing commits.
Outside CI it skips, so local exports keep working.
"""

import os
import subprocess
import unittest
from pathlib import Path

import test_lean_scan
import test_prune_details
import test_store_speedups

ROOT = Path(__file__).resolve().parents[1]
IN_CI = os.environ.get("CI", "").lower() == "true"
MODULES = (test_lean_scan, test_store_speedups, test_prune_details)


def commit_present(commit):
    try:
        subprocess.run(
            ["git", "-C", str(ROOT), "cat-file", "-e", "{}^{{commit}}".format(commit)],
            check=True, capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return False
    return True


@unittest.skipUnless(IN_CI, "not running in CI (CI != 'true'); reference commits may be absent locally")
class ReferenceCommitGuard(unittest.TestCase):
    def test_reference_commits_are_present(self):
        missing = [(m.__name__, m.REFERENCE) for m in MODULES if not commit_present(m.REFERENCE)]
        self.assertEqual(
            missing, [],
            "reference commits missing (shallow checkout? use fetch-depth: 0): {}".format(missing))

    def test_equivalence_tests_will_not_skip(self):
        # Each module skips when its REFERENCE_MODULE is None.
        skipped = [m.__name__ for m in MODULES if m.REFERENCE_MODULE is None]
        self.assertEqual(skipped, [], "equivalence tests would skip in CI: {}".format(skipped))


if __name__ == "__main__":
    unittest.main()
