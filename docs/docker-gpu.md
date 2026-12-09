# Optional offline GPU production

**Historical / opt-in only.** The default workflow is now [OmniRoute API-first](omniroute.md). Local testing is stopped. To deliberately use the old autonomous wrapper, prefix its command with STUDIO_INFERENCE_BACKEND=ollama. Do not invoke the local benchmark as part of API setup.

This supersedes the earlier host-dependent Docker profile. The approved experiment uses a container-owned build of the six pinned upstreams and a serial pipeline. The earlier supervised video and failed autonomous run remain historical evidence in the [development log](development-log.md).

## 1. Host prerequisites and storage

Install or retain Docker Engine, a recent Compose plugin, Git, Bash and normal shell utilities (including flock), NVIDIA driver and working CDI configuration. No application language runtime is required on the host. The bootstrap first checks available RAM and workspace space, then checks Docker storage if accessible, the six submodule pins and GPU visibility. It reserves host memory and caps the Ollama service at 35 GiB, lightweight clients at 2 GiB and workers at up to 12 GiB. It refuses to build if accessible Docker storage has less than 30 GiB free. This is a conservative floor, not a guarantee of build capacity; optional images require additional space.

The workstation previously had approximately 20 GiB on its root filesystem and much more on its workspace NVMe. Verify Docker's actual data-root before building. Move Docker storage only with explicit owner approval; never prune indiscriminately.

## 2. Build

```bash
bash docker/bootstrap.sh
```

If package installation reports a DNS resolution error on this rootless daemon, run `STUDIO_BUILD_NETWORK=host bash docker/bootstrap.sh`. This setting applies to image builds. For explicit online weight acquisition, use `STUDIO_ACQUIRE_NETWORK=host` if the existing bridge cannot resolve external hosts. Production still uses disabled networking or Ollama's private loopback. The docs service reuses Docker's existing bridge and publishes only to host loopback.

This checks pins, pulls the official Ollama 0.40.13 image pinned by index digest, builds the tools, speech and renderer images, runs offline tests and strict MkDocs, checks a real CUDA tensor operation and attempts NVENC encoding. The renderer builds GSAP, the Lemo toolkit and HyperFrames from the checked-out upstream sources inside the image. No host executables, node_modules or virtual environments are mounted. Source is baked into images; rebuild after changes. Initial image and package acquisition require network access.

For installed images, run `bash docker/bootstrap.sh --check` to validate the pinned submodules, Compose configuration, tooling, CUDA, and NVENC without building or pulling images.

## 3. Acquire weights explicitly

Use the default persistent directory .cache/ollama/models or point STUDIO_OLLAMA_MODELS at the existing Ollama **models directory** (containing manifests and blobs). It is only data, not a host executable. Preserve it and stop any host model server using it before running the container workflow.

```bash
export STUDIO_OLLAMA_MODELS=/absolute/path/to/existing/models
bash docker/acquire.sh --speech-only
```

The above reuses existing LLM weights without updating their tags and acquires the two Qwen CustomVoice models and Faster Whisper Base English if missing. If the needed LLM tags are absent, explicitly pull them:

```bash
bash docker/acquire.sh qwen3:8b qwen3.8:27b qwen3-coder:30b
```

Acquisition containers may access the internet; production jobs cannot. The Ollama model directory is read-only during inference. Hugging Face weights persist in .cache/huggingface and outputs in output/. No generated videos, cache contents or reference voices belong in Git. Weight revisions and all transitive package wheels are not yet hash-locked.

## 4. Approved visual benchmark

Smoke-test one brief through both contracts before running the production comparison:

```bash
STUDIO_BENCHMARK_BRIEFS=1 STUDIO_BENCHMARK_DIRECTORY=output/benchmarks/scenes/smoke \
  bash docker/benchmark-scenes.sh qwen3:8b
```

```bash
bash docker/benchmark-scenes.sh
```

Three models, ten identical briefs and two contracts give 60 trials, with up to three attempts per trial. The benchmark client shares Ollama's private network and PID namespace to sample runner memory; it does not share the host PID namespace. It unloads models serially, stops Ollama and renders accepted scenes in a separate offline container. Resume the same run with:

```bash
STUDIO_BENCHMARK_DIRECTORY=output/benchmarks/scenes/EXISTING_RUN bash docker/benchmark-scenes.sh
```

Failed completed trials are retained, not silently retried; use a new run directory for changed configurations. See [model evaluation](model-evaluation.md) for scorecard interpretation. A missing model or insufficient RAM produces BLOCKED evidence rather than automatic model acquisition.

## 5. Production trials

```bash
bash docker/produce.sh butterfly 45 qwen3:8b
STUDIO_DIRECTOR_COMEDY=1 STUDIO_SCENE_CONTRACT=typed STUDIO_DIRECTOR_DIRECTORY=output/creative/typed-trial bash docker/autonomous.sh 'Character comedy about a misunderstanding between two speakers' 20
```

The first is the previously supervised-style baseline. The second is experimental. Use svg instead of typed to compare the original interface. Set STUDIO_WRITER_MODEL, STUDIO_SCENE_MODEL or STUDIO_REVIEW_MODEL to select an installed model. STUDIO_QWEN_SIZE=auto uses available VRAM. All major GPU stages run serially; the wrapper lock prevents overlapping wrapper jobs. The renderer requires a validated speech checkpoint and cannot load a speech model. Manual Compose commands bypass the wrapper lock.

The director rejects incomplete technical gates (including PARTIAL ASR). Visual review samples three frames per scene; human playback is still required for comedy timing and motion assessment.

## 6. Optional voice benchmark containers

```bash
docker compose build kokoro chatterbox
docker compose run --rm -T acquire-kokoro
docker compose run --rm -T acquire-chatterbox
docker compose run --rm -T speech python benchmark_voices.py qwen-small qwen-large --device cuda --output output/benchmarks/voices-docker
docker compose run --rm -T kokoro python benchmark_voices.py kokoro --output output/benchmarks/voices-docker
docker compose run --rm -T chatterbox python benchmark_voices.py turbo nano --device cuda --output output/benchmarks/voices-docker
```

Run these one at a time, with Ollama stopped. Use the same fresh output directory for each worker so every backend receives a stable random label. Keep the answer key and worker logs closed during listening. Qwen VoiceDesign is optional. Run acquire-speech with the command `python fetch_models.py qwen-design` before evaluating qwen-design. The current autonomous route uses Qwen CustomVoice. Voice alternatives can be benchmarked and compared by listening.

## 7. Documentation and shutdown

```bash
docker compose up -d docs
docker compose stop docs
```

MkDocs is available only on http://localhost:8000. Production wrappers clean up their own Compose projects. Do not remove persistent model data when stopping services.

## Acceptance

The Docker-only configuration and offline tool image are checked by CI. The heavyweight image builds, GPU smoke tests, model acquisition, actual rendered benchmark and three autonomous videos still require workstation evidence. The no-go for unattended/public production remains.
