"""Audit provenance and family grouping for the exploratory second-round cohort."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import longmemeval_agent_consensus_eval as readiness
import longmemeval_round2_consensus as consensus

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(study):
    evidence = study / 'review_2026-12-13/evidence'
    candidate_path = evidence / 'round2/ai_consensus_round2.json'
    family_path = evidence / 'round2/family_map.json'
    manifest_path = evidence / 'coordinator/manifest.json'
    previous_report_path = ROOT / 'experiments/results/longmemeval_agent_round2_readiness.json'
    rebuilt = consensus.rebuild(study)
    saved = consensus.read(candidate_path)
    if rebuilt != saved:
        raise ValueError('candidate does not match frozen source and ballot reconstruction')
    manifest = consensus.read(manifest_path)
    loaded = readiness.load_candidate(candidate_path)
    eligible = loaded['eligible']
    actual_families = consensus.family_map(saved, manifest)
    if actual_families != consensus.read(family_path):
        raise ValueError('stored family map differs from source-session and scenario grouping')
    previous = consensus.read(previous_report_path)
    if previous['candidate_sha256'] != digest(candidate_path):
        raise ValueError('published readiness candidate hash does not match')
    if previous['data_sha256'] != digest(study / 'longmemeval_s_cleaned.json'):
        raise ValueError('published readiness dataset hash does not match')
    gate, split = readiness.assess(eligible, actual_families)
    if gate != previous['detector_readiness']:
        raise ValueError('current readiness differs from the recorded report')
    counts = Counter(v['decision'] for v in saved['review']['case_votes'].values())
    if dict(counts) != saved['review']['disposition_counts']:
        raise ValueError('disposition counts do not match case votes')
    minimums = gate['minimums']
    shortfalls = {name: max(0, minimums[limit] - gate[count]) for name, limit, count in (
        ('eligible_questions', 'total', 'eligible'), ('positive_questions', 'positive', 'positive'),
        ('negative_questions', 'negative', 'negative'), ('independent_families', 'families', 'family_count'))}
    # Each added question can contribute at most one class and at most one family.
    lower_bound = max(shortfalls['eligible_questions'], shortfalls['positive_questions'] +
                      shortfalls['negative_questions'], shortfalls['independent_families'])
    return {'status': 'exploratory AI-agent consensus audit',
            'inputs_sha256': {'candidate': digest(candidate_path), 'family_map': digest(family_path),
                              'manifest': digest(manifest_path), 'source_data': manifest['data_sha256'],
                              'scenarios': digest(ROOT / 'eval/longmemeval_round2_related_scenarios.json'),
                              'previous_readiness': digest(previous_report_path)},
            'candidate_reconstruction_matches': True, 'family_map_matches': True,
            'gate_matches_previous_report': True, 'dispositions': dict(counts),
            'gate': gate, 'individual_shortfalls': shortfalls,
            'minimum_additional_eligible_questions_lower_bound': lower_bound,
            'split_generated': split is not None,
            'limitations': ['Family grouping covers shown source sessions and manually listed related scenarios; other semantic overlaps may remain.',
                            'Additional eligible AI-agent consensus is provisional; numerical readiness does not establish label correctness.',
                            'Class and family distribution must also support the per-split minima.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study-data', type=Path, default=ROOT / 'data')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    result = audit(args.study_data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    print(json.dumps({key: result[key] for key in ('dispositions', 'individual_shortfalls',
          'minimum_additional_eligible_questions_lower_bound', 'split_generated')}, indent=2))


if __name__ == '__main__':
    main()
