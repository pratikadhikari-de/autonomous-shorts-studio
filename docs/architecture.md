# Architecture

## Execution sequence

1. **Hardware preflight:** inspect available host RAM, NVIDIA VRAM, CPU affinity and free disk.
2. **Story generation:** use Shortube's Ollama adapter; recent titles inform the prompt.
3. **Validation:** restrict story keys, dialogue length, characters and available actions.
4. **LLM unload:** request keep_alive=0 from the configured Ollama endpoint.
5. **Speech:** launch a backend-specific Python worker, write WAV files and durations, then exit.
6. **Animation:** compile an HTML/GSAP composition with measured speech timings.
7. **Render:** invoke HyperFrames and write a dry-run publication manifest.

The stages run serially. Separate speech environments isolate incompatible dependencies. Failure of an eligible installed voice worker triggers the next candidate. There is no guaranteed capacity or measured maximum yet.

## Source boundaries

| Path | Responsibility |
| --- | --- |
| hardware.py | Resource detection and heuristic selection |
| setup.py | Host installation |
| studio.py | Story validation, orchestration, scene compilation |
| voice_worker.py | Speech adapters |
| templates/episode.html | Procedural visual template |
| third_party/ | Pinned upstream code, never edited |
| output/ | Generated local episodes, ignored by Git |

## Episode contract

A story has a title and 3–6 scenes. Each scene has a speaker (human or robot), action (talk, jump, shock, think), and line (1–100 characters).

Each completed episode has story.json, index.html, WAV files, durations.json, voice-backend.json, short.mp4 and publication.json. The latter records dry-run status, not a YouTube video ID.

The content hash is an exact duplicate key, not semantic deduplication. No arbitrary LLM-generated code is executed.
