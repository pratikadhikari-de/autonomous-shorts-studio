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

On 10 December 2026, restoring rootless Docker's default bridge NAT recovered HTTPS to all seven tested provider hosts. Bootstrap checks provider HTTPS before reporting onboarding readiness. The provider allowlist remains closed pending account onboarding and verification of free quota. See the [repair procedure](#troubleshoot-provider-check-failures) and [workstation results](verification.md#provider-transport-repair-on-10-december-2026). Changing and restarting the shared Docker daemon requires owner approval.

## 2. Connect accounts and enforce strict policy

### Provider registration and approval

Create accounts and keys yourself, then fill the single local .env file described in the [headless commands](#headless-provider-commands). Do not use the OmniRoute dashboard for routine onboarding. Keep each connection blocked from production until the exact account, model, quota and billing behavior are verified. No provider has yet passed a live inference test on this workstation.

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

1. Complete gateway authentication once. Register with providers yourself and enter official API credentials in the protected .env. The headless operator imports reviewed native connections through the management API. Start with NVIDIA, Google AI Studio, Groq, OpenRouter and Z.ai only if the specific account and API permit the intended automated use in your region. Do not configure consumer chat/session scraping, proxy workarounds, extra accounts to evade limits, or unapproved third-party endpoints.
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


## Headless provider commands

The operator runs in a short-lived Docker container that shares the gateway's network namespace. The operator reads official provider metadata and the pinned gateway's management and candidate APIs. Only the operator mounts the local credential directory. The ordinary OmniRoute writer, renderer and speech jobs do not mount the directory. The opt-in OpenRouter writer mounts only its specific key and receipt. The operator alone mounts the protected .env read-only.

```bash
docker compose up -d --wait omniroute
STUDIO_BUILD_NETWORK=host docker compose build tools
bash docker/providers.sh init-env
# Fill the provider key fields in the local .env, without displaying the file.
bash docker/providers.sh sync-env
bash docker/providers.sh check
bash docker/providers.sh discover nvidia
bash docker/providers.sh free
bash docker/providers.sh quota openrouter
bash docker/providers.sh routing
```

### One-file credential intake

`init-env` creates the ignored local .env from .env.example, or appends missing assignments without modifying existing ones. It requires a regular file owned by the operator and sets permissions to 0600. The seven initial provider keys are NVIDIA_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY, ZAI_API_KEY, GEMINI_API_KEY, VERCEL_AI_GATEWAY_API_KEY, and CLOUDFLARE_API_TOKEN. CLOUDFLARE_ACCOUNT_ID is reserved for account-scoped Cloudflare quota/discovery integration; token validation alone does not establish that account's Workers Free plan.

Enter plain literal values (single or double quotes are also accepted, without escaping or interpolation). Leave unused fields empty. Do not source, print or transmit .env; never run unredacted Compose configuration output in an agent transcript. The container reads only the known provider fields. `sync-env` stages nonblank values in mode-0600 files, skips blanks without revoking existing credentials, and refuses conflicting staged keys unless explicitly invoked with --replace. A changed staged key invalidates the corresponding local inventory's old test evidence; signed OpenRouter receipts cannot authorize a different key. Staging never changes or revokes an already saved gateway connection. Credential rotations for existing native connections require explicit reconciliation before further production.

### Native OmniRoute Groq configuration

Review the [current free model inventory](provider-research.md#current-free-access-by-provider). The Groq Free-plan account passed direct text and vision tests. Its model-list endpoint omits the quota headers required by the pinned strict gateway, including after successful completions. Native routing and automatic failover remain blocked. When onboarding an account, verify the exact Groq organization in its billing settings before setting STUDIO_GROQ_FREE_PLAN_CONFIRMED=1 in .env. Keep its plan on Free while the route is enabled.

```bash
bash docker/providers.sh sync-env
bash docker/providers.sh configure-groq
bash docker/providers.sh configure-groq --apply
bash docker/providers.sh routing
```

The first configure command is read-only. Both variants require authenticated live model discovery, positive RPD and TPM header samples and the existing strict/hide-paid/ToS policy with cloud sync disabled. Missing headers, exhausted allowance or an unconfirmed plan block all writes. The apply command uses the documented import API with validateKeys=false, because the normal create/validate endpoint may send a completion. It checks readback and updates only the exact discovered Groq model allowlist via revision-checked PATCH. It preserves unrelated existing connections and refuses a conflicting existing Groq connection or unrelated allowlist instead of overwriting them. A credential-bound local record supports repeat configuration. Strict quota eligibility remains controlled by OmniRoute; a cold cache or missing quota state can still exclude the candidates. Re-run routing after quota refresh, inspect actual exclusions, and do not weaken the policy.

After eligible native candidates appear for the required roles, run the existing `docker compose run --rm -T api-writer python -m omniroute_client --probe` and an explicitly authorized free vision test. Record real model response, token usage, provider account usage and zero billing. Configuration alone is not a passed inference test. Groq's Free-plan attestation is an operator/account fact, not an independently authenticated plan API response. Never activate a paid organization.

OpenRouter's newly released zero-price variants are not automatically eligible under the pinned strict gateway. Continue to use the verified exact-price OpenRouter test/profile for those candidates, not a catalog-only relabel or a paid fallback. Native support for the other providers is pending the required account, terms and quota evidence. The system uses the supported upstream API and leaves the seven pinned submodules unchanged.

`add` prompts with typing hidden. For an existing private input stream, use `bash docker/providers.sh add openrouter --stdin < /path/to/private-key-file`. You can also create a file named after the provider in `.provider-credentials/` with mode 0600. The directory must be owned by you and have mode 0700. Use the provider IDs `nvidia`, `groq`, `openrouter`, `zai`, `gemini`, `vercel` and `cloudflare-ai`. An explicit `--replace` changes the staged file. Existing OmniRoute credentials remain encrypted in its volume. The staged files and timestamped inventory under `output/providers/` are ignored by Git and excluded from Docker builds. The inventory excludes credential and error bodies.

`check` refreshes all saved or staged providers and can be called periodically by a local timer. `discover PROVIDER` refreshes one, even without a key. An anonymous catalog response proves service reachability and catalog visibility. OpenRouter validates against its current-key endpoint, Vercel uses its protected credits endpoint, and Z.ai uses credential-dependent model discovery. Cloudflare verifies a user API token but does not infer a Workers plan or account quota from token validity. Credit balances, provider defaults, HTTP 429 and remaining free quota are separate observations. [OpenRouter key API](https://openrouter.ai/docs/api/api-reference/api-keys/get-current-key) · [Vercel credit API](https://vercel.com/docs/ai-gateway/sdks-and-apis/rest-api#check-credit-balance)

With an OpenRouter inference key staged, run one internal evaluation using an exact ID marked `FREE_BUT_GATEWAY_UNSUPPORTED` in the current inventory:

```bash
bash docker/providers.sh test openrouter 'publisher/model:free'
```

The evaluation refreshes the public catalog, verifies the key on the protected endpoint, requires the exact `:free` ID with zero prices, and sends one bounded request with a zero price ceiling and provider fallback disabled. It checks the actual response and cost metadata. Missing price, missing authentication and paid models block the request. HTTP 429 is recorded as rate-limited unless a specific quota window is verified. Public free variants publish 20 requests/minute and 50 requests/day by default, with a higher daily cap for eligible funded accounts. Those figures do not represent remaining requests in the current account. The `free` listing expires catalog and inference evidence after 24 hours. [OpenRouter price ceiling](https://openrouter.ai/blog/tutorials/how-to-get-the-lowest-cost-llm-inference-on-openrouter/)

`routing` reports the live writer, scene and vision candidate pools using the studio inference credential. The headless operator stages keys independently. It preserves existing gateway connections and leaves registration and production disabled when strict routing, account billing, or intended-use rights are unverified. In this release `POST /api/providers` automatically tests new connections, and `POST /api/providers/validate` and the saved connection test can send a completion. The native Groq workflow uses only the reviewed import endpoint with validation disabled and a revision-checked settings update. It does not use create/validate endpoints for credential onboarding. Pinned OmniRoute's import API can skip validation, but importing an active key alone does not establish a safe production route.

## OpenRouter free production profile

The studio has an opt-in `openrouter-free` backend for models that meet OpenRouter's exact zero-price contract but cannot pass OmniRoute 3.8.55 strict routing. The pinned guard requires curated hard-stop metadata, a quota adapter and a fresh account observation for credentialed recurring free access. A model allowlist or manual price override cannot satisfy those checks. OmniRoute remains the default with its existing strict policy. Neither backend falls back to the other.

The OpenRouter profile binds only the staged OpenRouter key and its private signed test receipt into the writer. It runs with no OmniRoute keys and selects the exact model verified by the receipt. Before sending a request it checks key status, receipt age, current catalog pricing and modality. It uses OpenRouter's zero price ceiling and disables provider fallback. An HTTP error, different model, missing request ID, inconsistent token accounting or missing explicit zero cost stops the job. Quota errors preserve completed checkpoints. Speech and rendering stay local and offline.

Muse Ember 1.1 is the initial enabled candidate for synthetic studio content because Meta designates it a Standard Model and the OpenRouter catalog advertises text, image and structured-output support. OpenRouter applies NVIDIA trial terms to the free Nemotron Super VL endpoint, which remains eligible only for a standalone internal test. The studio sends original briefs, storyboards and generated review frames. Keep personal or confidential content out of these requests. Public publishing remains disabled. [Meta model designation](https://dev.meta.ai/legal/geographic-use-policy?team_id=9489284844486759) · [Muse Ember free endpoint](https://openrouter.ai/meta/muse-ember-1.1:free) · [NVIDIA endpoint conditions](https://openrouter.ai/nvidia/nemotron-3.5-super-vl:free)

```bash
STUDIO_BUILD_NETWORK=host docker compose build tools
bash docker/providers.sh sync-env
bash docker/providers.sh test openrouter 'meta/muse-ember-1.1:free'
STUDIO_INFERENCE_BACKEND=openrouter-free bash docker/autonomous.sh 'A robot applies for a human job' 20
```

The current model must pass a new test after its receipt expires at 24 hours. Each production request records tokens, provider request IDs and USD cost when available in the job's `openrouter-usage.jsonl`, including responses subsequently rejected by schema validation. Visual approval still requires independent decoding, ASR, synchronization, subtitle readability and review, followed by human playback.

## Troubleshoot provider check failures

**9 December 2026:** OmniRoute 3.8.55 is still the latest stable upstream release ([release](https://github.com/cheaper-inference/OmniRoute/releases/tag/v3.8.55)). The workstation reported version 3.8.55, successful dashboard auth, Redis and DNS, but HTTPS timed out from the bridge; a disposable host-network container reached a public Groq page. The daemon was started with `--iptables=false` and masquerading was disabled. The recorded evidence points to broken bridge egress, not an established invalid-key or release-version defect. [Docker's firewall documentation](https://docs.docker.com/engine/network/packet-filtering-firewalls/#prevent-docker-from-manipulating-firewall-rules) explains why disabled rules without replacements break masquerading. Do not downgrade, change keys repeatedly, weaken TLS, use proxies to bypass provider restrictions, or switch production to host networking.

### 1. Confirm the transport layer (no API keys)

From the repository, with the existing gateway running:

```bash
bash docker/check-provider-egress.sh --compare-host groq openrouter nvidia
```

Omit provider names to probe the seven initial official API hosts. The script runs bounded HTTPS GET requests in the actual OmniRoute container, without reading stored credentials or generating tokens. A returned HTTP 401, 403, 429, 404 or 5xx means the HTTPS transport reached an HTTP server; none of those statuses verifies the key. DNS, TLS and timeout failures are separately labeled. If all selected bridge probes fail, the optional disposable host-network control uses the already installed image, no credentials, no mounts, and no server ports. The bridge result remains failing even if the host control works. A partial result is not proof every provider works. Other gateways, provider aliases and custom endpoints are not covered by this check.

Bootstrap and the production wrapper stop before further inference when all seven probes fail. They do not automatically restart the daemon. A successful transport check does not override account permissions or strict routing rules.

### 2. Repair the active rootless Docker daemon

The actual change belongs to the workstation, not the OmniRoute application version. Ask the owner before changing the shared Docker configuration or restarting it. Preserve all unrelated projects, named volumes, .env, secrets and daemon settings.

1. Run `docker context show`, `docker info --format '{{json .SecurityOptions}}'`, `docker ps`, and `systemctl --user cat docker.service`. Identify whether the active rootless daemon is systemd-managed or manually launched, and the effective command-line flags and configuration file. Do not edit the rootful daemon by accident. The usual rootless daemon config is `~/.config/docker/daemon.json` (or the configured XDG path), not /etc/docker/daemon.json. Check the actual service overrides and config-file flag. Record affected running containers and the reason the flags were disabled, if known.
2. Back up the specific effective configuration and service drop-in before editing. Remove the disabling `--iptables=false` flag (or set the JSON `iptables` option to true if it is the source of the setting). Restore IP masquerading if it is explicitly disabled, by removing `--ip-masq=false` or setting `ip-masq` to true in the effective JSON configuration. Keep all other arguments and settings. Do not define the same option in both flags and JSON. Do not indiscriminately replace the unit, flush firewall rules or use sudo to change the host firewall. Docker's default bridge NAT/firewall support must work inside the rootless namespace.
3. If editing a JSON config, validate it using the installed daemon's `dockerd --validate --config-file <actual-file>` command. Review the change and obtain permission for the brief interruption of the other Docker workloads before restarting. For the verified systemd user service, use:

```bash
systemctl --user daemon-reload
systemctl --user restart docker
docker info
```

For a manually launched daemon, use its actual launcher and preserve its other arguments. If restart fails, restore the backed-up settings and relaunch the prior configuration; record the error rather than disabling firewalling again blindly. Consult [Docker rootless troubleshooting](https://docs.docker.com/engine/security/rootless/troubleshoot/) for kernel or iptables prerequisites if enabling the rules is unsupported on this host.

4. Restart the studio gateway and verify the actual container's HTTPS transport:

```bash
docker compose up -d --wait omniroute
bash docker/check-provider-egress.sh --compare-host groq openrouter nvidia
```

If the existing studio bridge was created without NAT, inspect its options and recreate only the studio's networks after stopping its jobs. `docker compose down` followed by `docker compose up -d --wait omniroute` preserves named volumes; do not add `-v`. Check for conflicts with the configured explicit subnets first. Never remove other projects' networks or data.

### 3. Retry credential validation

Once the specific provider reports HTTP_REACHED, use its official account/API-key flow and retry the native OmniRoute provider check. A credential-specific 401 points to the key or its auth type; 403 may instead be account/model permission. For NVIDIA the pinned validation model is `nvidia/nemotron-3.5-lightning-30b-a3b` and can be overridden with an available validation model; verify actual account permission first. [Upstream validation code](https://github.com/cheaper-inference/OmniRoute/blob/v3.8.55/src/lib/providers/nvidiaValidationModel.ts). If the provider's own authenticated endpoint works but OmniRoute still rejects the same key, capture a sanitized status and exact provider/model, then investigate that specific validator. Do not include raw secrets or upstream error bodies in reports.

Use approved free accounts only; retain strict free policy and the allowlist. Once approved eligible capacity is available, run the existing `python -m omniroute_client --probe` command inside api-writer as described above.

The workstation repair restored HTTPS without recreating the studio networks. The authenticated connection inventory contained zero saved providers, so credential validation is pending. Use the headless .env intake described above rather than entering credentials into the dashboard. Keep production blocked until an approved provider has verified free capacity.
