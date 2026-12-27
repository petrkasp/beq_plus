#!/usr/bin/env bash
# One arm of the strong-model comparison through an OpenAI-compatible API, then its BEq+ score.
#   STRATEGY=resample SEED=0 experiments/strong/run_loop.sh        # also gives the one-sample result (budget 1)
#   STRATEGY=repair   SEED=0 experiments/strong/run_loop.sh        # same first samples, from the stored answers
# Run resample first. Interrupted? Run the same command again: answers, checks and scores are kept.
# BENCH=fate runs all 309 FATE problems (220 of them are reported: pnv_data.fate_clean) instead of ProofNet-Verified.
# GENERATE=0 to only score. LIMIT=20 for a smoke test (in its own OUT_DIR); SCORE=0 to only generate.
set -euo pipefail
cd "$(dirname "$0")/../.."
MODEL="${MODEL:-gpt-oss-120b}"
STRATEGY="${STRATEGY:?resample or repair}"
SEED="${SEED:-0}"
N="${N:-8}"
WORKERS="${WORKERS:-3}"
CONCURRENCY="${CONCURRENCY:-4}"          # the e-INFRA API answers 429 above 4 parallel requests per account
BASE_URL="${BASE_URL:-https://llm.ai.e-infra.cz/v1}"
LEAN_PROJECT="${LEAN_PROJECT:-$HOME/lean428}"
BENCH="${BENCH:-pnv}"
OUT_DIR="${OUT_DIR:-results/strong}/$BENCH"
PYTHON="${PYTHON:-python}"
case "$BENCH" in
  # --model-opens: most FATE headers open nothing, so the model's own `open` lines count (experiments/fate/README.md)
  pnv) opens=(); data=(--dataset data/proofnet_verified/proofnet-verified-4.28.jsonl) ;;
  fate) opens=(--model-opens); data=(--dataset data/fate/fate-4.28.jsonl) ;;
  *) echo "BENCH is pnv or fate"; exit 1 ;;
esac
mkdir -p "$OUT_DIR/generated" "$OUT_DIR/scored"
name="$MODEL+${STRATEGY}_s$SEED"

if [ "${GENERATE:-1}" != 0 ]; then
"$PYTHON" -m experiments.e3.loop --backend openai --model "$MODEL" --served-model-name "${SERVED_MODEL:-$MODEL}" \
  --base-url "$BASE_URL" --concurrency "$CONCURRENCY" --stream --api-retries 8 \
  "${data[@]}" "${opens[@]}" --strategy "$STRATEGY" --seed "$SEED" --n "$N" --max-turns "${MAX_TURNS:-4}" ${LIMIT:+--limit "$LIMIT"} \
  --gen-cache "$OUT_DIR/generated/${MODEL}_s$SEED.cache.jsonl" --out "$OUT_DIR/generated/$name.jsonl" \
  --workers "$WORKERS" --lean-project "$LEAN_PROJECT"
fi

if [ "${SCORE:-1}" != 0 ]; then
  "$PYTHON" score.py --universe-retry "${opens[@]}" --predictions "$OUT_DIR/generated/$name.jsonl" --out "$OUT_DIR/scored/$name.jsonl" \
    --workers "$WORKERS" --lean-project "$LEAN_PROJECT" \
    --reuse "$OUT_DIR/scored"   # a statement that was already scored keeps its verdict
fi
