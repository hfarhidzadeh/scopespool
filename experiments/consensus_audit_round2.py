"""Audit the exploratory second-round consensus and its frozen inputs."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import longmemeval_round2_consensus as round2
import longmemeval_agent_consensus_eval as readiness


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study-data', required=True, type=Path)
    parser.add_argument('--candidate', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    rebuilt = round2.rebuild(args.study_data)
    candidate = round2.read(args.candidate)
    if candidate != rebuilt:
        raise ValueError('candidate differs from a fresh rebuild')
    evidence = args.study_data / 'review_2026-12-13/evidence'
    baseline = round2.read(evidence / 'ai_consensus_candidate.json')
    manifest = round2.read(evidence / 'coordinator/manifest.json')
    annotations = candidate['annotations']
    dispositions = candidate['review']['case_votes']
    if set(annotations) != set(dispositions):
        raise ValueError('case dispositions do not cover annotations')
    for qid, row in annotations.items():
        decision = dispositions[qid]
        state = decision['decision']
        if state == 'retained_baseline':
            if row != baseline['annotations'][qid]:
                raise ValueError('retained baseline changed: ' + qid)
        elif state == 'newly_admitted':
            if len(set(decision['reviewers'])) < 3 or row['category'] == 'exclude':
                raise ValueError('admitted case lacks required votes: ' + qid)
        elif state in ('unresolved', 'source_excluded'):
            if row['category'] != 'exclude' or row['required_groups'] or row['supersession']:
                raise ValueError('excluded case contains scored evidence: ' + qid)
        else:
            raise ValueError('unknown decision: ' + state)
    loaded = readiness.load_candidate(args.candidate)
    families = round2.family_map(candidate, manifest)
    gate, _ = readiness.assess(loaded['eligible'], families)
    report = {
        'status': 'exploratory AI-agent consensus audit',
        'candidate_sha256': digest(args.candidate),
        'base_annotation_sha256': baseline['review']['base_annotations_sha256'],
        'dataset_sha256': manifest['data_sha256'],
        'ballot_sha256': candidate['review']['ballot_sha256'],
        'candidate_rebuild_identical': True,
        'dispositions': candidate['review']['disposition_counts'],
        'eligible': len(loaded['eligible']), 'family_count': len(set(families.values())),
        'detector_readiness': gate,
        'limitations': ['Mechanical validation and agent agreement do not establish semantic accuracy.',
                        'Four baseline cases retain two-agent agreement; five added cases meet the three-of-four rule.',
                        'The four reviews are AI-agent outputs and their errors can be correlated.']}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
