"""Reproduce the December 14 consensus and probe from a pinned Git snapshot."""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVISION = "fc4fb39fdba5fb29030ad8ef22b1eddffac424c6"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reproduce(study_data):
    study_data = study_data.resolve(strict=True)
    archive = subprocess.run(["git", "-C", str(ROOT), "archive", "--format=tar", REVISION],
                             check=True, stdout=subprocess.PIPE).stdout
    with tempfile.TemporaryDirectory(prefix="scopespool-reproduce-") as temporary:
        directory = Path(temporary)
        subprocess.run(["tar", "-xf", "-", "-C", str(directory)], input=archive, check=True)
        method = directory / "experiments/store_equivalence_synthetic.py"
        plan = json.loads((directory / "experiments/store_equivalence_holdout_plan.json").read_text())
        method_hash = digest(method)
        if method_hash != plan["method_sha256"]:
            raise ValueError("archived method does not match frozen plan")
        jobs = (
            ("normalization", "experiments/consensus_normalization_apply.py",
             ["--study-data", str(study_data)],
             study_data / "review_2026-12-13/evidence/normalization_candidate.json"),
            ("holdout", "experiments/store_equivalence_holdout_run.py", [],
             directory / "experiments/results/store_equivalence_holdout_synthetic_2026-12-14.json"),
            ("consensus_audit", "experiments/consensus_audit_round2.py",
             ["--study-data", str(study_data), "--candidate",
              str(study_data / "review_2026-12-13/evidence/round2/ai_consensus_round2.json")],
             directory / "experiments/results/consensus_audit_round2.json"),
            ("readiness_audit", "experiments/readiness_audit_round2.py",
             ["--study-data", str(study_data)],
             directory / "experiments/results/readiness_audit_round2_2026-12-14.json"),
        )
        comparisons = {}
        for name, script, args, expected in jobs:
            output = directory / (name + ".json")
            subprocess.run([sys.executable, "-I", str(directory / script), *args,
                            "--output", str(output)], cwd=directory, check=True,
                           stdout=subprocess.PIPE, text=True)
            if digest(method) != method_hash:
                raise RuntimeError("method changed during reproduction")
            comparisons[name] = {"actual_sha256": digest(output), "expected_sha256": digest(expected),
                                 "byte_identical": output.read_bytes() == expected.read_bytes()}
        return {"revision": REVISION, "method_sha256": method_hash, "comparisons": comparisons}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study-data", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = reproduce(args.study_data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    print(json.dumps(report, indent=2))
    return 0 if all(row["byte_identical"] for row in report["comparisons"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
