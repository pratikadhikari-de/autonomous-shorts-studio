# Autonomous Shorts Studio

A local 2D production pipeline for narrated nature shorts and procedural comedy. A local language model writes the storyboard, a speech model delivers the narration, and the renderer animates vector artwork from the repository.

The Docker GPU profile uses offline model weights, keeps its production stages isolated, and saves an independently verified video package for review.

**Status:** Corrective development approved. Container-only execution and the comparative benchmark are implemented; unattended production is still no-go. The supervised Docker demo and the failed autonomous run are documented separately. [Development log](development-log.md)

## Start here

- [Docker GPU production](docker-gpu.md) covers migration, image builds and the approved benchmark.
- [Getting started](setup.md) covers the Docker-only setup.
- [Architecture](architecture.md): data and execution flow.
- [Hardware and models](hardware.md): resource selection and limits.
- [Upstream dependencies](upstreams.md): pinned repositories and integration status.
- [Verification](verification.md): tests and acceptance evidence.
- [Roadmap](roadmap.md): next engineering milestones.

No live publishing is enabled. Output is local and intended for review.
