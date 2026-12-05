#!/bin/bash
# Shallow-clone candidate skill repos into an isolated vendor-review dir and print commit + licence.
# Nothing is executed from the clones. Usage: bash scripts/skills_supply_chain.sh <dest-dir>
DEST=${1:?dest dir}
mkdir -p "$DEST"
REPOS="heygen-com/hyperframes remotion-dev/skills anthropics/skills aminghaseminia/blender-animation-skill
nikhilbhansali/youtube-data-skills n8n-io/skills obra/superpowers Melvynx/video-agent-skills vercel-labs/agent-skills
AlessandroFazenda/comfyui-agent-skills Comfy-Org/comfy-skills elevenlabs/skills getatelier/youtube-skills
czlonkowski/n8n-skills mromidev/claude-blender-skills social-media-skills/youtube-skill"
for r in $REPOS; do
  d="$DEST/${r//\//__}"
  if [ ! -d "$d" ]; then
    git clone -q --depth 1 "https://github.com/$r" "$d" 2>/dev/null || { echo "$r|UNREACHABLE|-|-|-"; continue; }
  fi
  sha=$(git -C "$d" rev-parse HEAD)
  date=$(git -C "$d" log -1 --format=%cs)
  lic=$(ls "$d" | grep -iE '^(licen[cs]e|copying)' | head -1)
  lictype=$( [ -n "$lic" ] && head -3 "$d/$lic" | tr '\n' ' ' | cut -c1-60 || echo NONE)
  skills=$(find "$d" -name SKILL.md -not -path '*/node_modules/*' | wc -l)
  echo "$r|$sha|$date|$lictype|skills=$skills"
done
