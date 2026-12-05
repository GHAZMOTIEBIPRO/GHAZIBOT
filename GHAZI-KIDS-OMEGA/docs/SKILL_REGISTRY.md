# GHAZI KIDS Ω — Skill & Tool Registry
تاريخ التحقق من المصادر العامة: 2026-12-05. هذه قائمة ترشيحات نوعية وليست نتائج اختبارات تشغيل. لم تُثبّت المستودعات الخارجية أو تُدقّق أكوادها بالكامل. لا تنسخها عشوائيًا. راجع آخر commit والترخيص والمحتوى قبل التثبيت. P0 أولوية التقييم، P1 اختياري، P2 احتياطي.

الأوامر أدناه أمثلة من الوثائق أو طريقة اكتشاف؛ شغّلها بعد مراجعة الحزمة، داخل المشروع وباختيار المهارات المحددة، لا عالميًا ولا باستخدام --all أو -y تلقائيًا. أوامر npx تنفذ كودًا خارجيًا، لذا راجع إصدار الأداة وثبّته بإصدار موثوق قبل التشغيل. لا تفعل MCP أو hooks أو تسجيل الدخول تلقائيًا.

## 01. HeyGen HyperFrames — P0 / official
- المصدر: https://github.com/heygen-com/hyperframes
- المهارات: hyperframes, hyperframes-cli, hyperframes-registry, media-use
- طريقة الإضافة: `npx skills add heygen-com/hyperframes`
- الاستخدام والقيود: 2D/HTML/SVG animation and local MP4; Apache-2.0 engine; inspect media licenses. Select core only.

## 02. Remotion — P0 / official
- المصدر: https://github.com/remotion-dev/skills
- المهارات: remotion-best-practices and references
- طريقة الإضافة: `npx skills add remotion-dev/skills`
- الاستخدام والقيود: React video, timing, captions, preview/render. Verify company/commercial license eligibility; https://www.remotion.dev/docs/license/pricing

## 03. Anthropic examples — P0 / official
- المصدر: https://github.com/anthropics/skills
- المهارات: skill-creator, canvas-design, algorithmic-art, frontend-design, mcp-builder, webapp-testing
- طريقة الإضافة: `npx skills add anthropics/skills`
- الاستخدام والقيود: Install only needed skills; brand-guidelines applies Anthropic branding, not our identity.

## 04. Blender Animation Skills — P0 / community
- المصدر: https://github.com/aminghaseminia/blender-animation-skill
- المهارات: Select actual SKILL.md directories after inspection
- طريقة الإضافة: `Inspect README and copy approved skill directories into .claude/skills/`
- الاستخدام والقيود: 3D animation, Blender Python, Manim, FFmpeg; benchmark cartoon rigs and render quality.

## 05. YouTube Data Skills — P0 / community
- المصدر: https://github.com/nikhilbhansali/youtube-data-skills
- المهارات: youtube-topic-researcher, youtube-trending-scanner, youtube-competitor-analyzer, youtube-content-strategist, youtube-channel-insights
- طريقة الإضافة: `Inspect README; install selected actual skill directories`
- الاستخدام والقيود: Official API credentials and quota required. No comment mining/profile data of children; no automatic metadata changes.

## 06. n8n official skills — P0 / official
- المصدر: https://github.com/n8n-io/skills
- المهارات: using-n8n-skills-official and selected workflow skills
- طريقة الإضافة: `Follow current official README (plugin/MCP setup)`
- الاستخدام والقيود: Workflow scheduler/queue/orchestration; requires n8n instance; assess licensing, hosting and costs.

## 07. Superpowers — P0 / community
- المصدر: https://github.com/obra/superpowers
- المهارات: test-driven-development, systematic-debugging, verification-before-completion
- طريقة الإضافة: `Inspect README; install selected skills or reviewed plugin`
- الاستخدام والقيود: Software testing, debugging and delivery; do not enable external hooks without reviewing.

## 08. Video Agent Skills — P1 / community
- المصدر: https://github.com/Melvynx/video-agent-skills
- المهارات: short-editing and relevant script/publish skills
- طريقة الإضافة: `Follow current README; select applicable skills`
- الاستخدام والقيود: Local Node/Chrome/FFmpeg and captions. Some workflows assume recorded footage; adapt to animation. Optional third-party publishing is not required.

## 09. Vercel Agent Skills — P1 / official
- المصدر: https://github.com/vercel-labs/agent-skills
- المهارات: vercel-react-best-practices, web-design-guidelines (check current names)
- طريقة الإضافة: `npx skills add vercel-labs/agent-skills`
- الاستخدام والقيود: Dashboard UI, accessibility and performance; heavy renders belong on workers, not web request handlers.

