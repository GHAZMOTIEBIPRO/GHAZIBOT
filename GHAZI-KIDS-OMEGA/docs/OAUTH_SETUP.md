# YouTube connection — exact remaining steps (owner only)

Status 2026-12-05: **not connected**. The earlier vidIQ link (via ChatGPT) does not authorise this project.
Nothing below asks for a password in chat; Google's own consent screen handles sign-in.

## Decision first: which channel?
The existing channel UINQUE G,M (@uinquegm, UCnI4Q7hmXLnR90Sap9dLCZw) has general-audience content.
"Made for kids" is set per video, so it can host kids videos, but mixing audiences hurts recommendations and
reviewers. **Recommendation: a separate kids channel** (a new brand channel under the same Google account).
We will not change the existing channel's audience setting or delete anything without written approval.

## Steps (≈15 minutes, free)
1. https://console.cloud.google.com → create project `ghazi-kids` (no billing account needed).
2. APIs & Services → Library → enable **YouTube Data API v3** and **YouTube Analytics API**.
3. OAuth consent screen → External → app name "GHAZI KIDS Studio", your email, add yourself under **Test users**.
   Scopes are requested by the app: `youtube.upload`, `youtube.readonly`, `yt-analytics.readonly`
   (no full-control `youtube` / `force-ssl` scope; the code refuses those).
4. Credentials → Create credentials → OAuth client ID → **Desktop app** → Download JSON.
5. Save it on the machine that runs the studio (never in the repo, never in chat):
   `~/.config/ghazi-kids/client_secret.json` then `chmod 600` it.
6. Run `python studio.py auth` on that machine: a browser opens, choose the **kids channel**, accept.
   The refresh token is written to `~/.config/ghazi-kids/token.json` (0600); `save_token` refuses repo paths.
7. Test: approve one video privately, then `python studio.py upload <id> --dry-run`, then without `--dry-run`.
   The result (videoId, link, privacy, processing status, API response) is stored in `data/studio.db` → `uploads`.

## Limits you will meet (official, verify in the console)
- Unverified API projects: uploads are forced **private** until Google's API audit
  (https://support.google.com/youtube/contact/yt_api_form). Public publishing needs that audit; we do not work around it.
- Daily quota 10,000 units; check the `videos.insert` cost shown in the console's quota page.
- Every upload: `status.selfDeclaredMadeForKids=true`; altered/synthetic disclosure when the policy applies.
- Upload is refused by code unless: human approval recorded, all gates PASS, **ARABIC_VOICE_QA PASS and a
  human listening sign-off** (`python studio.py listen <id> pass --by <name>`).
