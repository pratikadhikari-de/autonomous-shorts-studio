# Verification

API-first infrastructure and offline media are verified. Production acceptance is blocked on an approved provider with verified free text and vision capacity. The historical offline GPU experiments are retained below.

## Docker GPU model runs — 9 December 2026

The host driver and NVML now match at `595.112.07`. Rootless Docker CDI exposes the RTX 4070 Laptop GPU. The writing tests ran in an Ollama container with external networking disabled. Each candidate completed two structured runs and unloaded.

| Model | GPU allocation | Trial wall times | Observation |
| --- | ---: | --- | --- |
| Qwen3 8B Q4_K_M | 5.20 GiB | 109.3 s, 4.8 s | Full offload. Selected to write the monarch episode. |
| Qwen3.8 27B Q4_K_M | 5.56 GiB of 17.13 GiB | 173.5 s, 81.5 s | Partial offload and about 16 GiB of runner RSS at peak. |
| Llama 3.2 3B Q4_K_M | 2.39 GiB | 8.7 s, 4.2 s | Fastest tested model. Completed the same schema check. |

Raw benchmark reports are in `output/benchmarks/docker-gpu/`. The saved butterfly storyboard used all eight ordered stages, completed in 150.9 s including a 66.8 s model load, and confirmed model release. The offline Docker regression suite passed 13 tests, including exact frame budgeting and the monarch stage contract.


## Supervised monarch Docker baseline

Episode `output/14d6a44030a286b454e5/` contains the 45-second MP4, storyboard, original and fitted narration, soundtrack, SRT captions, screenshots and verification reports. Qwen3 8B wrote the eight-stage storyboard in the isolated writer container. Both CustomVoice checkpoints synthesized the same two lines on CUDA. The 0.6B model took 18.2 s and reserved 2.19 GiB at peak. The selected 1.7B model took 23.6 s and reserved 4.12 GiB. During full narration, the 1.7B worker took 77.9 s and reserved 4.13 GiB at peak.

| Gate | Result | Evidence |
| --- | --- | --- |
| Offline production | PASS | Writer used private loopback. Speech and rendering ran with network disabled. |
| Frame count and duration | PASS | FFprobe verified 1,350 frames at 30 FPS, 1080 × 1920, and a 45.000-second MP4. |
| GPU encode and decode | PASS | H.264 NVENC output decoded end to end. Original PCM was muxed with a 45-second boundary. |
| Captions and audio sync | PASS | All eight cues passed readability and waveform alignment. Narration tempo was adjusted by 12% for the fixed duration. |
| Formal speech comparison | PARTIAL | Offline Whisper Small English matched seven lines exactly and changed the opening article of the last line from “The” to “A”. Whisper Base English matched the last line and disagreed on two phrases that Small verified. The two logs are `asr.log` and `asr-base-en.log` in the episode directory. |
| Strict MkDocs build | PASS | Built in a disposable offline Python container. |

## Historical checkout evidence — 9 December 2026

Code baseline: e5633df4d169a50dee16d6684cf6c2a4296af996. Initial documentation commit: fcd13b855b1a13aa3ec30f7d49aad698551cbb5b.

| Gate | Result | Evidence |
| --- | --- | --- |
| Source integrity | PASS | Remote Git tree contains six pinned mode-160000 gitlinks |
| Unit suite | PASS | 6/6 tests, Python 3.13.5; local reconstructed files verified against Git blob hashes |
| Offline preparation | PASS | Four-scene demo generated story.json (369 bytes) and index.html (2951 bytes), episode 1617e22c440865ea5010 |
| Low-memory guard | PASS | Real sandbox cgroup limit 4 GiB; hardware.py rejected insufficient available RAM |
| Documentation navigation and relative Markdown links | PASS | Seven navigation entries; no missing local Markdown targets in inspected docs |
| Strict MkDocs build | BLOCKED | MkDocs absent; pip could not obtain version 1.6.1 |
| Real LLM, voice and render | BLOCKED | GitHub clone DNS failure, no Ollama or Bun, Node 22.16 below required 22.19, insufficient sandbox RAM |
| YouTube publishing | NOT IMPLEMENTED | Dry-run only |

