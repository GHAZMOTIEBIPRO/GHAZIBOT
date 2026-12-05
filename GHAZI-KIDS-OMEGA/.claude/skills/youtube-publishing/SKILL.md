---
name: youtube-publishing
description: Authorising the channel, uploading, verifying, scheduling. Covers: secure-oauth, automated-publishing.
---

# youtube-publishing

## When to use
Authorising the channel, uploading, verifying, scheduling.

## Tools
engines/publishing/{oauth,youtube,approvals,notify}.py, google-api-python-client

## Steps
1. Owner creates a Google Cloud project, enables YouTube Data API v3 + Analytics API, makes a Desktop OAuth client, saves JSON to ~/.config/ghazi-kids/client_secret.json.
2. Owner runs `python studio.py auth` on their computer (browser consent; scopes: youtube.upload, youtube.readonly, yt-analytics.readonly).
3. Human approval: `python studio.py approve <id> approve_private --by <name>`.
4. `python studio.py upload <id>`: resumable 8 MB chunks, retries 5xx with backoff, idempotency lock on content hash, crash check against latest uploads, verify via videos.list.
5. Unverified API projects can only upload private videos until Google's API audit passes.

## Inputs / outputs
In: approved video. Out: youtube_id, URL, privacy, publishedAt, verified flag.

## Success criteria
Upload recorded only after videos.list confirms; never two uploads of one file.

## Failure cases
401/403 → stop and report; quota → retry next day; token too broad → refused.

## Tests
test_12_* to test_17_*

## Free alternatives
YouTube Data API (quota-based, no charge).

## References
- https://developers.google.com/youtube/v3/docs/videos/insert
- https://developers.google.com/youtube/v3/guides/uploading_a_video
- https://developers.google.com/identity/protocols/oauth2/native-app

## Safety controls
Token file 0600 outside git; least-privilege scopes; never ask for passwords.
