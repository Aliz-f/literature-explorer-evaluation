# Multilingual robustness — Verified multilingual review

Multilingual robustness completed all 80 planned requests without retries. Both endpoints produced identical
source diagnostics for the 20-question Finnish and Persian cohorts. The 18 answerable questions
use the frozen English responses as baseline; the two unanswerable questions remain outside
expected-source denominators.

| Metric | English | Finnish | Persian |
| --- | ---: | ---: | ---: |
| Answerable questions | 18 | 18 | 18 |
| Any-source hits | 18 | 12 | 13 |
| All-source hits | 15 | 9 | 11 |
| MRR | 1.0000 | 0.6296 | 0.6852 |

AI-assisted response-language inspection found Finnish in 13/20 Finnish-query answers and Persian in
14/20 Persian-query answers; the remaining answers were English. The archived conservative Finnish
heuristic counted 12 because it missed the valid Finnish abstention “En tiedä”.

Qualitative reference review found that Q-020 and Q-058 abstained in both translated languages.
Q-053's Persian answer discussed unrelated research, Q-084's Persian answer gave an incorrect
revenue-sharing model, and Q-090 omitted requested numerical fields. The unanswerable Q-093 and
Q-097 correctly abstained in both languages.

These observations are qualitative, not exhaustive scoring. The fixed sample is small; source
identifier matches do not establish relevance or correctness, MRR gives misses zero contribution,
and translation, retrieval and response-language effects cannot be separated causally.

