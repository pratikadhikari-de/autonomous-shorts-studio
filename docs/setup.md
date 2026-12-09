# Getting started

## Host setup (Ubuntu)

Install Python 3.11 or 3.12 with venv support, Node >=22.19, npm, Bun 1.4.4, FFmpeg, espeak-ng, Git and Ollama. Start Ollama locally. The initial dependency and model downloads require internet.

```bash
git clone --recurse-submodules https://github.com/pratikadhikari-de/autonomous-shorts-studio.git
cd autonomous-shorts-studio
sudo apt install ffmpeg espeak-ng python3-venv
python3 -m venv .venv
source .venv/bin/activate
python setup.py
```

The preflight prints an estimated resource plan without installing packages. Inspect it before applying setup.

```bash
python setup.py --apply
python studio.py demo --prepare-only
python studio.py demo
```

The prepare-only command compiles HTML and JSON without speech or video rendering. It does not by itself create a playable video. Full rendering requires installed runtime dependencies and downloaded models.

Use `python setup.py --apply --all-voices` to install every eligible speech engine; the default installs the highest-ranked candidate and Kokoro.

## LLM episodes

```bash
python studio.py generate
python studio.py generate --model qwen3:4b
python studio.py loop --interval 86400
```

The loop attempts one episode, waits the interval, and repeats while the host and process are running. Stop with Ctrl+C. There is no system service or container deployment yet. No command uploads a video.

## Documentation and tests

```bash
python -m pip install -r requirements-docs.txt
python -m unittest discover -s tests -v
python -m mkdocs build --strict
python -m mkdocs serve
```

MkDocs serves the local manual; it does not start the studio pipeline.
