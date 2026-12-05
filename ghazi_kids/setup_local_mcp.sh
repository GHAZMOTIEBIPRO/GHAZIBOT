#!/usr/bin/env bash
# GHAZI KIDS - install the free local MCP engines at pinned versions.
# Usage: bash ghazi_kids/setup_local_mcp.sh [TARGET_DIR]   (default: ~/.ghazi_kids)
# Installs nothing paid and stores no secrets. Install scripts are disabled for npm.
set -euo pipefail

KINOCUT_VERSION="2.2.0"                                   # PyPI, Apache-2.0
HYPERFRAMES_VERSION="0.10.15"                             # npm, Apache-2.0
GSAP_VERSION="3.15.0"                                     # GSAP standard no-charge license
YTS_REPO="https://github.com/mateogasme/youtube-studio-mcp.git"   # MIT
YTS_COMMIT="e464ef58ea8b721dacf2ad0d719ab3b2e2065994"

HERE="$(cd "$(dirname "$0")" && pwd)"
T="${1:-$HOME/.ghazi_kids}"
mkdir -p "$T"

# 1) Kinocut (video engine + MCP server) in its own venv.
python3 -m venv "$T/kvenv"
"$T/kvenv/bin/pip" install -q "kinocut==${KINOCUT_VERSION}"

# 2) HyperFrames CLI + core, found by Kinocut through PATH.
mkdir -p "$T/hf"
(cd "$T/hf" && [ -f package.json ] || npm init -y >/dev/null)
(cd "$T/hf" && npm install --no-fund --no-audit --ignore-scripts \
  "hyperframes@${HYPERFRAMES_VERSION}" "@hyperframes/core@${HYPERFRAMES_VERSION}" \
  "gsap@${GSAP_VERSION}" "@fontsource/noto-kufi-arabic@5")

# Local copies of the composition assets (no CDN at render time).
A="$HERE/compositions/kidstest/assets"
mkdir -p "$A"
cp "$T/hf/node_modules/gsap/dist/gsap.min.js" "$A/"
cp "$T/hf/node_modules/@fontsource/noto-kufi-arabic/files/noto-kufi-arabic-arabic-800-normal.woff2" "$A/"

# 3) YouTube Studio MCP from the pinned GitHub commit.
# Do NOT use `npx youtube-studio-mcp`: that npm name belongs to another publisher
# (repository adityaarsharma/youtube-mcp-server), not to this GitHub project.
if [ ! -d "$T/youtube-studio-mcp/.git" ]; then
  git clone -q "$YTS_REPO" "$T/youtube-studio-mcp"
fi
git -C "$T/youtube-studio-mcp" fetch -q --depth 1 origin "$YTS_COMMIT"
git -C "$T/youtube-studio-mcp" checkout -q --force "$YTS_COMMIT"

# Kids-classification fix: videos.update must write selfDeclaredMadeForKids
# (status.madeForKids is read-only in the YouTube Data API), and upload must
# not silently default to "not made for kids".
U="$T/youtube-studio-mcp/src/tools/videos/update-video-status.ts"
P="$T/youtube-studio-mcp/src/tools/videos/upload-video.ts"
sed -i 's/madeForKids: input.madeForKids ?? existing.madeForKids,/selfDeclaredMadeForKids: input.madeForKids ?? existing.selfDeclaredMadeForKids ?? existing.madeForKids,/' "$U"
sed -i 's/madeForKids: z.boolean().default(false),/madeForKids: z.boolean(),/' "$P"
grep -q "selfDeclaredMadeForKids: input.madeForKids ??" "$U"
grep -q "madeForKids: z.boolean()," "$P"

# Upstream package-lock.json is out of sync with package.json at this commit, so
# `npm ci` refuses; resolve fresh with install scripts off. The JS bundle builds;
# tsup's .d.ts step fails on TypeScript 6 deprecations, which does not affect dist/index.js.
(cd "$T/youtube-studio-mcp" && npm install --no-fund --no-audit --ignore-scripts --legacy-peer-deps)
(cd "$T/youtube-studio-mcp" && npm run build) || true
test -f "$T/youtube-studio-mcp/dist/index.js"

echo "OK  kinocut ${KINOCUT_VERSION}, hyperframes ${HYPERFRAMES_VERSION}, youtube-studio-mcp @ ${YTS_COMMIT:0:7} (patched)"
echo "Next: export GHAZI_KIDS_HOME=$T, then: claude mcp add-json from ghazi_kids/mcp.json"
