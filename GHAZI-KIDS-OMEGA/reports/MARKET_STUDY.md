# Market study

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
