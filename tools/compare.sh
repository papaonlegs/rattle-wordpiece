#!/bin/bash
# The author's own helper, not part of the library. Installs the reference tokenizer into a new folder, runs
# tools/compare.py and tools/ages.py, and times the reading of the published vocabulary three more times.
# For a throwaway Linux machine: it installs packages (with sudo and apt-get if Python has no venv) and downloads
# the model's tokenizer.json and vocabularies from huggingface.co, and a table from unicode.org, into a temporary
# folder that it leaves there.
# It needs python3, the network, and out/cases, which build.sh makes. From the repository's folder:
#   ./build.sh && bash tools/compare.sh
set -eo pipefail
grep -m1 "model name" /proc/cpuinfo; nproc
work=$(mktemp -d)
python3 -m venv "$work/venv" >/dev/null 2>&1 || { sudo apt-get update -qq >/dev/null 2>&1; sudo apt-get install -y -qq python3-venv >/dev/null 2>&1; python3 -m venv "$work/venv"; }
"$work/venv/bin/pip" -q install tokenizers==1.0.1 huggingface_hub 2>&1 | tail -2
chmod +x out/cases
mkdir "$work/files"
HF_HUB_DISABLE_TELEMETRY=1 HF_HUB_DISABLE_PROGRESS_BARS=1 "$work/venv/bin/python" -I tools/compare.py out/cases "$work/files" 2>&1 | grep -v "Warning\|warn"
"$work/venv/bin/python" -I tools/ages.py out/cases "$work/files"
echo "== reading the published vocabulary, three more runs"
for _ in 1 2 3; do for way in flat tree sorted; do out/cases load "$work/files/vocab.txt" $way; done; done
