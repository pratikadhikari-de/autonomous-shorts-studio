# Free API provider research — 10 December 2026

This page records published provider terms and the live account evidence available on 10 December 2026. A listed model can have a different status from a successful inference request or an eligible strict route. Refresh official pricing, available models and quota before testing. Compare writing, visual instructions and vision on the same synthetic briefs. Inspect structured output, render quality, latency and quota consumption.

## Current free access by provider

**OmniRoute 3.8.55 has zero eligible models for writing, scene generation and vision.** The current strict allowlist remains closed. The studio pauses before dispatch. Free candidate discovery, provider authentication and direct evaluation work. Autonomous routing, failover and an API-directed video are pending.

### GroqCloud

The replacement key authenticated and returned 11 IDs. The billing console showed the organization on the Free plan. Ten returned IDs also appear in Groq's published Free-plan limits. Two returned valid outputs in direct tests.

| Purpose | Exact model IDs | Evidence |
| --- | --- | --- |
| Text | `openai/gpt-oss-120b` · `openai/gpt-oss-20b` | 120B passed a text request. 20B was visible with published Free limits. |
| Text, vision and JSON | `qwen/qwen3.8-27b` | Passed a synthetic vision and JSON test. |
| Safety classification | `openai/gpt-oss-safeguard-20b` · `meta-llama/llama-prompt-guard-2-22m` · `meta-llama/llama-prompt-guard-2-86m` | Visible with published Free limits. Inference untested. |
| Speech synthesis | `canopylabs/orpheus-arabic-saudi` · `canopylabs/orpheus-v1-english` | Visible with published Free limits. Inference untested. |
| Speech recognition | `whisper-large-v3` · `whisper-large-v3-turbo` | Visible with published Free limits. Inference untested. |

`allam-2-7b` was the eleventh ID. Its official price is pending, so it remains unclassified. Both successful completions returned rate-limit headers. A repeat authenticated `GET /openai/v1/models` returned none of those headers. The pinned gateway's Groq quota adapter reads the model-list endpoint, so it has no usable quota sample for dispatch. [Groq Free-plan limits](https://console.groq.com/docs/rate-limits) · [ALLaM model card](https://console.groq.com/docs/model/allam-2-7b)

### OpenRouter

The key authenticated. The refreshed catalog contained the following ten exact `:free` IDs with all advertised price fields zero:

- `google/gemma-4-26b-a4b-it:free`
- `google/gemma-4-31b-it:free`
- `liquid/lfm-3-1.7b:free`
- `meta/muse-ember-1.1:free`
- `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`
- `nvidia/nemotron-3-ultra-550b-a55b:free`
- `nvidia/nemotron-3.5-lightning:free`
- `nvidia/nemotron-3.5-super-vl:free`
- `recursive/flint-v1.1:free`
- `scaledown/toolcall:free`

