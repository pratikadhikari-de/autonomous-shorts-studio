# API-first production with OmniRoute

## Decision

The owner approved an API-first pivot after local GPU inference was too slow and unreliable on visual-generation tasks. OmniRoute v3.8.55 is pinned at commit 07315b10ac3293c54187b125a8041b097937bd19 under third_party/omniroute; the runtime uses the corresponding versioned published image and Redis. No upstream source is modified or bundled into studio images. The release tag is fixed, but the pulled image digest must still be recorded locally.

The gateway handles discovery, provider quotas and routing. The studio does not implement a second quota engine. A route is selected by role, not by the largest parameter count:

| Role | Alias |
| --- | --- |
| Ideas, concepts and direction | auto/reasoning:free |
| Visual code / typed scene generation | auto/coding:free |
| Review of rendered JPEG contact sheet | auto/vision:free |

These are quality-oriented candidate pools, not a guarantee of the globally best model. Available capabilities depend on the connected providers and strict policy. Upstream auto routing may switch models between requests. The studio records the requested route, reported model, request ID, usage, elapsed time and provider headers when returned; the gateway dashboard remains the authoritative source for actual upstream attribution. It does not fabricate a model digest for cloud inference.

## 1. Prepare

Linux, Docker Compose, Git and shell utilities are the only required host tools. The CPU profile does not require NVIDIA or Ollama. On your 64 GB host, 50 GB free is a reasonable starting point when reusing existing caches and renderer images. The preflight requires 12 GiB available RAM and 5 GiB workspace headroom; bootstrap checks 15 GiB free Docker storage before building. These are engineering floors, not measured resource requirements.

```bash
test -e .env || (umask 077; cp .env.example .env)
chmod 600 .env
```

Edit .env locally. Generate separate strong random values for OMNIROUTE_JWT_SECRET (at least 32 characters), OMNIROUTE_API_KEY_SECRET and OMNIROUTE_STORAGE_ENCRYPTION_KEY (64 hex characters each; e.g. generate each independently with openssl rand -hex 32 if installed). Set a strong OMNIROUTE_INITIAL_PASSWORD or finish password setup in the onboarding wizard. Preserve these values across restarts; rotating encryption keys without a migration can make stored credentials inaccessible.

```bash
bash docker/api-bootstrap.sh
```

The script initializes only required renderer and Kokoro gitlinks, pulls the versioned gateway and Redis images, builds tools/renderer/Kokoro (Docker cache can reuse existing layers), runs offline tests and starts the persistent gateway. It does not download any LLM or start Ollama. Open http://localhost:20128.

## 2. Connect accounts and enforce strict policy

1. Complete local dashboard authentication. Register with providers yourself and enter official API credentials in OmniRoute's Providers UI. Start with NVIDIA, Google AI Studio, Groq, OpenRouter and Z.ai only if the specific account and API permit the intended automated use in your region. Do not configure consumer chat/session scraping, proxy workarounds, extra accounts to evade limits, or unapproved third-party endpoints.
2. In Settings enable strict free access, hide paid models and exclude ToS-avoid providers. Set a nonempty model visibility allowlist containing provider-qualified IDs or provider-qualified globs for the official routes you approve. Use the actual provider identifiers shown by OmniRoute; do not assume every displayed model is free. Do not add a blanket wildcard or unofficial provider.
3. Disable prompt compression, speculative/parallel/fusion or external decider strategies for this production workflow. The Compose environment explicitly disables free-pool widening and the optional paid Jev/decision strategies.
4. Create two distinct gateway API keys: a restricted inference key for the three auto aliases, and a separate manage-scope key for policy inspection. Put them into the ignored .env as STUDIO_OMNIROUTE_API_KEY and STUDIO_OMNIROUTE_POLICY_KEY. The trusted writer uses the second only for GET /api/settings. It is still a powerful credential; do not share it with untrusted clients or mount it into renderer/speech containers.
5. Check the settings and visible catalog without model inference:

```bash
docker compose run --rm -T api-writer python -m omniroute_client
```

