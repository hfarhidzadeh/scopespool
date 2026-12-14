import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'experiments/consensus_normalization_apply.py'
spec = importlib.util.spec_from_file_location('consensus_normalization_apply', SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class FormattingNormalizationTests(unittest.TestCase):
    def test_formatting_variants_match(self):
        for left, right in [('1,300.00 followers', '1300 followers'),
                            ('2.0 hrs', '2 hours'),
                            ('2023/07/03', '2023-07-03')]:
            with self.subTest(left=left):
                self.assertEqual(module.normalize_answer(left), module.normalize_answer(right))

    def test_semantic_differences_are_preserved(self):
        for left, right in [('60 minutes', '1 hour'), ('one hour', '1 hour'),
                            ('about 3 days', '3 days'), ('-3 hours', '3 hours'),
                            ('2023-07-03', '2023-03-07'), ('Alice', 'alice'),
                            ('2023/02/30', '2023-02-30')]:
            with self.subTest(left=left):
                self.assertNotEqual(module.normalize_answer(left), module.normalize_answer(right))

    def test_directed_relation_and_evidence_groups_remain_part_of_complete_vote(self):
        original = {'evidence_status': 'supported', 'answer': '2.0 hrs',
                    'required_evidence_groups': [['a']], 'relation_status': 'labelled',
                    'relations': [{'old': 'a', 'new': 'b', 'relation': 'supersedes'}]}
        changed = dict(original, answer='2 hours',
                       relations=[{'old': 'b', 'new': 'a', 'relation': 'supersedes'}])
        self.assertNotEqual(module.key(original), module.key(changed))


if __name__ == '__main__':
    unittest.main()
