#!/bin/bash
# Blender headless benchmark. Usage: bash scripts/blender_bench.sh <EEVEE|CYCLES> <seconds> <samples> <outdir>
cd "$(dirname "$0")/.."
ENGINE=$1; SECS=$2; SAMPLES=$3; OUT=$4
rm -rf "$OUT/frames"; mkdir -p "$OUT"
START=$(date +%s)
timeout 3000 blender -b --factory-startup -P engines/rendering/blender_scene.py -- "$OUT" "$ENGINE" "$SECS" "$SAMPLES" > "$OUT/blender.log" 2>&1
END=$(date +%s)
N=$(ls "$OUT/frames" 2>/dev/null | wc -l)
echo "engine=$ENGINE frames=$N wall=$((END-START))s"
grep -E "EGL|Error|error" "$OUT/blender.log" | head -3
if [ "$N" -gt 0 ]; then
  ffmpeg -v error -y -framerate 30 -i "$OUT/frames/f_%04d.png" -c:v libx264 -pix_fmt yuv420p -crf 20 "$OUT/test.mp4" && echo "mp4 ok"
fi
