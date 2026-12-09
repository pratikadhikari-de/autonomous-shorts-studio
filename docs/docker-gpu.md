# Docker GPU production

The supervised baseline ran in Docker. The [topic-only autonomous test](development-log.md) failed and development is stopped. The writer shares only Ollama's private loopback network. The speech and renderer containers have networking disabled. Cached model weights, pinned upstream renderer artifacts and the episode directory are mounted locally. No inference provider, image generator, publishing service or paid API is used.

## Prepare the images

The CUDA Container Device Interface must already expose `nvidia.com/gpu=all` in your Docker context. Run the preflight from the project directory.

```bash
docker run --rm --pull=never --network none --device nvidia.com/gpu=all \
  ubuntu:22.04 nvidia-smi
export STUDIO_OLLAMA_MODELS=/path/to/ollama/models
docker compose -f compose.gpu.yaml config -q
docker build --network host --target speech -f docker/studio.Dockerfile \
  -t autonomous-shorts-studio-speech:local .
docker build --network host --target renderer -f docker/studio.Dockerfile \
  -t autonomous-shorts-studio-renderer:local .
```

The image build needs access to public package registries. Production requires the Ollama executable and matching libraries in the paths selected by `STUDIO_OLLAMA_BINARY` and `STUDIO_OLLAMA_LIBRARIES`. Their defaults are `/usr/local/bin/ollama` and `/usr/local/lib/ollama`. The process itself runs entirely inside the CUDA container. HyperFrames uses the pinned build in `third_party/hyperframes` and the local GSAP dependency. Acquire Qwen3-TTS CustomVoice 1.7B or 0.6B in the workspace Hugging Face cache at `.cache/huggingface` and place the Faster Whisper Base English checkpoint at `.cache/whisper-base.en` before using the offline profile.

## Reproduce the supervised baseline

```bash
STUDIO_QWEN_SIZE=1.7B docker/produce.sh butterfly 45 qwen3:8b
```

The writer produces the storyboard and verifies positive GPU offload. It unloads the model and the script stops its container before launching speech. Qwen3-TTS synthesizes the dialogue with CUDA. The renderer reuses the speech checkpoint, composes the vector scenes and encodes the video with local Chromium and FFmpeg. The explicit duration is allocated in whole frames and FFprobe checks that the 45-second output contains exactly 1,350 frames at 30 FPS.

The final episode includes the MP4, storyboard, original animation composition, voice WAVs, soundtrack, SRT captions, representative frames and verification report. See the [verification record](verification.md) for run evidence.

## Monarch facts

The narration follows one monarch through an egg laid on milkweed, hatching, caterpillar growth and molting, the chrysalis, emergence, adult activity, egg laying and death. The scenes represent biological stages and do not imply that these events occur in 45 seconds. [U.S. Fish and Wildlife Service](https://www.fws.gov/species/monarch-danaus-plexippus) · [Monarch Joint Venture](https://monarchjointventure.org/monarch-biology/life-cycle/)

## Corrected experimental autonomous workflow

The shell preflight reserves 8 GiB of available host RAM and caps the Ollama service at 35 GiB. Set STUDIO_WRITER_MODEL, STUDIO_SCENE_MODEL or STUDIO_REVIEW_MODEL to override installed candidates explicitly. STUDIO_QWEN_SIZE=auto selects the speech size by available GPU memory before planning. Use a new directory for the changed checkpoint contract; subsequent attempts in that directory reuse the accepted plan and scenes. Old failed evidence remains unchanged.

```bash
STUDIO_DIRECTOR_DIRECTORY=output/creative/contract-v2-trial bash docker/autonomous.sh 'A funny robot loses its own instruction manual' 20
```

This is experimental, not a successful production acceptance. The technical gates reject partial ASR results as well as failed readability or synchronization.
