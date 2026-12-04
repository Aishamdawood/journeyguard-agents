# Sequence of one inspection

```mermaid
sequenceDiagram
  participant O as Orchestrator
  participant P as Planner (LLM)
  participant I as Inspector
  participant T as Tools / signals
  participant K as Standards (RAG)
  participant V as Verifier (code)
  participant C as Critic (LLM)
  participant S as Synthesizer (LLM)
  O->>P: journey + tool catalogue
  P-->>O: plan (schema-validated)
  loop each planned check
    I->>T: tool call
    T-->>I: reading -> evidence ledger
    I->>K: governing standard
    K-->>I: threshold + playbook
  end
  I-->>V: findings with evidence ids
  V-->>O: verified / rejected with reasons
  loop at most max_rounds
    O->>C: verified findings + coverage
    C-->>O: re-measure, gaps, clusters
    O->>I: re-measure and fill gaps
    I-->>V: updated findings
  end
  O->>S: verified incidents + clusters
  S-->>O: narrative + playbooks
```

## Why the verifier is code, not a model

An LLM-as-judge can be wrong in the same way as the model it checks. Here every claim reduces to four lookups (evidence id, touchpoint and metric, value, standard), so exact checks are cheaper, faster and strictly more reliable. Use model judges only for qualities that cannot be checked mechanically, such as summary faithfulness.
