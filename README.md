# Autonomous Shorts Studio

API-first creative intelligence with local, code-rendered 2D production. OmniRoute selects eligible free API models for ideas, storyboards, scene generation and vision review. Lightweight Docker workers synthesize speech, render and verify videos. No local LLM is required by default. Publishing remains disabled.

```bash
test -e .env || (umask 077; cp .env.example .env)
# Fill in gateway secrets in .env (see guide), then:
bash docker/api-bootstrap.sh
# Configure authorized provider accounts and strict routing in the gateway UI.
bash docker/api-acquire.sh
docker compose run --rm -T api-writer python -m omniroute_client
bash docker/autonomous.sh 'A funny robot loses its own instruction manual' 20
```

Read the [API-first operator guide](docs/omniroute.md) before calling a model. If provider checks fail, run `bash docker/check-provider-egress.sh --compare-host` and follow the [network repair procedure](docs/omniroute.md#troubleshoot-provider-check-failures) before changing credentials. Free-tier access is conditional; the studio refuses to proceed when strict policy or eligible capacity is missing. Provider API keys are configured in OmniRoute, not in this repository. No paid fallback or automatic local LLM fallback.

The earlier [offline GPU workflow](docs/docker-gpu.md) is preserved as an explicit opt-in. The local-only experiment is stopped; do not resume its long-running benchmark automatically. See [verification](docs/verification.md) for historical results and the new acceptance gates.
