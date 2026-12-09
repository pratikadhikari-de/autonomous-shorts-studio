# Autonomous Shorts Studio

Local procedural 2D comedy production. No generative video or image models.

## Upstream reuse

| Submodule | Role | License |
|---|---|---|
| HyperFrames | HTML/SVG/GSAP to MP4 | Apache-2.0 |
| Kokoro | Local speech | Apache-2.0 |
| Shortube | Existing LLM client and future YouTube integration | MIT |

All upstreams are pinned, unmodified Git submodules. Our adapters live outside third_party. Shortube's uploader is not enabled yet: its default public visibility and pickle token storage need a reviewed integration, including channel verification, consent and duplicate prevention.

## Setup on Ubuntu

Requires Python 3.11 or 3.12, Node >=22.19, Bun 1.4.4, FFmpeg and espeak-ng. Installation and initial model downloads require internet.

    git clone --recurse-submodules https://github.com/pratikadhikari-de/autonomous-shorts-studio.git
    cd autonomous-shorts-studio
    sudo apt install ffmpeg espeak-ng python3-venv
    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    pip install ./third_party/kokoro
    (cd third_party/hyperframes && bun install --frozen-lockfile && bun run build)
    npm install
    python studio.py demo

The demo creates output/<episode-id>/index.html, audio, storyboard and MP4. Use --prepare-only to compile the scene without invoking the renderer or TTS. Run from repository root.

For original LLM-written episodes, install and start Ollama and pull your chosen model:

    ollama pull qwen2.5:7b
    python studio.py generate --model qwen2.5:7b
    python studio.py loop --model qwen2.5:7b --interval 86400

The loop is local, sequential, and never uploads. Each exact storyboard is deduplicated. Output directories hold publication manifests for future integration. Stop with Ctrl+C. Use only a trusted local machine for credentials.

## Status

Initial integration draft, not an end-to-end verified release. Upstream interfaces inspected at pinned commits. No live upload, automated comedy scoring, analytics, semantic deduplication, or continuous deployment yet. First acceptance: render three different episodes, inspect their frames and audio, then implement private YouTube test uploads with explicit authorization.

    python -m unittest discover -s tests

