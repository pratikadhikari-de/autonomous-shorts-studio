# Inference Hub pilot integration

This optional profile reuses the existing Studio director, typed scene compiler, Kokoro speech worker, renderer and verification/review stages. It does not start another OmniRoute instance. It requires the already deployed and explicitly authorized Inference Hub pilot, a dedicated Studio project key bound to all selected models, and reviewed per-call output limits. No paid fallback, auto model, provider key or management key is used.

The lightweight tools image is transferred from the original daemon to the verified independent Hub SSD daemon if it is missing there. The image ID must match. No build, download or deletion is performed. The writer joins only the pilot's internal Compose network and reads a single private project-key file. Tracked root Python source is mounted read-only so the changed client/director run without rebuilding. Existing speech and renderer containers continue on the original daemon. Do not mount the entire repository or provider credential directory in the writer.

## First full workflow

In the Studio checkout on develop/inference-hub-pilot, set these values to match your actual locally reviewed authorization. The model values below are examples; only use them if each binding is approved. The output cap must be at most the smallest reviewed bound across the roles. Store the gateway project key (not a provider key) in an ignored file owned by you, mode 0600. Do not enter the key into shell command history.

```bash
export STUDIO_HUB_REPO=/media/pratik/ssd_linux/inference_hub
export STUDIO_HUB_KEY_FILE="$PWD/.provider-credentials/inference-hub-project-key"
export STUDIO_INFERENCE_BACKEND=hub-pilot
export STUDIO_WRITER_MODEL=groq/openai/gpt-oss-120b
export STUDIO_SCENE_MODEL=groq/openai/gpt-oss-120b
export STUDIO_REVIEW_MODEL=groq/qwen/qwen3.8-27b
export STUDIO_HUB_MAX_OUTPUT=2048
bash docker/hub-writer.sh prepare
bash docker/hub-writer.sh python -m omniroute_client
# The next command consumes authorized live inference. Run only after review.
bash docker/api-produce.sh 'A funny robot loses its instruction manual' 15
```

The first two commands use local image transfer and model discovery only. The production command executes one complete director/render/review attempt, retaining checkpoints and technical verification. The existing director may make several bounded calls; the native pilot does not guarantee whole-task capacity. Review the intended workload and current allowance before running. Do not run another producer concurrently on the same account. If quota, binding expiry, truncation or a schema error blocks the workflow, preserve evidence and stop. The pilot makes no automatic plan or scene repair requests; the operator can investigate before explicitly resuming. Inference receipts record started, schema-valid or blocked calls; a rejected completion retains reported usage and finish reason when available. Missing usage is unknown, not zero. A rejected review is not a successful video. No upload or publication is performed.

The new profile respects the pilot's 2 MiB request and 2048-or-lower completion bound, and records the backend and bound in checkpoints. It uses the existing JSON schema validation. Existing Studio routes remain unchanged. The separate branch has credential-free mocked client tests; actual cross-daemon image transfer, full rendering and live review require workstation verification. Use a fresh output directory rather than forcing a checkpoint with different configuration.

## Workstation preflight on 2026-12-10

The installed tools image had the same image ID on both daemons. The writer reached the native pilot's model catalog on the internal Compose network using its dedicated project key. The key showed one allowed connection and GPT-OSS 120B in its catalog. The requested vision model requires an explicit grant on that key and a fresh reviewed binding. The writer had no direct provider or management credentials.

The Kokoro worker found its installed package in the original daemon. The existing renderer found FFmpeg, FFprobe, and the shared cached Whisper model. The isolated Studio checkout used a separate output directory.

Before production, the Hub dashboard recorded four lifetime requests, 1,551 prompt tokens, and 617 completion tokens. Studio's project had one request, 143 prompt tokens, and 465 completion tokens. The dashboard reported $0.00 for both totals. These counts include the earlier live pilot. The previous binding expired at 16:17 CET. At this checkpoint, production was paused pending fresh Groq authorization.

## Bounded resume

Set `STUDIO_HUB_MAX_REQUESTS` to the authorized total when running a bounded episode. Studio counts saved calls, including a rejected or interrupted call, before dispatch. It reserves the last slot for vision. For reviewed Groq GPT-OSS routes, the storyboard uses provider-constrained JSON and local validation. If one fewer scene-generation call remains than the number of unfinished scenes, Studio can request two scenes together using compact typed geometry. It compiles each through the existing visual validator and retains accepted scene checkpoints. A failure still stops the producer. Resume the same output directory only with operator authorization and sufficient remaining calls.

## First complete local render on 2026-12-10

The Studio key exposed two scoped Groq routes. GPT-OSS 120B proposed three concepts and selected *Lost in Translation*. Eight bounded completion attempts produced the selected concept, four-scene storyboard and four animated vector scenes. Two responses were rejected by Groq during JSON generation and reported no token counts. The operator approved two explicit checkpoint resumes. Studio reused accepted content throughout.

The final scene's typed payload used a primitive as a parent. The compact compiler now wraps that primitive and its children in a valid SVG group and retains the original motion target. Kokoro generated all four lines. The renderer redistributed existing scene holds on frame boundaries and used 1.04× speech tempo to fit exactly 15 seconds. HyperFrames encoded 1080 × 1920 H.264 at 30 fps with AAC audio. Full decode, caption readability and synchronization passed. Base Whisper reported one homophone mismatch. The already installed small English model rechecked the same encoded audio and matched all four lines.

The workstation opened the MP4 in VLC. After an explicit one-call renewal, Qwen 3.8 27B approved the rendered contact sheet and reported 1,467 input and 89 output tokens. The complete episode used nine attempted requests and 6,306 reported input plus 6,002 reported output tokens. Two failed requests reported no counts. The Hub dashboard reported $0.00, and the owner confirmed Groq Free with billing inactive before writing and review. A provider invoice was not inspected. No publication was triggered.
