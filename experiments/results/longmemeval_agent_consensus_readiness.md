# Agent-consensus LongMemEval readiness

**Status: no-go for detector tuning or held-out claims.** These measurements use an AI-agent exact-consensus candidate, not human-adjudicated ground truth.

The 70-case candidate includes only 4 exact-agreement cases and leaves 66 excluded or unresolved. The retrieval reports evaluate 4 questions: one current, one both, one latest-event and one context. The MiniLM detector baseline has only one positive and three negatives. Although the retrieval and detector scripts’ internal controls pass, these sample sizes do not support a meaningful family-disjoint development/holdout split or generalizable detector conclusions.

Lexical/ngram and MiniLM v3 reports and the MiniLM detector baseline are descriptive only. Do not tune thresholds on these cases or present them as evidence of detector performance. A detector split is deliberately not manufactured.

Candidate SHA-256: `f4dbaf88f6dec2b75d99490b61d2fe72c3adb689f19ac4ebc45d919256b5640b`. Source data SHA-256: `d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442`. Base annotation SHA-256: `a2b75e3795557b9aa15fe84fda8eaba2284458ba947eafc22e353698936ae2b8`.
