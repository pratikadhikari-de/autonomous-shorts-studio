# Architecture

![Serial data flow from hardware preflight to the MP4 and dry-run manifest](assets/pipeline.svg)

The studio asks local LLMs sequentially to write pitches, score the pitches and direct the storyboard. The review scores originality, opening hook, setup, escalation, punchline, visual humor and feasibility. Prior titles and premises inform the reviewer. A normalized title and dialogue filter also checks completed and prepared episodes. Reviewer judgments and candidates are stored alongside selected boards under `output/creative/`.

The storyboard uses two actor slots, a setting, a short caption line and a motion for each beat. An empty line marks a deliberate silent beat. The renderer compiles the storyboard into deterministic SVG and GSAP. Measured speech duration sets scene timing and the caption remains on screen for at least 2.4 seconds. The speech worker exits before the render begins. Lemo contributes synthesized effects, caption box inspection and speech verification.

## Animation capabilities

| Capability | Reusable implementation |
| --- | --- |
| Dialogue | Office background, human and robot rigs, speaker movement and mouth pulses |
| Slapstick | Stage background, the same character rigs, jumps, falls, spins and dodges |
| Absurd objects | Kitchen background, toaster and plug rigs with the same motion and timing contract |
| Reactions | Surprise scaling, thinking tilt, action sounds |
| Camera | Focused push-in on a thinking or surprised character |
| Audio | Two voice personas, procedural music and action cues from Lemo |
| Readability | High contrast captions within the portrait safe area, checked in Chrome |
| Output | 1080 × 1920, 30 FPS, H.264/AAC, a full decode and three frames for review |

## Checkpoints

The episode directory is keyed by a SHA-256 digest of the canonical storyboard. Each completed speech attempt is promoted after validating the WAV headers, samples and durations. Reuse verifies the stored WAV checksums. A published dry-run manifest includes a media checksum and renderer identifier. If the MP4 is missing or fails the checksum, a render can resume from speech. Prepare-only HTML lives under `preview/`.

### Decisions

- **ADR 1 — Run model stages in order.** Ollama runs in a pinned official container. A short-lived isolated speech container owns its model. SQLite or a message broker would add deployment work without helping these single-host stages.
- **ADR 2 — Use one production composition format.** HyperFrames consumes the studio's HTML and mixed audio. Lemo can render that same document through its `window.render(t)` interface for a comparable test. Lemo also supplies standalone utilities.
- **ADR 3 — Keep scheduling and publishing local.** A dry-run manifest carries the video hash, title, premise, privacy and optional schedule fields. It contains no credentials.

### Container-only boundary

```text
Host shell: hardware preflight, Docker orchestration, Git pins
    |
    +-- Ollama + writer (private loopback, no egress)
    +-- isolated speech (no network)
    +-- renderer + ASR (no network)
    +-- visual reviewer (private Ollama loopback)
    +-- tools + MkDocs (container)

Persistent mounts: output, model/cache data, optional authorized voices.
No host runtime executables or dependency folders.
```
