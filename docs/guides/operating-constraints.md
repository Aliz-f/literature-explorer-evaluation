# Operating constraints

- Black-box API evaluation only; no internal logs, index inspection, stress testing or
  human participant studies. Test the two authorized routes only.
- The original study used two concurrent target requests, bounded delayed retries,
  persistent global accounting and caching. The 900-attempt project cap is a safeguard,
  not a target. Historical accounting is 645 attempts, including retries. No new requests
  are needed to reproduce the frozen study.
- Judge and embedding calls have independent limits and caches. Keep parallelism modest;
  the approved evaluation embedding model supports at most 512 input tokens.
- Store both service base URLs and keys only in local environment variables or ignored
  .env files; never log, commit or export them. Model and endpoint access must be authorized.
- Raw responses and references may contain paper excerpts. Keep evidence private and review
  publication rights and confidentiality before distributing it.
- Treat Ragas scores as model-based measurements, not independently verified correctness.
  Preserve judge disagreement, missing scores, documented exceptions and source provenance.
- Preserve immutable archive identities, original byte hashes, frozen configurations and
  results. Distinguish derived views from new observations. New experiments must use
  distinct identifiers, predeclared protocols and separately approved budgets.
