# Autonomous Shorts Studio

Local procedural 2D comedy production. No generative video or image models.

## Upstreams
HyperFrames (render), Shortube (LLM client; uploader pending), Kokoro, Qwen3-TTS and Chatterbox (speech), Lemo-Opuscar (style/audio/ASR toolkit, evaluation pending). All pinned as unmodified submodules. Chatterbox is retired research as of August 2026; use only as an optional backend.

## Hardware-aware host setup (Ubuntu)
Python 3.11 or 3.12, Node >=22.19, Bun 1.4.4, FFmpeg, espeak-ng, Ollama. NVIDIA CUDA is the initial GPU target; other GPUs use CPU fallback pending validation. Initial downloads require internet.

    git clone --recurse-submodules https://github.com/pratikadhikari-de/autonomous-shorts-studio.git
    cd autonomous-shorts-studio
    sudo apt install ffmpeg espeak-ng python3-venv
    python3 -m venv .venv
    source .venv/bin/activate
    python setup.py
    python setup.py --apply
    python studio.py demo

The first setup command only reports available CPU, RAM, NVIDIA VRAM, disk and a conservative model plan. Apply installs the recommended voice backend and Kokoro fallback in separate virtual environments. Use --all-voices to install all eligible backends. Model weights download on first use; Ollama model pulls during setup. Actual model limits are not benchmarked. CUDA compatibility must be verified by a real inference. Selection is based on available resources, not maximum theoretical capacity or proven model quality.

    python studio.py generate
    python studio.py loop --interval 86400
    python studio.py demo --prepare-only
    python -m unittest discover -s tests

LLM inference completes and sends an explicit Ollama unload request, then the speech worker runs in its own subprocess and exits before rendering. Failed speech candidates fall through to installed, eligible alternatives. No parallel model residency is required. Only exact storyboard duplicates are prevented. Optional voices/human.wav and voices/robot.wav must be original or explicitly authorized reference clips longer than five seconds; never commit them. Chatterbox built-in conditioning may be available; otherwise missing reference audio triggers fallback.

## Remaining
Docker setup is pending; host preflight is implemented first. Lemo-Opuscar renderer/style/audio/ASR integration is not implemented yet; exclude image-generation styles. Full rendering, GPU compatibility, model quality, resource limits and automatic publishing remain unverified. Dry-run only. No live upload. 

## Documentation

Read [the documentation](docs/index.md) or serve it locally:

    python -m pip install -r requirements-docs.txt
    python -m mkdocs serve
    python -m mkdocs build --strict
