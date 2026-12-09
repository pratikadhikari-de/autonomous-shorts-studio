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

The private and egress networks use two small explicit subnets so Docker can start the gateway even when its automatic address pools are exhausted. If the defaults overlap another network on your host, set `STUDIO_API_PRIVATE_SUBNET` and `STUDIO_GATEWAY_EGRESS_SUBNET` to two unused, nonoverlapping subnets in `.env` before first startup. No daemon configuration change is required.

On this workstation the dashboard and private network start, but the rootless daemon's `--iptables=false` flag prevents normal bridge egress. A public HTTPS control succeeds over the daemon's host network. Keep the provider allowlist closed until the bridge can reach official providers. Changing and restarting the shared Docker daemon requires owner approval.

## 2. Connect accounts and enforce strict policy

### Provider registration and approval

Create accounts and keys yourself. Enter provider keys only in the local OmniRoute dashboard under **Providers**. Keep each connection disabled until the exact account, model, quota and billing behavior are verified. No provider is currently approved or live-tested on this workstation.

| Provider | Where to start | Published evidence and decision |
| --- | --- | --- |
| GroqCloud | [Create a project API key](https://console.groq.com/keys) | Check the organization is on Free. The public Free table lists Qwen3.8 27B and GPT-OSS 120B at 30 RPM, 1,000 RPD, 8,000 TPM and 200,000 TPD. Qwen3.8 accepts text and images and supports native structured output. The pinned release marks both entries as hard-stop candidates and has a Groq quota adapter. Live quota freshness and eligibility remain unverified. [Limits](https://console.groq.com/docs/rate-limits) · [Billing FAQ](https://console.groq.com/docs/billing-faqs) · [Qwen model card](https://console.groq.com/docs/model/qwen/qwen3.8-27b) |
| Google AI Studio | [Create a Gemini API key](https://aistudio.google.com/apikey) | Use an eligible project with Cloud Billing disabled. Check an exact free-tier Gemini model that supports image input and structured output. Quotas are per project and RPD resets at midnight Pacific. RPM, RPD and token allowance come from the selected project. [Pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) |
| OpenRouter | [Create an API key](https://openrouter.ai/keys) | Start with an unfunded Free account. Approve explicit `:free` IDs with the required text or vision capability. Free variants share 20 RPM and 50 RPD without purchased credits. A normal key can also address paid model IDs on a funded account. Verify a hard stop, the reset window and the upstream model terms before enabling. [Free models](https://openrouter.ai/collections/free-models) |
| NVIDIA NIM | [NVIDIA Build API keys](https://build.nvidia.com/settings/api-keys) | Check the exact model and account allowance in NVIDIA Build. The hosted trial terms restrict use and distribution, so this route stays disabled unless the intended use and output rights are verified. Do not assume a quota or credit expiration from a public catalog. [API trial terms](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf) |
| Z.ai | [Z.ai open platform](https://z.ai/manage-apikey/apikey-list) | Check current token pricing for the exact ID. Free cached-input storage does not make input or output free. Verify the account limits, a hard stop, and terms before connecting. [Pricing](https://docs.z.ai/guides/overview/pricing) |
| Vercel AI Gateway | [Open the team dashboard](https://vercel.com/dashboard) | The free credit is account- and model-dependent. Verify payment method requirements, eligible IDs, period and expiry, disabled auto-reload, and whether a charge is possible. Keep disconnected until the owner approves a verified hard stop and the pinned gateway supports the route. [Gateway pricing](https://vercel.com/docs/ai-gateway/pricing) |

For each connection capture the region and account tier, exact model ID, text and vision modalities, native JSON or prompt-envelope support, RPM, RPD, TPM, TPD, context and output limits, shared quota pool, reset and credit expiry, and whether billing or auto-top-up is enabled. Record the applicable automation and commercial terms. Keep secrets and account identifiers out of results. An account's free quota and the provider response receipt are required to establish actual eligibility and zero spend.

The pinned release lacks hard-stop metadata for the relevant Gemini, NVIDIA and OpenRouter catalog entries. An account showing free tokens will still be excluded by strict policy. Z.ai and Vercel have quota adapters, but no matching hard-stop free catalog entry was found. Cloudflare Workers AI is a potential second candidate. The pinned Mistral Small 3.1 entry has hard-stop metadata and a quota adapter. Workers Free has a shared daily allowance of 10,000 Neurons reset at midnight UTC. Image input on the exact routed endpoint remains unverified. [Pinned free catalog](https://github.com/cheaper-inference/OmniRoute/blob/v3.8.55/open-sse/config/freeModelCatalog.data.ts) · [Pinned quota adapters](https://github.com/cheaper-inference/OmniRoute/blob/v3.8.55/open-sse/services/usage/fetcherProviders.ts) · [Cloudflare plan limits](https://developers.cloudflare.com/workers-ai/platform/pricing/)

1. Complete local dashboard authentication. Register with providers yourself and enter official API credentials in OmniRoute's Providers UI. Start with NVIDIA, Google AI Studio, Groq, OpenRouter and Z.ai only if the specific account and API permit the intended automated use in your region. Do not configure consumer chat/session scraping, proxy workarounds, extra accounts to evade limits, or unapproved third-party endpoints.
2. In Settings enable strict free access, hide paid models and exclude ToS-avoid providers. Set a nonempty model visibility allowlist containing provider-qualified IDs or provider-qualified globs for the official routes you approve. Use the actual provider identifiers shown by OmniRoute; do not assume every displayed model is free. Do not add a blanket wildcard or unofficial provider.
3. Disable prompt compression, speculative/parallel/fusion or external decider strategies for this production workflow. The Compose environment explicitly disables free-pool widening and the optional paid Jev/decision strategies.
4. Create two distinct gateway API keys: a restricted inference key for the three auto aliases, and a separate manage-scope key for policy inspection. Put them into the ignored .env as STUDIO_OMNIROUTE_API_KEY and STUDIO_OMNIROUTE_POLICY_KEY. The trusted writer uses the second only for GET /api/settings. It is still a powerful credential; do not share it with untrusted clients or mount it into renderer/speech containers.
5. Check the settings and visible catalog without model inference:

```bash
docker compose run --rm -T api-writer python -m omniroute_client
```

The local gateway was initialized with `studio-disabled/no-approved-models` as a placeholder that matches no provider. The studio reports blocked onboarding and sends no completion request while that is the only entry. Replace it with exact provider-qualified IDs only after owner approval and free-tier verification.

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

For higher-quality local voices, explicitly opt in to Qwen3-TTS:

```bash
bash docker/api-acquire.sh qwen3
STUDIO_LOCAL_VOICE=qwen3 STUDIO_QWEN_SIZE=1.7B bash docker/autonomous.sh 'An anxious toaster has a job interview' 20
```

This requires working CUDA/CDI and sufficient GPU memory. Speech is isolated and rendering stays CPU-only. Kokoro is the lowest-resource default. Groq publishes a Free plan allowance for its Orpheus English TTS endpoint, which is a candidate for a separately approved future comparison. No cloud speech calls were made, and the studio has no gateway speech adapter. [Groq speech rate limits](https://console.groq.com/docs/rate-limits)

If you deliberately want to run the historical offline pipeline, use STUDIO_INFERENCE_BACKEND=ollama with docker/autonomous.sh and follow the [offline GPU guide](docker-gpu.md). No automatic local or paid fallback occurs when a free API route fails.

## 6. Operations and acceptance

The gateway dashboard is loopback-only at http://localhost:20128. Redis is internal, and no Docker socket or host credential directory is mounted. Credentials and quota history persist in named volumes. Do not run compose down -v. Stop gateway services with docker compose stop omniroute redis; subsequent startup retains configuration.

MkDocs is available via docker compose up -d docs at http://localhost:8000. Rebuild tools after code or documentation changes. The local gateway and offline media fixture have passed their operational checks. Production acceptance still requires authorized free text and vision calls and a complete API-directed video. See the [verification matrix](verification.md).
