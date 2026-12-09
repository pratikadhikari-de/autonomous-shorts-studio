# Architecture

## API-first deployment

```text
Provider APIs <--> OmniRoute + Redis (quota state; persistent)
                         |
                  isolated writer / reviewer
                         |
                  validated scene checkpoint
                         |
             Kokoro CPU (or optional Qwen3-TTS)
                         |
            HyperFrames / FFmpeg / Whisper (offline)
                         |
                  technical gates + vision review
                         |
                  MP4 + dry-run manifest
```

Only OmniRoute has provider-network access. The API client never starts Ollama. Free-only role aliases and gateway policy checks apply before dispatch. See [API-first operation](omniroute.md).

The studio asks eligible API models sequentially (or explicitly selected local LLMs in the offline profile) to write pitches, score the pitches and direct the storyboard. The review scores originality, opening hook, setup, escalation, punchline, visual humor and feasibility. Prior titles and premises inform the reviewer. A normalized title and dialogue filter also checks completed and prepared episodes. Reviewer judgments and candidates are stored alongside selected boards under `output/creative/`.

The generated-story route accepts a topic and duration. Comedy mode asks the selected writer for three pitches, scores them against the brief and past premises, and records the model's selection. Each beat includes a caption line, a voice and performance direction, sound effect, and an animation brief. An empty line marks a deliberate silent beat. The scene model supplies geometry and motion as raw SVG or typed data. The typed compiler emits bounded SVG and the same GSAP animation format used by the raw contract. Measured speech duration sets scene timing and the caption remains on screen for at least 2.4 seconds. The speech worker exits before rendering. Lemo supplies synthesized effects, caption box inspection and speech verification.

## Animation capabilities

| Capability | Reusable implementation |
| --- | --- |
| Generated art | Shapes, paths, groups, gradients in raw SVG, typed geometry and paint |
| Generated motion | Horizontal and vertical movement, rotation, scaling and opacity, with one-way and repeating motion |
| Legacy demo rigs | Office dialogue, stage slapstick and kitchen object rigs, with mouth pulses, reactions and camera push-in |
| Audio | Kokoro character casting by default, optional Qwen CustomVoice delivery, procedural music and action cues from Lemo |
| Readability | High contrast captions within the portrait safe area, checked in Chrome |
| Output | 1080 × 1920, 30 FPS, H.264/AAC, a full decode and three frames for review |

## Checkpoints

The episode directory is keyed by a SHA-256 digest of the canonical storyboard. Each completed speech attempt is promoted after validating the WAV headers, samples and durations. Reuse verifies the stored WAV checksums. A published dry-run manifest includes a media checksum and renderer identifier. If the MP4 is missing or fails the checksum, a render can resume from speech. Prepare-only HTML lives under `preview/`.

### Decisions

- **ADR 1 — API-first, serial media stages.** OmniRoute owns provider discovery and quota state; the writer holds no model locally. A short-lived isolated speech container owns its model. Ollama remains an explicit offline alternative.
- **ADR 2 — Use one production composition format.** HyperFrames consumes the studio's HTML and mixed audio. Lemo can render that same document through its `window.render(t)` interface for a comparable test. Lemo also supplies standalone utilities.
- **ADR 3 — Keep scheduling and publishing local.** A dry-run manifest carries the video hash, title, premise, privacy and optional schedule fields. It contains no credentials.

### Container-only boundary

```text
Host shell: hardware preflight, Docker orchestration, Git pins
    |
    +-- OmniRoute + Redis + API writer (gateway-only provider egress)
    +-- optional Ollama + writer (private loopback, no egress)
    +-- isolated speech (no network)
    +-- renderer + ASR (no network)
    +-- visual reviewer (through the approved free gateway)
    +-- tools + MkDocs (container)

Persistent mounts: output, model/cache data, optional authorized voices.
No host runtime executables or dependency folders.
```
