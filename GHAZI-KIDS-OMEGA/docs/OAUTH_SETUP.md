# YouTube connection — exact remaining steps (owner only)

Status 2026-12-05: **not connected**. The earlier vidIQ authorisation (via ChatGPT) is vidIQ's, not this project's.
Nothing below asks for a password or token in chat; Google's own consent screen handles sign-in.
Nothing is uploaded until you have watched the exact file (review page) and approved it; approval is bound to the
file's sha256, so a re-render voids it.

## A. Create the separate kids channel (you, ≈3 min)
1. Sign in at https://www.youtube.com with the Google account you want to own it → avatar → **Settings** →
   **Add or manage your channel(s)** → **Create a channel** (a brand channel; @uinquegm stays untouched).
2. Name/handle: your choice (suggestion in `reports/MARKET_STUDY.md`). Leave audience as "set per video".
3. YouTube Studio → Settings → Channel → **Advanced settings** → copy the **Channel ID** (starts with `UC`).
4. Put it in `configs/youtube_channel.json` → `expected_channel_id` (or send it to me; an ID is not a secret).
   Upload code refuses when the authorised account's channel list does not contain this exact ID.

## B. Google Cloud project and OAuth client (you, ≈10 min, free, no billing)
1. https://console.cloud.google.com/projectcreate → project `ghazi-kids`.
2. https://console.cloud.google.com/apis/library → enable **YouTube Data API v3** and **YouTube Analytics API**.
3. https://console.cloud.google.com/auth/overview (OAuth consent / "Google Auth Platform") → External →
   app name "GHAZI KIDS Studio", your email → **Audience → Test users**: add your Google account.
   Scopes are requested by the app: `youtube.upload`, `youtube.readonly`, `yt-analytics.readonly`
   (no full-control `youtube` / `force-ssl`; the code refuses them).
4. https://console.cloud.google.com/apis/credentials → Create credentials → OAuth client ID → **Desktop app** →
   download the JSON.
5. Save it on the machine that runs the studio, **outside git**: `~/.config/ghazi-kids/client_secret.json`,
   `chmod 600`. (`.gitignore` blocks `client_secret*.json`; the commit hook blocks staging secrets.)
6. `python studio.py auth` on that machine: browser opens → pick the **kids channel** (brand account) → accept.
   Refresh token → `~/.config/ghazi-kids/token.json` (0600). **An External app in "Testing" status gets refresh
   tokens that expire after 7 days**, so uploads would stop every week. Choice for this single-owner app: set the consent
   screen to **In production** (unverified: Google shows an "unverified app" warning once, for your own account only).
   Keep the scopes above; adding broader scopes would need Google verification. Monitoring: `python scripts/ops.py health`
   reports `oauth` (token present / refreshed / error); on `invalid_grant` uploads stop (production continues) and
   the action is to re-run `auth`. Not verified from this runner: developers.google.com does not resolve here, so read
   the current wording at developers.google.com/identity/protocols/oauth2 before you choose.

## C. First upload (only after you approve one specific file)
- `python studio.py listen <id> pass --by <your name>` and `python studio.py approve <id> approve_private --by <your name>`
  (both record the MP4 sha256).
- `python studio.py upload <id> --dry-run` → shows body and the expected channel ID.
- `python studio.py upload <id>` → `privacyStatus=private` (explicit), `selfDeclaredMadeForKids=true`,
  `containsSyntheticMedia=false` (animated, clearly non-realistic characters; revisit if a realistic voice/person is used).
- Then verified by `videos.list`: id, `uploadStatus`, `processingStatus`, `privacyStatus`, `madeForKids`, and duplicate
  check by content hash + title in the uploads playlist. Stored in `data/studio.db → uploads`.
- Public: needs `approve_public` + mode `APPROVED_PUBLICATION` + a written publishing policy. Not before.

## Limits (to re-check in the console; not verified from this environment)
- The spec cites a YouTube Data API revision of **2 Nov 2026** lifting the rule that forced unaudited projects'
  uploads to private. `developers.google.com` does not resolve from this build environment, so **I could not read
  the revision history myself**; treat the audit/quota rules shown in your console as authoritative. Either way the
  first upload is private by design.
- Daily quota (default 10,000 units); `videos.insert` cost is shown on the quota page.
- Made-for-kids rules: https://support.google.com/youtube/answer/9528076 ; uploading guide:
  https://developers.google.com/youtube/data/guides/uploading_a_video
