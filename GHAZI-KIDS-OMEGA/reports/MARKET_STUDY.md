# Market study

## Phase IV (2026-12-06) — research status: **BLOCKED** (no API key reached this environment)
- **Measured sample: 0 videos / 0 channels.** Nothing below is a market measurement. No views, rankings or
  "most watched" claims are made from memory or guesswork.
- Why: the YouTube Data API key was not added to this cloud environment (the secure request in Phase III was declined
  and is not repeated). youtube.com and developers.google.com do not resolve from this runner, so no lawful manual
  viewing or Trends reading was possible here either. vidIQ (10 credits, 5 per call) was not used: too few calls for a
  sample and it would be spending without approval.
- Ready to run the moment a key exists (one step in the owner page wizard → environment Network secret for
  `www.googleapis.com`, header `X-Goog-Api-Key`): `python studio.py market-sample`.
  - 5 segments (silent comedy, animal stories, early learning, vehicles, adventures) × Arabic (SA) and global (US)
    × 3 orders (popular `viewCount`, recent `date`, `relevance` so small channels appear) = 30 searches.
  - Estimated ≈ 3,100 quota units, inside the free 10,000/day. No billing.
  - Each row stores: query, order, date, video id, link, public views, duration, publish date, channel subscribers,
    and whether it is a small channel (< 100k).
  - Duplicates are removed: first query wins, and `query_hits` counts the repeats.
  - Every row is labelled **"unconfirmed candidate"**. `videoDuration=short` only means under 4 minutes; vertical
    format is not checked.
  - Views are public views, never "engaged views". No retention, search-volume or income figures.
  - Raw rows expire after 30 days (`purge_expired()`), a conservative reading of the API storage policy, which I could
    not open from here.
- Qualitative notes (age, plot, direction, colour, character size, audio clarity, rhythm, educational value) need lawful
  viewing of public videos. That is not possible from this runner and is **not done**. No competitor video or asset is
  downloaded.

### Why the four prototypes (reasoning, not measurement)
| Prototype | Segment | Why chosen | What we do not know |
|---|---|---|---|
| gk-004 silent cloud | silent comedy | no language barrier (Arabic + global), no voice risk, clear cause → effect | whether silent Shorts hold attention in our niche; retention of competitors |
| gk-005 bird | animal stories | calm kindness story, fits ages 4–6, gentle pacing | demand for Arabic animal stories vs songs |
| gk-007 carrots | early learning | science with a visible mechanism (seed → water → sun → time) | whether parents search for this topic in Arabic |
| gk-008 train | vehicles + counting | vehicles are a classic 4–6 interest; counting gives educational value | competition level in Arabic vehicle Shorts |
Market results, when they exist, can re-order topics but never override safety, originality or made-for-kids.

## Phase III (2026-12-05) — sample status, launch candidates, 14-day test
**Actual sample: 0 channels / 0 Shorts of the 30 / 150 targeted.** Reasons, in order:
1. No YouTube Data API key reached this environment: the secure key request (host www.googleapis.com, injected by
   the proxy, never in chat or git) was **declined** in this session; no `YOUTUBE_API_KEY` in env.
2. youtube.com is not reachable from this build environment, and scraping it would break YouTube's terms.
3. Articles and third-party trackers are not video samples (kept above as desk research only).

