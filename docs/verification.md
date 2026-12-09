# Verification

## Evidence — 9 December 2026

Code baseline: e5633df4d169a50dee16d6684cf6c2a4296af996. Initial documentation commit: fcd13b855b1a13aa3ec30f7d49aad698551cbb5b.

| Gate | Result | Evidence |
| --- | --- | --- |
| Source integrity | PASS | Remote Git tree contains six pinned mode-160000 gitlinks |
| Unit suite | PASS | 6/6 tests, Python 3.13.5; local reconstructed files verified against Git blob hashes |
| Offline preparation | PASS | Four-scene demo generated story.json (369 bytes) and index.html (2951 bytes), episode 1617e22c440865ea5010 |
| Low-memory guard | PASS | Real sandbox cgroup limit 4 GiB; hardware.py rejected insufficient available RAM |
| Documentation navigation and relative Markdown links | PASS | Seven navigation entries; no missing local Markdown targets in inspected docs |
| Strict MkDocs build | BLOCKED | MkDocs absent; pip could not obtain version 1.6.1 |
| Real LLM, voice and render | BLOCKED | GitHub clone DNS failure, no Ollama or Bun, Node 22.16 below required 22.19, insufficient sandbox RAM |
| YouTube publishing | NOT IMPLEMENTED | Dry-run only |

The six unit tests cover CPU/GPU selection (synthetic hardware), low-memory rejection, valid demo, unsupported action and HTML escaping. The actual host probe was exercised separately. No real GPU or model inference was performed. The offline preparation is not a playable video; no browser rendering or audio was checked.

## Cross-check findings

- Preflight selects models using estimated budgets, not measured inference capacity. Render-worker count is advisory, not wired to HyperFrames.
- Model selection is recomputed at runtime and may select an Ollama tag not pulled during setup.
- A prepare-only run can overwrite a completed episode's HTML; a publication manifest alone can suppress rerender even if the MP4 is missing.
- Story validation does not normalize all malformed types; duration lists are not independently validated before HTML compilation.
- Voice fallback trusts the worker duration manifest without independently verifying every WAV.
- Setup may install only the first eligible voice family plus Kokoro; intermediate fallback candidates require --all-voices.
- Docker, Lemo production adapters, semantic originality checks and publishing remain outstanding.

These findings are recorded as open engineering issues, not claimed fixed.

## Reproduce

    python -m unittest discover -s tests -v
    python studio.py demo --prepare-only
    python hardware.py
    python -m pip install -r requirements-docs.txt
    python -m mkdocs build --strict

Run a full demo on a supported host, inspect the MP4 with ffprobe, listen to each backend and measure peak memory and unload behavior before accepting the model-selection policy.

Automated CI has been added for unit tests, offline preparation and strict documentation build; its remote outcome must be checked before declaring it passed.