The six unit tests cover CPU/GPU selection (synthetic hardware), low-memory rejection, valid demo, unsupported action and HTML escaping. The actual host probe was exercised separately. No real GPU or model inference was performed. The offline preparation is not a playable video; no browser rendering or audio was checked.

## Cross-check findings

- Preflight selects models using estimated budgets, not measured inference capacity. Render-worker count is advisory, not wired to HyperFrames.
- Model selection is recomputed at runtime and may select an Ollama tag not pulled during setup.
- A prepare-only run can overwrite a completed episode's HTML; a publication manifest alone can suppress rerender even if the MP4 is missing.
- Story validation does not normalize all malformed types; duration lists are not independently validated before HTML compilation.
- Voice fallback trusts the worker duration manifest without independently verifying every WAV.
- Setup may install only the first eligible voice family plus Kokoro; intermediate fallback candidates require --all-voices.
- Docker, Lemo production adapters, semantic originality checks and publishing remain outstanding.

These findings are recorded as open engineering issues, not claimed fixed.

## Reproduce

    python -m unittest discover -s tests -v
    python studio.py demo --prepare-only
    python hardware.py
    python -m pip install -r requirements-docs.txt
    python -m mkdocs build --strict

Run a full demo on a supported host, inspect the MP4 with ffprobe, listen to each backend and measure peak memory and unload behavior before accepting the model-selection policy.

Automated CI has been added for unit tests, offline preparation and strict documentation build; its remote outcome must be checked before declaring it passed.

## Corrective iteration — 9 December 2026

Commits 7283a52 and d71e937 implement role-aware installed-model selection, Ollama service budget checks, vision capability checks, hardware-selected TTS size, validated per-scene checkpoints, malformed-response retries, mandatory technical gates and three frame samples per scene. GitHub Actions run 48316850155 completed successfully (offline tests, prepare-only compilation and strict MkDocs). These are regression checks, not a new successful autonomous video. The project remains no-go for unattended production until local inference and rendering acceptance passes.

The visual reviewer still sees static samples, not video motion or audio. A raw SVG contract is retained; typed scene compilation is a separate experiment. Memory budgets and role rankings are estimates or hypotheses unless supported by task-specific benchmark results.

## Container-only corrective iteration

