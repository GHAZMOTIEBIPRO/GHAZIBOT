---
name: kids-publish
description: "Safely prepare or execute official YouTube uploads only for explicitly approved child-directed videos."
disable-model-invocation: true
---

# kids-publish

## Security and approval
- Use official OAuth 2.0 and channel identity verification; never request passwords or reuse another tool's OAuth tokens. No secrets in logs or Git. Existing linked channel is @uinquegm (UCnI4Q7hmXLnR90Sap9dLCZw); verify it is still intended before changing channel or uploading.
- Default dry-run/private. Before uploading/publication, require explicit approval of exact final file hash, title, description, channel and privacy. Do not alter previous uploads, channel name or audience settings without separate consent.
- Require final hash matching QA, child-safety and rights PASS. For genuinely child-directed content set status.selfDeclaredMadeForKids=true; apply realistic synthetic content disclosure if required under current API/policy. Do not mislabel to obtain monetization.
- Verify current videos.insert docs and quota rules, use resumable upload, persistent idempotency keys and retry/backoff. A timeout is not evidence of failure; reconcile by upload session/video ID before retrying. No blind second uploads.
## Output
Draft payload and approval record; after authorized upload, verify actual video ID, processing status, privacy and made-for-kids setting through official API. Provide URL only after successful verification. If credentials absent, report blocked and give official setup path.
