# Getting started

The default is [API-first production](omniroute.md): the studio delegates intelligence to OmniRoute and uses lightweight local Docker workers for media. No host Python, Node.js, Ollama or CUDA setup is required for the default CPU path.

Set gateway secrets in .env using the API-first guide, then run:

```bash
bash docker/api-bootstrap.sh
# Create or extend the local .env, fill provider keys and inspect them.
bash docker/providers.sh init-env
bash docker/providers.sh sync-env
bash docker/providers.sh check
# Follow the native gateway approval steps in the operator guide.
bash docker/api-acquire.sh
docker compose run --rm -T api-writer python -m omniroute_client --probe
bash docker/autonomous.sh 'A funny robot loses its own instruction manual' 20
```

For offline GPU operation, see the [historical Docker workflow](docker-gpu.md). Do not automatically resume the earlier local-only experiment.

## Tests and documentation

```bash
docker compose run --rm -T tools
docker compose run --rm -T tools python -m mkdocs build --strict -d /studio/output/site
docker compose up -d docs
```

Open http://localhost:8000 for MkDocs. Stop it with docker compose stop docs. The gateway is at http://localhost:20128. Both ports bind only to localhost. Do not delete previous host models, caches or Docker volumes without explicit approval.