Remote GitHub Actions run [48318911465](https://github.com/pratikadhikari-de/autonomous-shorts-studio/actions/runs/48318911465) at a04187ae succeeded: shell syntax, Compose configuration, Docker tools image build, 25/25 offline tests inside a read-only network-disabled container, prepare-only compilation and strict MkDocs inside containers. The new tests exercise typed geometry validation and renderer speech-checkpoint reuse. Subsequent commits add wrapper serialization, host-installer retirement, benchmark summary coverage and operating documentation. Check the latest CI run separately.

| Acceptance gate | Status |
| --- | --- |
| Container-only tools build and offline tests | PASS at cited commit |
| CUDA speech and renderer image builds from clean source | PENDING on workstation |
| Official Ollama image GPU/CDI and NVENC smoke checks | PENDING on workstation |
| Ten-scene two-contract comparison across three models | IMPLEMENTED; not executed |
| Human visual and listening ratings | PENDING |
| Autonomous final production and publication | NO-GO; publishing disabled |

Do not treat the earlier GPU video evidence as validation of the revised Docker images. The approved experiment is intended to identify the best model and scene interface, not to assume one. No upstream source modifications were made.

**Follow-up CI evidence:** [run 48319682155](https://github.com/pratikadhikari-de/autonomous-shorts-studio/actions/runs/48319682155) at c7a68c71 passed 26/26 unit tests, both Compose configuration checks, shell syntax, tools image build, offline compilation and strict MkDocs. This verifies the container-only offline path. The CUDA image and benchmark gates above remain pending. The final evidence-only follow-up makes the bootstrap GPU query explicit; that command still needs the target GPU.

## Workstation Docker verification

The local integration preserves both Git histories and adopts the exact tree of remote commit `b55475869d058aa8bedede32410f1b2b57dac98d`. All six pinned submodules were present at those revisions. Evidence is under `output/local-verification-20261209/`.

| Gate | Result | Evidence |
| --- | --- | --- |
| Pinned Ollama image and GPU access | PASS | Registry pull completed for the documented digest. `pinned-ollama-cdi.log` records 8,188 MiB total and 7,794 MiB available under NVIDIA CDI. |
| Default build network | FAIL | `tools-build.log` records DNS failure resolving PyPI from a Docker build stage. The opt-in host build network resolved it. |
| Offline tools, tests, and HTML preparation | PASS | `regression.log` records 26 tests and an offline storyboard compile. `regression-updated.log` records 27 tests including benchmark resume coverage. |
| Strict MkDocs and local HTTP | PASS | Strict builds ran in the tools container. The docs service returned HTTP 200 on `127.0.0.1:8000` using the existing Docker bridge. The default Compose network failed because the daemon's address pools were exhausted. |
| Speech and renderer image builds | PASS | `worker-build.log` records both image builds. Container version checks reported PyTorch and TorchAudio 2.8.0+cu128, Qwen3-TTS 0.1.1, Transformers 4.57.3, HyperFrames 0.10.28, Chromium 156 and FFprobe 5.1.9. |
| Same-scene renderer comparison | HyperFrames PASS, Lemo FAIL | HyperFrames independently decoded 36 frames at 1080 × 1920 and 12 FPS. Total render process time was 14.388 seconds and sampled luma motion was 1.767. Lemo's capture command timed out after 180 seconds. Both got the HTML compiled from the same existing test geometry. Evidence is in `renderer-fixture/`. |
| Concurrent workflow guard | PASS | A second `bootstrap.sh --check` was rejected while the scene benchmark held the lock. See `serial-lock.log`. |
| Installed image health checks | PASS | `bootstrap-check.log` records 29 tests, strict MkDocs, a real CUDA tensor operation, HyperFrames CLI and a one-second H.264 NVENC encode. |
| First structured scene request | FAIL | `qwen3:8b` Q4_K_M offloaded 37/37 layers and timed out after 480.984 seconds on the first raw SVG brief. The sampled runner peak was 5,375.7 MiB RSS, and NVML sampled 6,099 MiB device-wide VRAM. Ollama reported 6,194,766,806 bytes allocated on the GPU. |
| Streamed smoke, raw SVG | Technical PASS, visual quality PARTIAL | The local model repaired a duplicate SVG ID. HyperFrames rendered 36 frames and FFmpeg decoded the complete 3-second portrait MP4. Sampled luma motion was 0.369, just above the 0.35 threshold. The robot and mug were hard to identify on playback. |
| Streamed smoke, original typed schema | FAIL | All three responses stopped at 3,200 output tokens with incomplete JSON. Each response is preserved. |
| Model release before speech | PASS | The smoke run confirmed explicit Ollama release in 0.266 seconds, runner RSS at 0 MiB and NVML at the 15 MiB device baseline. The speech stage started after the project lock cleared. |

During the failed request, the workstation was on AC and the GPU stayed in P8 at 210 MHz with about 7 W draw. NVIDIA reported an enforced 15 W ceiling against a requested 115 W. Switching temporarily to Ubuntu's performance profile made no measurable clock difference. The original power-saver profile was restored. The source of the enforced cap remains unverified. [NVIDIA clock and power fields](https://docs.nvidia.com/deploy/nvidia-smi/index.html)

The GPU later reached P3, 1,350 MHz and 45 W during the same streamed benchmark. This was observed without a persistent host configuration change. Qwen3 8B completed the first streamed SVG in 587.61 seconds and its repair passed validation in 96.856 seconds. The compact typed schema now permits omission of unused paint, grouping and path fields while retaining the geometry and motion options. Engine and schema are saved in new experiment configurations.

The original running shell was interrupted between generation and render when the wrapper was edited. The render stage was rerun from saved output without repeating inference or changing the model's art. The final pilot clip is `output/benchmarks/scenes/smoke-stream-20261209/qwen3_8b/svg/01/shot.mp4`, with three samples in `contact-sheet.jpg`.

The streaming benchmark saves partial model output on interrupted requests. Build and benchmark results are recorded independently of the earlier supervised video.

## API-first integration acceptance

| Gate | Status |
| --- | --- |
| Branch parent c462ce4 and unchanged existing upstream pins | Checked via remote Git tree |
| Strict gateway settings, allowed role routes, schema validation and no local fallback | Offline regression tests implemented |
| Gateway release image and Redis startup | Pending local verification |
| Authorized provider quota and actual model routing | Pending account setup |
| Kokoro CPU synthesis and CPU renderer end-to-end | Pending new API profile verification |
| Vision API review and complete autonomous video | Pending |
| Publishing | Disabled |

The preceding workstation evidence concerns the earlier offline implementation, not the new API-first path. New CI results must be recorded separately. No provider API has been called by the remote implementation. Follow [API-first guide](omniroute.md) for explicit onboarding and acceptance probes.

**Remote CI evidence:** [run 48372035833](https://github.com/pratikadhikari-de/autonomous-shorts-studio/actions/runs/48372035833) at 6d3150c passed 35/35 offline regression tests, shell syntax, Compose configuration, tools container build, prepare-only compilation and strict MkDocs. API-specific tests cover unsafe policy rejection, free-only role restrictions, JSON Schema and usage evidence, quota-failure propagation without local fallback, mocked director checkpoints and vision image formatting. Verified remote tree retains all six original pins and adds only the OmniRoute gitlink; main remains 80bf877. These checks do not start a live gateway, make real provider requests or validate CPU media playback. The upstream [Docker publication workflow](https://github.com/cheaper-inference/OmniRoute/actions/runs/47662471466) reports success at the pinned release; the image pull and digest must be checked on the workstation.

## API-first workstation acceptance on 9 December 2026

The workstation integrated remote `c06f5bee7cbadcda898791cbb4c7c8aea072d3f0` and verified all seven submodule checkouts. Ubuntu 22.04.5, the i7-13650HX and the RTX 4070 are unchanged. At preflight 45 GiB of RAM, 24 GiB on Docker's root filesystem and 612 GiB on the workspace SSD were available. After the builds and media test, about 17 GiB and 607 GiB remained on those filesystems. Docker's root is `/home/pratik/.local/share/docker`. No local LLM was started or acquired.

| Gate | Result | Workstation evidence |
| --- | --- | --- |
| Gateway version, network and auth | PASS | OmniRoute reports 3.8.55. The published digest is `sha256:b0cd40ffb2e86e392191585ee06674bf9cbe51b92069b273b00395e75c04ab4d`. The dashboard binds to `127.0.0.1:20128`, login returned HTTP 200, and unauthenticated settings returned 401. Explicit private and egress subnets resolved the host's exhausted Docker address pools. |
| Redis health and persistence | PASS | Redis 8.6.5-alpine returned PONG and `rdb_last_bgsave_status:ok` after switching to the existing data volume's owner. Its snapshot previously failed with permission denied. Both gateway and Redis use named volumes. |
| Policy and key separation | PASS | The active settings report strict free access, paid-model hiding, ToS exclusion, and the unapproved-provider placeholder. The management key read settings with HTTP 200. The inference key was denied with 403. The autonomous wrapper stopped before dispatch. |
| Gateway provider egress | BLOCKED | DNS resolves inside the gateway, but IPv4 HTTPS to Groq and GitHub times out on the bridge. The same public Groq page returned HTTP 200 from a disposable container using host networking. The user daemon is running `dockerd --iptables=false` and its bridge reports masquerading disabled. The existing daemon and other workloads were left as found. |
| Offline regressions and docs | PASS | 37 tests, Compose validation, strict MkDocs and HTTP 200 on the local docs. Tests exercise blocked pre-dispatch onboarding, schema validation and simulated gateway errors without provider calls. |
| CPU speech, rendering and verification | PASS | The repository fixture at `output/ddcd6e4e4e060dc54179/short.mp4` is exactly 15 seconds at 1080 × 1920, 30 FPS and 450 decoded frames. It has AAC audio. Faster Whisper Base English matched all four lines, caption readability passed, and measured speech offsets were 0 ms. CPU HyperFrames capture to disk completed after streaming capture stalled before its first frame. |
| API text, vision, cost and production quality | BLOCKED | Provider egress and an approved account with fresh free quota are required. No provider inference or spending occurred during setup. Account dashboard verification, provider failover and an original API-directed Short remain pending. The media fixture uses the existing repository demo script. |

Kokoro 82M used 1,024.5 MiB peak process RSS, no CUDA allocation, 4.08 seconds to load and 2.40 seconds of synthesis for four lines. HyperFrames took 38.49 seconds and used 2,009.2 MiB peak sampled process-tree RSS. Docker sampled one render interval at 106% CPU and 439 MiB container working set. That CPU number is a sample. Gateway and Redis were configured with 2 GiB and 256 MiB limits and sampled at 551 MiB and 5.8 MiB respectively before Redis repair. Logs and resource records are under `output/api-acceptance-20261209/`.


## Provider transport correction

The remote review added credential-free HTTPS probes, a disposable host-network comparison, a startup and production guard, and offline regression tests. See the [repair procedure](omniroute.md#troubleshoot-provider-check-failures).

## Provider transport repair on 10 December 2026

`bash docker/check-provider-egress.sh --compare-host` reached zero of seven providers from the running gateway before repair. The disposable host-network control reached seven of seven. The effective rootless systemd unit contained `ExecStart=/usr/bin/dockerd-rootless.sh --iptables=false`. The default bridge reported `enable_ip_masquerade=false`. The separate host-loopback drop-in did not set either option. The service logs and local records inspected did not explain why the flag was originally added.

The owner approved restarting shared Docker. The effective unit and drop-in were backed up, then the single disabling flag was removed. Docker 29.10.0 returned with `enable_ip_masquerade=true`. The gateway and Redis returned healthy on their original named volumes. The documentation service was started again and all 21 previously running containers were verified by ID. The gateway remained pinned to OmniRoute v3.8.55.

| Official provider host | Before from gateway | After from gateway |
| --- | --- | --- |
| Groq | TIMEOUT | HTTP 401 |
| OpenRouter | TIMEOUT | HTTP 200 |
| NVIDIA | TIMEOUT | HTTP 200 |
| Z.ai | TIMEOUT | HTTP 401 |
| Gemini | TIMEOUT | HTTP 403 |
| Vercel AI Gateway | TIMEOUT | HTTP 200 |
| Cloudflare | TIMEOUT | HTTP 400 |

All seven post-repair responses arrived in 69–245 ms. These credential-free responses verify HTTPS transport. The local management inventory returned HTTP 200 with zero saved connections, which blocks credential validation. The studio client confirmed strict free routing and `blocked-no-approved-models`. No provider key was sent and no inference request was made.

The timeout regression checks Node's numeric DOMException cause code. Docker execution passed 6 probe tests, 37 studio tests and Compose validation. The local logs and private configuration backup are under `output/provider-egress-repair-20261210/`.

## Headless provider verification on 10 December 2026

The local management API returned one active NVIDIA API-key connection. Its cached discovery returned only Nemotron Super VL. A fresh management discovery returned HTTP 200 with source `api` and 33 models. The anonymous official model endpoint returned the same count and the same two target IDs. Discovery did not establish the key's inference permission, trial balance, or reset window. The connection has the gateway proxy option enabled. The headless operator avoids refreshing it through that configuration and obtains the official public catalog directly.

| Exact model ID | Official discovery | Classification | Strict routing |
| --- | --- | --- | --- |
| `z-ai/glm-5.3` | Absent from both listings and deprecated by NVIDIA | UNKNOWN | No NVIDIA free-catalog entry |
| `z-ai/glm-5.3-flash` | Present in public and fresh gateway listings | FREE_TRIAL_ONLY | No NVIDIA free-catalog entry |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | Present in cached, public and fresh gateway listings | FREE_TRIAL_ONLY | Free catalog entry lacks a hard-stop guarantee |

NVIDIA permits prototype use for internal evaluation under the trial terms. Production use requires separate authorization. Saved connection status is not proof of output. The pinned validator posts a one-token completion and can mark non-auth responses such as 429 valid. No NVIDIA completion was sent during the headless check because the account's zero-charge entitlement could not be verified. [GLM-5.3 deprecation](https://build.nvidia.com/z-ai/glm-5-3/build) · [GLM-5.3-Flash prototype](https://build.nvidia.com/z-ai/glm-5-3-flash/build) · [Nemotron Super VL prototype](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b/build) · [NVIDIA trial terms](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf)

The scoped candidate endpoints returned HTTP 200 with zero candidates for reasoning, coding and vision. The provider allowlist remained closed. A Docker invocation verified that the NVIDIA test blocked before dispatch. Model discovery, transport, account evidence, and inference are reported separately in `output/providers/`. See the [headless commands](omniroute.md#headless-provider-commands).

Public OpenRouter discovery returned HTTP 200 with 448 model IDs. Ten exact `:free` variants met the all-zero catalog-price check. Examples include `meta/muse-ember-1.1:free` and `nvidia/nemotron-3.5-super-vl:free`, each advertising image input and structured outputs. These are candidates for evaluation. Account access, actual role quality and strict gateway routing require separate evidence. Docker passed 45 Python regression tests, Compose validation and the strict MkDocs build.

## OpenRouter free production integration

| Gate | Status | Evidence |
| --- | --- | --- |
| Supported OmniRoute strict configuration | BLOCKED | The pinned Nemotron OpenRouter entry lacks a hard-stop guarantee. Muse Ember is absent from the pinned free catalog. The supported allowlist cannot alter those checks. |
| Exact OpenRouter production backend | PASS for offline safeguards | Docker passed 49 tests. Regressions covered zero-cost token accounting, credential-bound receipt expiry, stale catalog, missing vision capability and quota failure. The production wrapper stopped before dispatch when the staged credential and receipt were missing. |
| Live model inference and provider-reported cost | BLOCKED | The configured OpenRouter credential file was absent during verification. |
| Autonomous cloud-directed video | BLOCKED | Requires a successful standalone free inference receipt, then an original episode that passes the existing media and visual gates. |
| Groq credential metadata | BLOCKED | Awaiting a staged Groq key. |

Run the end-to-end acceptance using the [OpenRouter free production profile](omniroute.md#openrouter-free-production-profile). The table records the initial implementation run.

## Single env intake and native gateway configuration

The owner requested one local .env for all providers and no dashboard onboarding. Added protected template initialization, literal provider-only parsing, explicit conflict handling, stale evidence invalidation and a native Groq configuration command with live quota-header and owner Free-plan confirmation gates. Added the [dated provider research](provider-research.md). Offline CI verifies the code and configuration, not the owner's actual keys or provider plan. The remote changes do not import live credentials, activate paid routes, modify pinned upstream source or prove live inference. Native OpenRouter/other-provider compatibility still requires additional verified support; the exact zero-price OpenRouter profile is retained.

The local `init-env` run preserved existing assignments and set mode 0600. The file opened in the local editor. At this checkpoint, no provider key fields had been saved. Credential validation, Groq organization and quota confirmation, native routing, and the autonomous video require account evidence.

The pinned Groq import path creates proxy-enabled connections by default. The operator disables the proxy on its own imported connection through a settings-only PATCH and reads it back before opening the allowlist. It leaves the allowlist closed if the update fails. Docker ran 58 offline tests and built MkDocs in strict mode with no credential mounts.

## Live provider key and model report on 10 December 2026

Six keys were staged through `sync-env`. Cloudflare and direct xAI Grok had no supplied key. Docker contacted only the keys' assigned official endpoints.

| Provider | Credential evidence | Model and pricing evidence |
| --- | --- | --- |
| OpenRouter | HTTP 200 on protected current-key metadata | 448 public catalog IDs, including 10 exact all-zero `:free` variants. Nemotron Super VL passed an internal test. Muse Ember returned 429 twice. |
| Google Gemini | Anonymous 403, authenticated 200 | 50 IDs on the first catalog page. The visible Gemini 3.8 Flash has published Free-tier pricing. Project billing tier and quota were not independently verified. |
| Z.ai | Anonymous 401, authenticated 200 | 13 IDs. Published free GLM-4.5-Flash, GLM-4.7-Flash and GLM-4.6V-Flash were absent. The visible GLM-5.3-Flash is priced on Z.ai. |
| NVIDIA NIM | Models endpoint returned 200 with and without the key | 33 public IDs. GLM-5.3-Flash and Nemotron Super VL are free prototype offerings for internal evaluation. The key's inference authorization was inconclusive. |
| GroqCloud | Official API returned 401 with the staged key | No authenticated model list. Published Free-plan examples include GPT-OSS 120B, GPT-OSS 20B and Qwen3.8 27B. This key did not establish access to them. |
| Vercel AI Gateway | Public catalog returned 200. Protected credit endpoint returned 401 with the staged key | 535 public IDs. Team credit eligibility and access could not be verified. |

The ten exact OpenRouter free variants were `google/gemma-4-26b-a4b-it:free`, `google/gemma-4-31b-it:free`, `liquid/lfm-3-1.7b:free`, `meta/muse-ember-1.1:free`, `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`, `nvidia/nemotron-3-ultra-550b-a55b:free`, `nvidia/nemotron-3.5-lightning:free`, `nvidia/nemotron-3.5-super-vl:free`, `recursive/flint-v1.1:free`, and `scaledown/toolcall:free`. The current-key endpoint reports a USD key limit, which is separate from remaining free requests. All nine Grok IDs in OpenRouter's catalog had positive token prices.

`nvidia/nemotron-3.5-super-vl:free` returned `STUDIO_OK` through OpenRouter at 23 prompt tokens, 4 output tokens and $0 reported cost. A separate generation-ledger lookup returned HTTP 200 and confirmed the zero charge and both native token counts. Use stays limited to internal evaluation under the endpoint's trial terms. [OpenRouter free models](https://openrouter.ai/collections/free-models/) · [Nemotron endpoint terms](https://openrouter.ai/nvidia/nemotron-3.5-super-vl:free)

Strict OmniRoute returned zero candidates for writing, scenes and vision. The production candidate did not pass inference, so this run did not generate a video. No paid inference or local language model ran. The sanitized evidence is under `output/providers/`. Docker passed 60 regression tests and Compose validation.

## Groq Free-plan follow-up

A replacement Groq key authenticated and returned 11 models. The account billing page showed Free as the current plan. Direct GPT-OSS 120B text and Qwen3.8 27B vision with JSON both passed using 127 and 818 tokens respectively. Both completion responses reported a 1,000-request daily limit and an 8,000-token minute limit. A subsequent model-list call still returned no quota headers. The default strict OmniRoute routes were checked again and each returned zero candidates. No autonomous routing, failover or episode was verified. See the [complete free model inventory](provider-research.md#current-free-access-by-provider).
