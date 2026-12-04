# Assignment constraints

- Individual assignment, 15 points. Deliver report, code, test set and raw endpoint responses via Moodle as a ZIP or public repository link.
- Use Ragas for output evaluation and also conduct meaningful black-box system tests.
- The supplied instructions permit two routes: `POST /v1/chat/completions` and `POST /v1/context`.
- At most 2–3 parallel endpoint requests; this project chooses 2. The original recorded guidance was approximately 1,000 attempts; the student subsequently reported that the teacher clarified there is no strict numerical API quota, only responsible usage. The supported workflow retains its self-imposed persistent global cap of 900, initialized with the approved historical 200 attempts. The completed Phase 4 evidence reconciles to 645 target attempts, so no additional dispatch is needed. Errors, retries and interrupted dispatches count; cache hits do not. Wait before bounded retries of HTTP 429 or transient 5xx responses. No stress testing.
- Lehmus AI is available on the university network/VPN. Its evaluation calls do not count toward the endpoint limit. Use modest parallelism (initially at most 4 workers), cache outputs, and respect the embedding model's 512-token input limit.
- Keep both API base URLs and keys secret; load from local environment variables. Never commit the `.env` file.
- No human user evaluation, no internal logs or implementation access.
- Report: the assignment permits at most 3 pages excluding optional appendix; the supplied report template states at most 2 pages. The student requested a maximum of 3 pages for Phase 6 drafting on 2026-12-04; instructor permission to exceed the template has not been established. Resolve before submission (use 2 pages if unresolved). Retain the three headings and AI-use declaration.
- Sources: the private assignment instructions and report template, and Lecture 2 on RAG evaluation. Original course files are deliberately not included in this repository.
