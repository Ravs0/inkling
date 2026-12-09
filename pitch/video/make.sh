#!/usr/bin/env bash
# Regenerates the demo from the live web editor: records it, encodes the MP4, writes stills/ and timeline.json.
# Usage: pitch/video/make.sh      (about 2 minutes; needs node with playwright + its Chromium, and ffmpeg)
# INKLING_EDITOR=file:///path/to/web/index.html overrides which editor is recorded.
set -euo pipefail
cd "$(dirname "$0")"
node record.js > /dev/null
ffmpeg -y -loglevel error -framerate 30 -i .frames/%06d.jpg -vf "format=yuv420p" \
  -c:v libx264 -preset slow -crf 18 -profile:v high -tune stillimage -movflags +faststart -an inkling-demo.mp4
rm -rf ./.frames
ffprobe -v error -show_entries format=duration,size -of default=nw=1 inkling-demo.mp4
