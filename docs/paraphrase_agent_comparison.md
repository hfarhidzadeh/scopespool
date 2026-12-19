# AI-agent paraphrase ballot comparison

**Frozen on 2026-12-19 by the project owner.** No further AI-agent ballots or adjudication rounds, and no detector splitting or tuning on AI-agent labels. Labels for detector work will come from the human review of the [re-blinded packets](packet_reblinding.md).

This is a workflow and agreement check on two independently generated AI-agent
pilot ballots. It is not human review, adjudicated ground truth, or a basis for
reporting model performance. The adjudication tool left every
`manual_adjudication` field blank and set status to `manual_adjudication_required`.

The ballots cover all 48 pairs from 12 source families. Both marked every pair
usable. Reviewer A labeled 11 equivalent, 13 incompatible, 18 distinct but
compatible, and 6 open. Reviewer B labeled 12 equivalent, 12 incompatible,
16 distinct but compatible, and 8 open. Usability matched on 48/48 pairs;
relation labels matched on 44/48. The four relation disagreements are P004,
P015, P035, and P037. Ten cases are flagged for attention: those four plus
P005, P029, P038, P039, P044, and P045, where at least one reviewer marked the
relation open.

The comparison is reproducible from the separate blinded ballots and
coordinator manifest with:

```sh
python -I experiments/longmemeval_adjudicate_paraphrases.py \
  --manifest data/review_2026-12-13/paraphrase/coordinator/manifest.json \
  --packet data/review_2026-12-13/paraphrase/longmemeval_paraphrase_reviewer_packet.zip \
  --ballot-a data/review_2026-12-13/paraphrase/reviewer_a/ballot.json \
  --ballot-b data/review_2026-12-13/paraphrase/reviewer_b/ballot.json \
  --output data/review_2026-12-13/paraphrase/ai_agent_comparison.json
```

The manifest stores ballot hashes, source hashes, family summaries, and the
blank coordinator fields. Do not fill those fields by majority vote. Human
reviewers or an identified coordinator should inspect the flagged pairs,
consult the source context where appropriate, and make any manual judgments
separately. The existing adjudication script creates a comparison worksheet;
it does not settle judgments or run the reworded-dispute evaluation.