The pinned [strict policy](https://github.com/cheaper-inference/OmniRoute/blob/v3.8.55/docs/routing/STRICT_ZERO_COST.md) requires verified hard-stop free allowance and fresh quota state for credentialed routes, or a genuine no-auth route. It excludes unknown, stale and exhausted capacity; the model visibility list narrows that pool. See [model exposure](https://github.com/cheaper-inference/OmniRoute/blob/v3.8.55/docs/routing/MODEL_EXPOSURE_LIST.md) and [auto-combo](https://github.com/cheaper-inference/OmniRoute/blob/v3.8.55/docs/routing/AUTO-COMBO.md).

Settings are checked before every request. Only the three fixed free auto aliases are accepted; explicit paid model overrides are rejected. This relies on upstream's documented dispatch enforcement, not an independent provider-side billing guarantee. Use providers with hard spending stops, no paid billing, and terms that permit the use. Do not weaken strict mode just to increase model availability. Free offers, eligibility and limits change; provider catalogs do not create free accounts or guarantee quota.

## 3. Acquire minimal media models and probe

```bash
bash docker/api-acquire.sh
docker compose run --rm -T api-writer python -m omniroute_client --probe
```

The first downloads or reuses only Kokoro and Faster Whisper Base English. The second explicitly consumes a small amount of free allowance to check the writer and scene routes. For a vision probe, add --vision-jpeg output/EPISODE/review-board.jpg using a non-private test image. This sends that JPEG to an approved provider through the gateway.

No account has been connected or charged by the remote code implementation. A no-route 503 is an expected fail-closed result until a provider is safely eligible. HTTP 429 or another gateway error stops the job; OmniRoute owns retries, quota cooldowns and provider failover. Resume when capacity returns, rather than retrying endlessly.

## 4. Produce a video

```bash
bash docker/autonomous.sh 'A robot tries to return a defective time machine' 20
```

The default is API intelligence + typed scenes + Kokoro CPU speech + CPU HyperFrames encoding. The writer is a lightweight network client. Only the gateway has network egress; the speech and rendering jobs have networking disabled and receive no provider credentials. The review sends the generated storyboard, technical results and representative JPEG contact sheet to an eligible vision API. No personal files or private recordings are sent by this integration.

A new run writes output/creative/api-... . Preserve that directory to resume:

```bash
STUDIO_DIRECTOR_DIRECTORY=output/creative/EXISTING_RUN bash docker/autonomous.sh 'A robot tries to return a defective time machine' 20
```

The topic, duration, route, allowlist, speech engine and scene contract must match. Provider model selection may vary between calls within the approved pool. The previous Ollama checkpoints are preserved separately and cannot be silently reused as API checkpoints.

The OpenAI-compatible adapter defaults to a JSON envelope in the prompt plus local JSON Schema validation; json_object and json_schema are optional STUDIO_OMNIROUTE_JSON_MODE settings if the connected pool supports them. API scene output caps are 6,000 tokens, with bounded validation repairs. Technical gates still run independently and must pass before visual approval. An approved reviewer is not proof of good humor; watch the result. Publishing stays dry-run.

## 5. Optional expressive speech and offline fallback

For higher-quality voices, explicitly opt in to Qwen3-TTS rather than a local LLM:

```bash
bash docker/api-acquire.sh qwen3
STUDIO_LOCAL_VOICE=qwen3 STUDIO_QWEN_SIZE=1.7B bash docker/autonomous.sh 'An anxious toaster has a job interview' 20
```

This requires working CUDA/CDI and sufficient GPU memory. Speech is still isolated and rendering stays CPU-only. Kokoro is the lowest-resource default; its four voice mappings retain character identity but do not match Qwen's expressive delivery. Cloud TTS is not implemented in this iteration.

If you deliberately want to run the historical offline pipeline, use STUDIO_INFERENCE_BACKEND=ollama with docker/autonomous.sh and follow the [offline GPU guide](docker-gpu.md). No automatic local or paid fallback occurs when a free API route fails.

## 6. Operations and acceptance

The gateway dashboard is loopback-only at http://localhost:20128. Redis is internal, and no Docker socket or host credential directory is mounted. Credentials and quota history persist in named volumes. Do not run compose down -v. Stop gateway services with docker compose stop omniroute redis; subsequent startup retains configuration.

MkDocs is available via docker compose up -d docs at http://localhost:8000. Rebuild tools after code or documentation changes. The implementation is not production accepted until a real gateway instance, authorized free text and vision calls, CPU speech and a complete API-directed video pass local testing. Existing local LLM models and caches are preserved.