Ready to run the moment a key exists (≈1,000 quota units of the free 10,000/day, 0 SAR):
`python studio.py market-sample` → `data/research/phase3_sample_<date>.csv/.json` with link, id, publish date,
observation date, views, likes, comments, duration, channel, subscribers (if public), segment, market,
`views_per_day_hist_avg` (views ÷ age — a historical average, **not live velocity**) and `vs_channel_median`
(views ÷ median of the channel's 20 latest uploads; blank when < 5 uploads). No retention, search volume or
earnings are collected or estimated; nothing about viewers or children. Unit-tested on a fake API.

### 10 production opportunities (hypotheses; evidence = our production data + desk research above, NOT the sample)
| # | Opportunity | Evidence we actually have | Main risk | Cost / video |
|---|---|---|---|---|
| 1 | Silent visual comedy (no dialogue) | gk-004 passes every gate; no pronunciation risk; travels across markets | crowded; needs strong gags | ≈2 min CPU render, 0 SAR |
| 2 | Animal mini-stories in simple MSA | gk-005 passes; SILMA Arabic WER 0.067 on dev set | voice naturalness unproven by a human | ≈5 min CPU, 0 SAR |
| 3 | Counting/numbers 1–10 | gk-001 built; numbers are critical words in QA | «اثنان» shows the risk: every number must pass ASR + ear | ≈5 min CPU |
| 4 | "How does it grow" nature facts | gk-007 passes | fact accuracy (needs a fact check per video) | ≈4 min CPU |
| 5 | Teamwork / feelings stories | gk-003 passes | message can feel preachy | ≈5 min CPU |
| 6 | Space facts for 7–9 | gk-002 passes | older band, longer runtime (43 s) | ≈6 min CPU |
| 7 | Vehicles and sounds | gk-008 passes | sound design is simple today | ≈4 min CPU |
| 8 | Invention / problem-solving (Nuri) | gk-009 passes | plot clarity in < 30 s | ≈5 min CPU |
| 9 | Arabic letters (one letter per Short) | text pipeline + lexicon exist | letter names need perfect vocalisation; untested | ≈4 min CPU |
| 10 | English versions of silent/visual stories | SILMA is bilingual; test pending | English voice not yet measured | ≈4 min CPU |

### 3 launch candidates (from the 9, not all of them)
| Candidate | Why | Gate state now |
|---|---|---|
| **gk-004 silent rain cloud** (silent comedy) | no speech → no pronunciation risk; universal | all automatic gates PASS; needs your viewing + approval |
| **gk-005 Tota little bird** (animal story) | warm character story, 28 s, voice gate PASS | needs your listening + approval |
| **gk-007 how carrots grow** (early learning) | short (21.5 s), one clear fact, voice gate PASS | needs your listening + approval |
gk-001 (numbers) is held back until «اثنان» is fixed and heard by you.

### 14-day staged test (starts only after channel + OAuth + your approval of each file)
| Day | Action | Read at 24 h / 72 h / 7 d |
|---|---|---|
| 1 | gk-004 private upload → verify id, processing, made-for-kids → your check → public (if policy approved) | views, engaged views, viewed-vs-swiped-away %, avg view duration, likes (Studio/Analytics API: ACTUAL) |
| 4 | gk-005 same flow | same metrics; compare with gk-004 at equal age |
| 7 | gk-007 same flow | same |
| 8–13 | no new uploads unless one candidate shows clearly better 72 h numbers; fix what reviews show | 7-day reads for all three |
| 14 | decision: keep/stop each segment, choose next 3 from data | report with raw numbers, no projections |
Rules: ≤ 1 video/day (worker cap), no paid promotion, no fake views/engagement, no earnings promises.

## Phase II update (2026-12-05) — public secondary sources only
Actual sample: **0 videos measured by us** (no YouTube Data API key yet; youtube.com is not scraped).
What follows is desk research; numbers are third-party claims, labelled with their source and not used for scoring.

| Evidence | Value as reported | Source (accessed 2026-12-05) | Reliability |
|---|---|---|---|
| Shorts revenue needs YPP + accepted Shorts Monetization Module | rule | support.google.com/youtube/answer/12504220 | official |
| Inauthentic content: generic/repetitive, templated mass production not monetisable; channel-level enforcement | clarification 2026-07-16 | tubefilter.com 2026-07-13; techcrunch.com 2026-07-20 | press on official update |
| YouTube removed hyper-realistic AI kids videos, suspended 5 channels from YPP | March 2026 | thestar.com.my 2026-03-11 | press |
| Kids & Teens Shorts monetized-playback rate 45.7% vs 12.1% long-form | 274-channel sample | air.io (AIR Media-Tech) | vendor dataset, unverified |
| New-channel YPP threshold rising Feb 2027 (8,000 h or 20M Shorts views) | claim | air.io (Oct 2026) | unverified — check YouTube Help before planning |
| Kids CPM range | $1–7 | vidiq.com blog | vendor estimate |
| Arabic kids channels: Arabic Fairy Tales ~5.5M subs (+30K/30d); Moonbug Kids Arabic +4K subs, 3.54M views/30d | snapshots | vidiq.com stats pages | third-party tracker, dates vary |

Implications (hypotheses, to test on our own channel):
1. Quality and originality are the only defensible path: the July 2026 policy targets templated AI kids content
   at channel level, so every video needs a distinct story; our duplicate gate stays mandatory.
2. Arabic MSA kids Shorts with clear, correct pronunciation are a gap versus dubbed global brands; silent visual
   comedy travels across markets and has no pronunciation risk — both are in the 6 experiments.
3. Revenue will be small early (kids CPMs, no personalised ads, YPP thresholds); costs must stay at 0 SAR + local CPU.
Gaps: no view-velocity, no competitor list, no retention (never public). Next step: run
`python studio.py research` once the owner adds a YouTube Data API key (free quota).

# Market study — cycle 1

## Sample size (stated honestly)
| Source | Channels | Videos | Why |
|---|---|---|---|
| YouTube Data API scan | **0** | **0** | No API key in this environment. The scanner (`engines/research/youtube_scan.py`) is built and tested: 13 markets (SA, AE, EG, US, GB, CA, DE, FR, IN, JP, KR, BR, ID), Shorts only, last 90 days, safeSearch strict. One run ≈ 1,300–1,500 quota units of the free 10,000/day. |
| youtube.com pages | 0 | 0 | Host blocked from this runner; scraping is also against YouTube's terms. |
| vidIQ | 0 | 0 | The earlier vidIQ link was made through ChatGPT; Claude has no access to it. |

No competitor numbers appear anywhere in this project until a scan runs. The scan stores public statistics
only (views, subscribers, dates, made-for-kids flag); retention and revenue of other channels are not public
and are never estimated.

## Policy findings that shape the strategy (desk research, December 2026)
- **Inauthentic / repetitive content is not monetisable.** YouTube renamed "repetitious" to "inauthentic content"
  in 2025 and clarified it again in July 2026: near-identical videos made from templates (AI, CGI or otherwise)
  are ineligible; using AI tools is not by itself disqualifying. The rule applies to Shorts and YouTube Kids.
  → our duplicate gate blocks re-used stories; characters may repeat, stories must not.
- **Made for kids**: personalised ads, comments and some features are off; the declaration is mandatory and
  is set to `true` on every upload (`selfDeclaredMadeForKids`).
- **API uploads from unverified projects are private-only** until Google's audit is passed.
- `videos.insert` quota cost is documented inconsistently (1 / 100 / 1,600 units); check the Cloud Console.

## Content plan (hypotheses to test, not results)
Initial portfolio from the 20 areas in the spec, scored with ESTIMATE signals in `data/idea_bank.json`
(`python studio.py rank`). The first three productions cover three different areas and both age bands:
numbers (4–6), space science (7–9), social-emotional teamwork (4–6). Next tests: Arabic letters, colours/shapes,
silent visual stories (language-independent, cheaper to localise).

Metrics to judge them (from our own channel once live): engaged views, viewed-vs-swiped-away, average view
duration, % viewed, subscribers gained — all labelled ACTUAL.

## Sources
- https://support.google.com/youtube/answer/1311392 (YPP policies, inauthentic content)
- https://www.tubefilter.com/2026/07/13/youtube-inauthentic-content-monetization-policy-update/
- https://techcrunch.com/2026/07/20/youtube-clarifies-policies-around-ai-slop-and-upsetting-videos/
- https://developers.google.com/youtube/v3/docs/videos/insert
- https://developers.google.com/youtube/v3/determine_quota_cost
- https://support.google.com/youtube/answer/9528076 (made for kids)