## 10. ComfyUI Agent Skills — P1 / community
- المصدر: https://github.com/AlessandroFazenda/comfyui-agent-skills
- المهارات: Inspect actual skills and MCP
- طريقة الإضافة: `Follow README after dependency review`
- الاستخدام والقيود: Local workflow generation and execution; GPU/VRAM, node and model licensing must be tested.

## 11. Comfy Skills — P1 / official
- المصدر: https://github.com/Comfy-Org/comfy-skills
- المهارات: comfy-sdk, comfy-cloud
- طريقة الإضافة: `Follow official README; install SDK guidance only if needed`
- الاستخدام والقيود: Cloud workflows may cost money; leave paid generation and cloud credentials disabled.

## 12. ElevenLabs Skills — P1 / official
- المصدر: https://github.com/elevenlabs/skills
- المهارات: text-to-speech, speech-to-text, sound effects (check names)
- طريقة الإضافة: `npx skills add elevenlabs/skills`
- الاستخدام والقيود: Optional provider; no calls or paid signup without approval. Verify voice consent and commercial output rights.

## 13. YouTube Skills — P2 / community
- المصدر: https://github.com/getatelier/youtube-skills
- المهارات: claude-youtube; review README and canonical upstream
- طريقة الإضافة: `Inspect actual upstream and copy reviewed skill only`
- الاستخدام والقيود: Secondary SEO/strategy reference; README upstream mismatch must be resolved; avoid exploitative hooks/loops.

## 14. n8n community skills — P2 / community
- المصدر: https://github.com/czlonkowski/n8n-skills
- المهارات: Select complementary validation, workflow and error-handling skills
- طريقة الإضافة: `Inspect current installation guide; do not duplicate official pack`
- الاستخدام والقيود: Optional only if official n8n lacks capability; audit hooks and MCP server separately.

## 15. Blender film skills — P2 / community
- المصدر: https://github.com/mromidev/claude-blender-skills
- المهارات: blender-film and compatible examples
- طريقة الإضافة: `Review README, scripts and dependencies first`
- الاستخدام والقيود: Alternative cinematic workflows; validate relevance to cartoon rather than realistic film.

## 16. YouTube upload skill — P2 / community
- المصدر: https://github.com/social-media-skills/youtube-skill
- المهارات: YouTube SEO and upload; inspect actual skill names
- طريقة الإضافة: `Inspect README; install only if official API wrapper is inadequate`
- الاستخدام والقيود: Do not grant OAuth to unreviewed uploader; disable publishing paths until child safety and human approval.

## محركات التنفيذ (ليست مهارات جاهزة بذاتها)
- Blender + Python: 3D character rigs, animation and local renders.
- HyperFrames أو Remotion: 2D/HTML/React compositing. اختبر واحدًا أساسيًا أولًا؛ لا تبنِ ثلاثة خطوط إنتاج متنافسة دون مبرر.
- FFmpeg/ffprobe: compositing, muxing, encoding, audio measurements, metadata.
- ComfyUI: local image/video workflows only if hardware and model commercial rights allow.
- Piper / eSpeak NG: candidate offline TTS; verify Arabic voice availability, quality and per-voice license; no claim that a particular voice is free for commercial use before checking.
- whisper.cpp: local transcription and caption timing when useful; review Arabic output.
- YouTube Data API + Analytics API: official research/upload/measurement, independent OAuth in Claude environment.
- SQLite/PostgreSQL, scheduler, local worker, queue: persistent state and idempotent jobs. n8n optional for orchestration.

## مراجع رسمية
- Claude Code Skills: https://code.claude.com/docs/en/skills
- Context management: https://code.claude.com/docs/en/how-claude-code-works
- Remotion skills: https://www.remotion.dev/docs/agents/skills
- HyperFrames skills: https://github.com/heygen-com/hyperframes/blob/main/docs/guides/skills.mdx
- YouTube kids quality: https://support.google.com/youtube/answer/10774223
- Audience designation: https://support.google.com/youtube/answer/9528076
- Monetization: https://support.google.com/youtube/answer/1311392
- Shorts monetization: https://support.google.com/youtube/answer/12504220
- Video resource: https://developers.google.com/youtube/data/reference/rest/v3/videos
- Upload: https://developers.google.com/youtube/v3/docs/videos/insert
- Quota: https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits
- API changes: https://developers.google.com/youtube/data/revision_history
- Analytics: https://developers.google.com/youtube/analytics
- Blender Python: https://docs.blender.org/api/current/
- FFmpeg: https://ffmpeg.org/documentation.html
- ComfyUI: https://docs.comfy.org/
