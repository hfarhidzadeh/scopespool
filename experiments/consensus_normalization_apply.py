"""Apply the frozen formatting-only answer rule to four AI review ballots."""
import argparse
import copy
import datetime
from decimal import Decimal
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import longmemeval_adjudicate_ballots as ballot_tools
import longmemeval_agent_consensus_eval as readiness
import longmemeval_round2_consensus as baseline

ROOT = Path(__file__).resolve().parents[1]
RULE = ROOT / 'experiments/consensus_normalization_rule.json'
RULE_SHA256 = 'f9f475ba1e1a5302f88945863c875b903c24a91e003895a06404e10ead527239'
UNITS = {
    'second': 'second', 'seconds': 'second', 'sec': 'second', 'secs': 'second',
    'minute': 'minute', 'minutes': 'minute', 'min': 'minute', 'mins': 'minute',
    'hour': 'hour', 'hours': 'hour', 'hr': 'hour', 'hrs': 'hour',
    'day': 'day', 'days': 'day', 'week': 'week', 'weeks': 'week',
    'month': 'month', 'months': 'month', 'year': 'year', 'years': 'year',
    'yr': 'year', 'yrs': 'year',
}
DATE = re.compile(r'(?<![\w/\-])(\d{4})([-/])(\d{2})\2(\d{2})(?![\w/\-])')
NUMBER = re.compile(r'(?<![\w.,])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![\w.,])')
UNIT = re.compile(r'(?<![\w.,])(\d+(?:\.\d+)?)\s+(' + '|'.join(sorted(UNITS, key=len, reverse=True)) + r')(?!\w)')


def normalize_answer(value):
    value = ' '.join(value.split())
    dates = []

    def date_value(match):
        try:
            parsed = datetime.date(*map(int, (match.group(1), match.group(3), match.group(4)))).isoformat()
        except ValueError:
            parsed = match.group()
        dates.append(parsed)
        return 'ISO_DATE_' + chr(65 + len(dates) - 1) + '_END'

    value = DATE.sub(date_value, value)

    def number_value(match):
        number = Decimal(match.group().replace(',', ''))
        return format(number.normalize(), 'f') if number else '0'

    value = NUMBER.sub(number_value, value)
    value = UNIT.sub(lambda m: m.group(1) + ' ' + UNITS[m.group(2)], value)
    for i, date in enumerate(dates):
        value = value.replace('ISO_DATE_' + chr(65 + i) + '_END', date)
    return value


def key(judgment, normalize=True):
    fields = baseline.fingerprint_fields(judgment)
    answer = normalize_answer(fields[1]) if normalize else fields[1]
    return (fields[0], answer, *fields[2:])


def apply(study):
    if baseline.sha(RULE) != RULE_SHA256:
        raise ValueError('normalization rule changed')
    evidence = study / 'review_2026-12-13/evidence'
    round2 = evidence / 'round2'
    previous = baseline.read(round2 / 'ai_consensus_round2.json')
    if baseline.rebuild(study) != previous:
        raise ValueError('saved baseline differs from reconstructed candidate')
    manifest = baseline.read(evidence / 'coordinator/manifest.json')
    cases = ballot_tools.manifest_cases(manifest)
    mapping = baseline.read(round2 / 'mapping.json')
    votes = {}
    for tag in 'ABCD':
        path = (evidence / ('reviewer_' + tag.lower()) if tag in 'AB' else round2 / tag) / 'ballot.json'
        data = baseline.read(path)
        if tag in 'CD':
            data['cases'] = {mapping[tag][i]: row for i, row in data['cases'].items()}
        _, votes[tag] = ballot_tools.validate_ballot(data, cases, sorted(data['cases']), tag)
    base = baseline.read(ROOT / 'eval/longmemeval_knowledge_update_annotations_v3_category_approved_2026-11-25.json')['annotations']
    candidate = copy.deepcopy(previous)
    audit = {}
    for case_id, case in cases.items():
        qid = case['question_id']
        if previous['review']['case_votes'][qid]['decision'] != 'unresolved':
            continue
        judgments = {tag: votes[tag][case_id] for tag in 'ABCD'}
        valid = {tag: row for tag, row in judgments.items()
                 if row['evidence_status'] == 'supported' and row['relation_status'] in ('labelled', 'no_relation')}
        nonanswer = Counter((key(row)[0], *key(row)[2:]) for row in valid.values())
        original = Counter(key(row, False) for row in valid.values())
        normalized = Counter(key(row) for row in valid.values())
        best_nonanswer = max(nonanswer.values(), default=0)
        best_original = max(original.values(), default=0)
        best_normalized = max(normalized.values(), default=0)
        groups = {}
        for tag, row in valid.items():
            groups.setdefault(key(row), []).append(tag)
        matching = max(groups.values(), key=len, default=[])
        disposition = 'unresolved'
        if len(matching) >= 3 and base[qid]['category'] != 'exclude':
            row = valid[matching[0]]
            candidate['annotations'][qid].update(
                category=base[qid]['category'],
                status='provisional AI-agent consensus with formatting-only answer normalization',
                required_groups=copy.deepcopy(row['required_evidence_groups']),
                supersession=[{field: edge[field] for field in ('old', 'new', 'relation')}
                              for edge in row['relations']])
            disposition = 'newly_admitted'
        elif len(matching) >= 3:
            disposition = 'source_excluded'
        audit[qid] = {'case_id': case_id, 'category': disposition,
                      'best_structural_agreement': best_nonanswer,
                      'best_original_answer_agreement': best_original,
                      'best_normalized_agreement': best_normalized,
                      'three_aligned_except_answer': best_nonanswer >= 3 and best_original < 3,
                      'supporting_reviewers': matching if len(matching) >= 3 else []}
    candidate['description'] = 'Exploratory AI-agent consensus candidate with frozen formatting-only answer normalization.'
    candidate['review']['normalization'] = {
        'rule_sha256': RULE_SHA256,
        'baseline_sha256': baseline.sha(round2 / 'ai_consensus_round2.json'),
        'dispositions': dict(Counter(item['category'] for item in audit.values())),
        'case_audit': audit,
    }
    return candidate, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study-data', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    candidate, manifest = apply(args.study_data)
    families = baseline.family_map(candidate, manifest)
    eligible = {qid: {'positive': any(e['relation'] == 'supersedes' for e in row['supersession'])}
                for qid, row in candidate['annotations'].items() if qid in families}
    gate, _ = readiness.assess(eligible, families)
    candidate['review']['normalization']['readiness'] = gate
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(candidate, stream, sort_keys=True, indent=2)
        stream.write('\n')
    print(json.dumps({'rule_sha256': RULE_SHA256, 'candidate_sha256': baseline.sha(args.output),
                      'dispositions': candidate['review']['normalization']['dispositions'],
                      'readiness': gate}, indent=2))


if __name__ == '__main__':
    main()