Only `nvidia/nemotron-3.5-super-vl:free` passed a live request, with a confirmed $0 ledger charge. Its endpoint terms limit use to internal evaluation. Muse Ember and both Gemma variants returned HTTP 429 in their live tests. The other six variants have catalog pricing evidence only. None is eligible for native OmniRoute routing today. [OpenRouter free models](https://openrouter.ai/collections/free-models/) · [Nemotron endpoint terms](https://openrouter.ai/nvidia/nemotron-3.5-super-vl:free)

### Other providers

| Provider | Free access evidence |
| --- | --- |
| Google Gemini | The key authenticated. `gemini-3.8-flash` was visible and has published Free-tier pricing. The project tier and quota are still unverified, so no free inference is confirmed. |
| Z.ai | The key authenticated. The catalog did not include the three published zero-price candidates `glm-4.5-flash`, `glm-4.7-flash` or `glm-4.6v-flash`. No free inference is confirmed. |
| NVIDIA NIM | `z-ai/glm-5.3-flash` and `nvidia/nemotron-3.5-super-vl-120b-a12b` are advertised free prototypes. The public listing did not verify inference access for this key. |
| Vercel AI Gateway | The protected credit endpoint rejected the supplied key. No free access was verified. |
| Cloudflare Workers AI | No key was staged. No account access was verified. |
| Direct xAI Grok | No dedicated key was staged. Every discovered Grok variant on OpenRouter was priced. |

## Provider pricing and eligibility notes

| Provider | Current published candidates and allowance | Decision for this studio |
| --- | --- | --- |
| [Groq](https://console.groq.com/keys) | GPT-OSS 120B, Qwen3.8 27B and GPT-OSS 20B each have published Free limits of 30 RPM, 1,000 RPD, 8,000 TPM and 200,000 TPD. | Direct Free-plan text and vision tests passed. Native strict routing still needs a fresh verified quota source. |
| [OpenRouter](https://openrouter.ai/settings/keys) | meta/muse-ember-1.1:free, plus changing exact zero-price variants such as Nemotron, Gemma and coding models. Free-variant pool: 20 RPM, 50 RPD without qualifying purchases. | Discover dynamically through /models; use exact IDs and every price field zero. Authenticate /key and use existing zero-price ceiling, no fallback and signed receipt. Muse Ember is the current approved production-profile candidate subject to live acceptance. Verify each other model's terms before adding it. |
| [NVIDIA](https://build.nvidia.com/settings/api-keys) | z-ai/glm-5.3-flash and nvidia/nemotron-3.5-super-vl-120b-a12b advertise free prototype access. The earlier GLM-5.3 prototype was absent from the local live catalog. | Internal evaluation only under NVIDIA trial terms. No hard-stop quota evidence or native strict eligibility. Do not use for public production. |
| [Z.ai](https://z.ai/manage-apikey/apikey-list) | GLM-4.7-Flash and GLM-4.5-Flash (text) and GLM-4.6V-Flash (vision) have published zero token prices. GLM-5.3 and GLM-5.3-Flash have positive generation prices. Web search is priced separately. | The staged key authenticated for discovery. All three of the published free IDs were absent from the returned catalog. No native approval yet. |
| [Google AI Studio](https://aistudio.google.com/apikey) | gemini-3.8-flash has published free standard input and output. gemini-4-argon is not available on Free. Quotas are shared per project, with daily requests resetting at midnight Pacific time. | Verify project billing disabled, actual quotas and allowed use. EEA/UK/Swiss client availability restriction applies. Gateway strict metadata incomplete. |
| [Vercel](https://vercel.com/ai-gateway) | $5/month credits for eligible free accounts and models; promotions change. | Verify account tier, actual eligible model prices, remaining credits and disabled auto top-up. No native strict approval. |
| [Cloudflare](https://dash.cloudflare.com/) | Workers Free: 10,000 shared Neurons/day, reset 00:00 UTC. Pinned hard-stop candidate @cf/mistralai/mistral-small-3.1-24b-instruct. Frontier GLM/DeepSeek/Kimi models listed as requiring paid billing or prepaid credits are not free-plan candidates. | Verify account-scoped plan, token permissions, official model catalog and fresh quota. Only token check currently implemented; account ID is a reserved intake field. |

## Official evidence

- Groq: [rate limits](https://console.groq.com/docs/rate-limits), [billing FAQ](https://console.groq.com/docs/billing-faqs), [Qwen model card](https://console.groq.com/docs/model/qwen/qwen3.8-27b), [structured outputs](https://console.groq.com/docs/structured-outputs).
- OpenRouter: [free models](https://openrouter.ai/collections/free-models/), [Muse Ember 1.1](https://openrouter.ai/meta/muse-ember-1.1:free), [key API](https://openrouter.ai/docs/api/api-reference/api-keys/get-current-key).
- NVIDIA: [GLM Flash prototype](https://build.nvidia.com/z-ai/glm-5-3-flash/build), [trial terms](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf).
- Z.ai: [pricing](https://docs.z.ai/guides/overview/pricing).
- Gemini: [pricing](https://ai.google.dev/gemini-api/docs/pricing), [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits), [additional terms](https://ai.google.dev/gemini-api/terms).
- Vercel: [pricing and credit settings](https://vercel.com/docs/ai-gateway/pricing).
- Cloudflare: [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/).

## Gateway compatibility and corrective scope

The pinned [free catalog](https://github.com/cheaper-inference/OmniRoute/blob/v3.8.55/open-sse/config/freeModelCatalog.data.ts), [usage-adapter registry](https://github.com/cheaper-inference/OmniRoute/blob/v3.8.55/open-sse/services/usage/fetcherProviders.ts) and [strict policy](https://github.com/cheaper-inference/OmniRoute/blob/v3.8.55/docs/routing/STRICT_ZERO_COST.md) distinguish catalogued free models from safe dispatch. A catalog entry alone cannot establish hard-stop billing or a fresh quota. Groq and the Cloudflare Mistral Small candidate have both metadata and registered adapters. The Groq workflow imports with validation disabled, disables the new connection's default proxy flag using a settings-only PATCH, and verifies the result before updating the allowlist. Cloudflare's official account-scoped catalog requires an account ID and a token with Workers AI metadata permissions. Access to that catalog would not prove Free-plan status. [Cloudflare model search](https://developers.cloudflare.com/api/ai/models/methods/list/)

OpenRouter's own exact :free API contract offers a genuine zero-price path, but the pinned strict catalog and usage extraction need further upstream work. The native correction must require exact currently zero-priced chat IDs, explicit no-fallback/zero-price request routing, authenticated account state, separate free-request windows from dollar credit balances, and safe quota-expiry behavior. A model released after the pin (Muse Ember 1.1) is missing from its static catalog. Do not merely mark all OpenRouter models hardStopGuaranteed or treat USD credits as free quota. Retain the existing verified direct profile while assessing an upstream update or a separately reviewed, reproducibly built correction with regression tests. No pinned source is changed by this iteration.

Extend provider adapters and the env template for additional legitimate API services only when official discovery, auth, billing and quota behavior are established. Do not solicit unneeded keys or use unsupported consumer-session endpoints. The local agent must test actual eligible requests and record real cost before claiming the gateway works. No key or live inference is available in remote CI.
