# Roadmap

**Corrective experiments approved; unattended production remains no-go.** The plans below describe earlier milestones. The latest go/no-go decision and conditions for any future evaluation are in the [development log](development-log.md).

## Local verification sequence

The December 2026 checkout starts at `80bf877`. Six baseline unit tests and the offline storyboard demo passed on Ubuntu 22.04. Benchmarks start with existing Ollama models and one speech worker at a time. The NVIDIA kernel driver reports 595.99.02 while NVML reports 595.112, so CPU operation is the first acceptance target.

1. Verify the pinned upstreams and test the smallest viable local speech and rendering stack using workspace storage for downloads and temporary files.
2. Record structured story generation and explicit model unloading. Validate speech checkpoints and rendered media so interrupted runs can resume.
3. Generate one dialogue comedy, one slapstick episode, and one absurd technology episode through the same pipeline. Decode each MP4 and inspect representative frames and dialogue.
4. Compare remaining model candidates and document deployment and publishing gates from the evidence collected on this host.

| Phase | Deliverable | Acceptance |
| --- | --- | --- |
| A | Verified baseline | Offline tests, host setup, real local demo MP4 |
| B | Voice and hardware calibration | Compare voices, measure memory, latency and unloading; select best eligible engine |
| C | Lemo-Opuscar integration | Reuse code-only styles, sound effects and ASR; three visually distinct comedy episodes |
| D | Creative director | Diverse original concepts, review and semantic deduplication |
| E | Docker and reliability | Host preflight before installation, isolated services, restart and resource limits |
| F | YouTube and feedback | Explicit consent, channel verification, private upload, reconciliation, analytics |

Prioritize measured acceptance over adding features. The initial studio must not claim automatic public posting or production-grade comedy until validated. The upstream packages remain unchanged.
