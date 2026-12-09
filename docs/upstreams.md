# Upstream dependencies

The parent Git tree pins seven repositories. Verify the checkout with `git submodule status --recursive` and inspect tracked changes with `git diff --submodule`.

| Upstream | Pin | License and integration |
| --- | --- | --- |
| [HyperFrames](https://github.com/heygen-com/hyperframes) | `8c3a2924c43177a44e3c64f43105db24b9f66cb1` | Apache-2.0. Builds CLI 0.10.28, production Chrome/FFmpeg adapter. |
| [Shortube](https://github.com/alimaandev/shortube) | `6313f657995bd3b4ddf55a2ae688f9acabb27c16` | MIT. Reviewed uploader. Direct Ollama API supplies schema and unload controls in the optional offline profile. |
| [Kokoro](https://github.com/hexgrad/kokoro) | `dfb907a02bba8152ca444717ca5d78747ccb4bec` | Apache-2.0. CPU TTS, two bundled English voice profiles. |
| [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) | `022e286b98fbec7e1e916cb940cdf532cd9f488e` | Apache-2.0. CustomVoice and VoiceDesign worker interfaces. |
| [Chatterbox](https://github.com/resemble-ai/chatterbox) | `ab55923c27757c90cfcc407baa57dc25a7d25217` | MIT. Optional Turbo and Nano interfaces from the same package. |
| [Lemo-Opuscar](https://github.com/lemomo-ai/lemo-opuscar) | `439b98af08b04400f8fd8a8dd19cd773c0c96532` | MIT core code. Reused sound synthesis, caption box checks, ASR and comparison renderer. |

| [OmniRoute](https://github.com/cheaper-inference/OmniRoute) | `07315b10ac3293c54187b125a8041b097937bd19` | MIT. v3.8.55; API-first routing and quota management via published container. |

The OmniRoute runtime uses its versioned image, not modifications to the pinned source. Redis provides its quota/cache sidecar. See [API-first guide](omniroute.md).

## Lemo toolkit

The pinned toolkit includes SVG and Canvas drawing helpers in `core/lib.js`, deterministic `window.render(t)` frame capture, `sheet.py` for contact sheets, `srt.py` for subtitle timing and `readcheck.mjs` for on-screen text. Its audio modules include procedural effects, physical string modeling and sample-based instruments. Code-led references for future technique evaluation include Chalkboard, Rubber Hose, Memphis Diorama and Microgame. The pilot uses original vector art and synthesized music and effects.

Lemo's top-level license puts project documentation under CC BY-NC 4.0 with additional filmmaking permissions. Project-owned demo films and stills are generally CC BY 4.0. Review `REUSE.toml`, each demo's credits, model cards, sample terms and font notices before distributing those assets. This integration calls Lemo's MIT-licensed code and carries no copied demo footage, generative image prompts, third-party sound samples or bundled fonts.

## Publishing review

Shortube's `shortube/upload.py` implements OAuth credential loading and refresh, channel listing, resumable multipart submission, and scheduled uploads using private visibility. Its script wrapper defaults to public visibility. Future studio integration requires a verified channel ID, a recorded episode-specific authorization, a daily limit, an emergency stop, and reconciliation against existing uploads after a timeout. The current studio writes content-addressed dry-run manifests with `authorized: false`.
