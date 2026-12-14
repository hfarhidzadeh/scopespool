import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'experiments'
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location('readiness_audit_round2', SCRIPTS / 'readiness_audit_round2.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class FamilyAuditTests(unittest.TestCase):
    def test_shared_session_and_excluded_scenario_bridge_are_transitive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'eval').mkdir()
            (root / 'eval/longmemeval_round2_related_scenarios.json').write_text(
                json.dumps({'related': ['b', 'c']}))
            manifest = {'cases': {
                'E1': {'question_id': 'a', 'shown_user_turn_ids': ['session:0']},
                'E2': {'question_id': 'b', 'shown_user_turn_ids': ['session:2']},
                'E3': {'question_id': 'c', 'shown_user_turn_ids': ['other:0']},
                'E4': {'question_id': 'd', 'shown_user_turn_ids': ['unrelated:0']}}}
            candidate = {'annotations': {
                q: {'category': 'exclude' if q == 'b' else 'current', 'status': ''}
                for q in ('a', 'b', 'c', 'd')}}
            with patch.object(audit.consensus, 'ROOT', root):
                families = audit.consensus.family_map(candidate, manifest)
            self.assertEqual(families['a'], families['c'])
            self.assertNotEqual(families['a'], families['d'])
            self.assertNotIn('b', families)

    def test_concentrated_positive_class_refuses_family_split(self):
        rows = {str(i): {'positive': i < 30} for i in range(60)}
        families = {str(i): 'all_positives' if i < 30 else str(i) for i in range(60)}
        gate, split = audit.readiness.assess(rows, families)
        self.assertFalse(gate['ready'])
        self.assertIsNone(split)
        self.assertTrue(any('whole-family allocation' in reason for reason in gate['reasons']))


if __name__ == '__main__':
    unittest.main()
