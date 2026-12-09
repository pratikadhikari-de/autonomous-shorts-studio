# Upstream dependencies

All six dependencies are Git submodules pinned by the parent tree. Do not patch upstream source. Implement adapters outside third_party.

| Upstream | Pin | License | Current usage |
| --- | --- | --- | --- |
| [HyperFrames](https://github.com/heygen-com/hyperframes) | 8c3a2924c43177a44e3c64f43105db24b9f66cb1 | Apache-2.0 | Render adapter |
| [Shortube](https://github.com/alimaandev/shortube) | 6313f657995bd3b4ddf55a2ae688f9acabb27c16 | MIT | LLM adapter; uploader pending |
| [Kokoro](https://github.com/hexgrad/kokoro) | dfb907a02bba8152ca444717ca5d78747ccb4bec | Apache-2.0 | CPU TTS adapter |
| [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) | 022e286b98fbec7e1e916cb940cdf532cd9f488e | Apache-2.0 | TTS adapter |
| [Chatterbox](https://github.com/resemble-ai/chatterbox) | ab55923c27757c90cfcc407baa57dc25a7d25217 | MIT | Optional TTS adapter; retired upstream |
| [Lemo-Opuscar](https://github.com/lemomo-ai/lemo-opuscar) | 439b98af08b04400f8fd8a8dd19cd773c0c96532 | Review before asset reuse | Pinned, integration pending |

Runtime libraries and model weights may carry additional terms. Review voice references, music samples, fonts and other assets separately. Only original or authorized voice recordings may be used. Do not use Lemo styles requiring image generation.

Verify pins with:

```bash
git submodule status --recursive
git diff --submodule
```

An explicit upstream upgrade requires a compatibility review and rerunning acceptance tests.
