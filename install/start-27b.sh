#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# SparkQwen's single-Spark variant: Qwen3.8-27B on this one DGX Spark, served
# by Atlas on 127.0.0.1:8893. Run through ./start.sh --model qwen3.8-27b or
# --model daisyrose-27b (or SPARKQWEN_MODEL in .env); no worker, no fabric.
#
#   up (default)      prepare whatever is missing, then serve and smoke-test
#   build | download  run one preparation step
#   clock-cap         cap the GPU clock on this Spark (sudo; once per Spark)
#   stop | status | logs
#
# Settings (environment or .env): MODEL_ROOT (default ~/models/sparkqwen),
# CHECKPOINT (qwen or daisyrose; ./start.sh sets it from --model),
# PROFILE (27b, the default; 27b-max; 27b-saver; or a JSON file of your own),
# DRAFTER (the profile's: dflash2, or both for 27b-max; dspine; both: DFlash2
# and DSpine, each request on whichever its recent rounds favour),
# GPU_MEMORY_UTILIZATION (0.40-0.95), DISPLAY_CARVEOUT (0 or 1),
# PREFIX_CACHE_DIR / PREFIX_CACHE_GB (16-100), IMAGE, PULL=0 (always build),
# TOOL_GUARD* (on|off|stream) as for the pair.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
# shellcheck source=install/common.sh
. install/common.sh
export SPARKQWEN_MODEL=27b
MODEL_ROOT=${MODEL_ROOT:-$HOME/models/sparkqwen}
PROFILE=${PROFILE:-27b}
NAME=atlas-sparkqwen-27b
API=http://127.0.0.1:8893
CHECKPOINT=${CHECKPOINT:-qwen}
[[ $CHECKPOINT =~ ^(qwen|daisyrose)$ ]] || { echo 'CHECKPOINT must be qwen or daisyrose' >&2; exit 2; }
# Each checkpoint's pin may name an overlay of NVFP4 GDN and attention
# projections quantized from its own BF16 release; "-" when it has none.
read -r CHECKPOINT_REPO CHECKPOINT_REVISION SERVED DRAFT_REPO DRAFT_REVISION OVERLAY_SECTION OVERLAY_REPO OVERLAY_REVISION OVERLAY_FILES OVERLAY_PREFIX DSPINE_REPO DSPINE_REVISION DSPINE_FILES < <(python3 -c 'import json,sys
m = json.load(open(sys.argv[1])); q = sys.argv[2] == "qwen"; t = m if q else m[sys.argv[2]]; o = t.get("overlay"); d = m["dspine"]
ov = [("overlay" if q else sys.argv[2] + ".overlay"), o["repository"], o["revision"], ",".join(o["files"]), o.get("prefix", "tandem")] if o else ["-"] * 5
print(t["repository"], t["revision"], t["served_model_name"], m["draft"]["repository"], m["draft"]["revision"], *ov, d["repository"], d["revision"], ",".join(d["files"]))' install/checkpoint-27b.json "$CHECKPOINT")
IMAGE=${IMAGE:-$(install/build.sh --tag)}
mkdir -p "$MODEL_ROOT"; MODEL_ROOT=$(realpath "$MODEL_ROOT")
checkpoint=$MODEL_ROOT/${CHECKPOINT_REPO/\//--}
draft=$MODEL_ROOT/${DRAFT_REPO/\//--}
dspine=$MODEL_ROOT/${DSPINE_REPO/\//--}
profile_file=$PROFILE; [[ -f $profile_file ]] || profile_file=install/profiles/$PROFILE.json
[[ -f $profile_file ]] || { echo "PROFILE: no $profile_file" >&2; exit 2; }
DRAFTER=${DRAFTER:-$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("drafter", "dflash2"))' "$profile_file")}
DRAFTER=${DRAFTER:-dflash2}
[[ $DRAFTER =~ ^(dflash2|dspine|both)$ ]] || { echo 'DRAFTER must be dflash2, dspine or both' >&2; exit 2; }
# The served weights: the checkpoint's files linked with its overlay's GDN and
# attention projections re-keyed in (install/tandem_overlay.py), next to
# $checkpoint; the checkpoint as published when its pin names no overlay.
# TandemLLM's projections are quantized from base Qwen, so they never go over
# DaisyRose.
overlay='' model=$checkpoint
if [[ $OVERLAY_REPO != - ]]; then
  weights=$MODEL_ROOT/${OVERLAY_REPO/\//--}
  overlay=$checkpoint+$OVERLAY_PREFIX-gdn-attn
  model=$overlay
fi
[[ -z ${GPU_MEMORY_UTILIZATION:-} || $GPU_MEMORY_UTILIZATION =~ ^0\.([4-8][0-9]|9[0-5])$ ]] ||
  { echo 'GPU_MEMORY_UTILIZATION must be 0.40 to 0.95' >&2; exit 2; }

build() {
  say "image $IMAGE"
  docker image inspect "$IMAGE" >/dev/null 2>&1 && return
  if [[ ${PULL:-1} != 1 ]] || ! docker pull "$IMAGE"; then
    say "building $IMAGE from source (a cold build takes 30-60 minutes)"
    IMAGE=$(install/build.sh)
  fi
}

fetch() {  # REPO REVISION DIR [FILE...]
  [[ $(cat "$3/.sparkqwen-revision" 2>/dev/null) == "$2" ]] && return
  say "download $1 @ $2${4:+ (${*:4})}"
  hf_download "$@"
  echo "$2" > "$3/.sparkqwen-revision"
}

download() {
  fetch "$CHECKPOINT_REPO" "$CHECKPOINT_REVISION" "$checkpoint"
  fetch "$DRAFT_REPO" "$DRAFT_REVISION" "$draft"
  if [[ $DRAFTER != dflash2 ]]; then
    local dspine_files; IFS=, read -r -a dspine_files <<< "$DSPINE_FILES"
    if [[ $(cat "$dspine/.sparkqwen-revision" 2>/dev/null) != "$DSPINE_REVISION" ]]; then
      say "download $DSPINE_REPO @ $DSPINE_REVISION (sha256 checked)"
      hf_download "$DSPINE_REPO" "$DSPINE_REVISION" "$dspine" "${dspine_files[@]}"
      python3 install/check_files.py install/checkpoint-27b.json dspine "$dspine"
      echo "$DSPINE_REVISION" > "$dspine/.sparkqwen-revision"
    fi
  fi
  [[ -n $overlay ]] || return 0
  local files; IFS=, read -r -a files <<< "$OVERLAY_FILES"
  fetch "$OVERLAY_REPO" "$OVERLAY_REVISION" "$weights" "${files[@]}"
  if [[ $(cat "$overlay/.sparkqwen-overlay" 2>/dev/null) != "$OVERLAY_REVISION" ]]; then
    say "overlay: $OVERLAY_REPO GDN + attention into $CHECKPOINT_REPO (sha256 checked)"
    rm -rf "$overlay"
    python3 install/tandem_overlay.py install/checkpoint-27b.json "$checkpoint" "$weights" "$overlay" "$OVERLAY_SECTION"
  fi
}

stop() { docker rm -f "$NAME" >/dev/null 2>&1 || true; }

clock_cap() {
  local max=${GPU_CLOCK_MAX_MHZ:-2200}
  [[ $max =~ ^[0-9]+$ ]] || { echo "GPU_CLOCK_MAX_MHZ must be a number of MHz" >&2; exit 2; }
  say "GPU clock cap 300,$max MHz here (sudo)"
  sudo bash gpu-clock-cap.sh "$max"
}

serve() {
  local profile_mount=() profile=$PROFILE dspine_mount=() overlay_mount=() pc_args=() with=
  local lock_dir=/run/lock/sparkglm pc_dir=${PREFIX_CACHE_DIR:-} pc_gb=${PREFIX_CACHE_GB:-} free_kb
  [[ -z ${DISPLAY_CARVEOUT:-} || $DISPLAY_CARVEOUT == 0 || $DISPLAY_CARVEOUT == 1 ]] ||
    { echo 'DISPLAY_CARVEOUT must be 0 or 1' >&2; exit 2; }
  if [[ -n $pc_dir || -n $pc_gb ]]; then
    pc_gb=${pc_gb:-48}
    [[ $pc_dir == /* && $pc_dir != *,* ]] || { echo "PREFIX_CACHE_DIR must be an absolute path without commas" >&2; exit 2; }
    [[ $pc_gb =~ ^[1-9][0-9]{1,2}$ ]] && (( pc_gb >= 16 && pc_gb <= 100 )) ||
      { echo "PREFIX_CACHE_GB must be a whole number from 16 to 100" >&2; exit 2; }
    mkdir -p "$pc_dir/single/kv" "$pc_dir/single/ssm"
    pc_dir=$(realpath "$pc_dir")
    case $(stat -f -c %T "$pc_dir" 2>/dev/null) in
      tmpfs | ramfs | overlayfs) echo "PREFIX_CACHE_DIR $pc_dir is not on a disk" >&2; exit 2 ;;
    esac
    free_kb=$(df -Pk "$pc_dir" | awk 'NR == 2 {print $4}')
    (( free_kb >= pc_gb * 1048576 )) ||
      { echo "PREFIX_CACHE_DIR $pc_dir has $((free_kb / 1048576)) GiB free; PREFIX_CACHE_GB needs $pc_gb" >&2; exit 2; }
    pc_args=(--mount "type=bind,src=$pc_dir,dst=/prefix-cache" -e SPARKQWEN_PREFIX_CACHE_GB="$pc_gb")
  fi
  [[ $DRAFTER == dflash2 ]] || dspine_mount=(--mount "type=bind,src=$dspine,dst=$dspine,readonly")
  if [[ -n $overlay ]]; then
    overlay_mount=(--mount "type=bind,src=$overlay,dst=$overlay,readonly")
    with=" with $OVERLAY_REPO's GDN and attention"
  fi
  if [[ -f $profile ]]; then
    profile_mount=(--mount "type=bind,src=$(realpath "$profile"),dst=/opt/atlas/profiles/custom.json,readonly")
    profile=custom
  fi
  mkdir -p "$HOME/.cache/atlas-cuda"
  stop
  say "serving $CHECKPOINT_REPO$with on this Spark (profile $PROFILE, drafter $DRAFTER)"
  # GB10 memory is shared with the host, and a host that runs out of it hangs
  # instead of killing a process: the container is capped at 114 GiB.
  docker run -d --name "$NAME" --restart no --network host --ipc host \
    --shm-size 16g --memory 114g --gpus all --security-opt no-new-privileges=true --stop-timeout 60 \
    --volume "$lock_dir:$lock_dir" \
    --mount "type=bind,src=$checkpoint,dst=$checkpoint,readonly" \
    ${overlay_mount[@]+"${overlay_mount[@]}"} --mount "type=bind,src=$draft,dst=$draft,readonly" \
    --mount "type=bind,src=$HOME/.cache/atlas-cuda,dst=/atlas-cuda-cache" ${profile_mount[@]+"${profile_mount[@]}"} \
    ${dspine_mount[@]+"${dspine_mount[@]}"} ${pc_args[@]+"${pc_args[@]}"} \
    -e SPARKQWEN_DRAFTER="$DRAFTER" -e DSPINE_PATH="$dspine" \
    -e MODEL_PATH="$model" -e DRAFT_PATH="$draft" -e SPARKQWEN_PROFILE="$profile" -e SERVED_MODEL_NAME="$SERVED" \
    -e SPARKQWEN_TOOL_GUARD="${TOOL_GUARD:-on}" -e SPARKQWEN_TOOL_GUARD_MAX_BYTES="${TOOL_GUARD_MAX_BYTES:-1048576}" \
    -e SPARKQWEN_TOOL_GUARD_ALLOW_HOSTS="${TOOL_GUARD_ALLOW_HOSTS:-}" -e SPARKQWEN_TOOL_GUARD_DENY_HOSTS="${TOOL_GUARD_DENY_HOSTS:-}" \
    ${GPU_MEMORY_UTILIZATION:+-e SPARKQWEN_GPU_MEMORY_UTILIZATION="$GPU_MEMORY_UTILIZATION"} \
    ${DISPLAY_CARVEOUT:+-e SPARKQWEN_DISPLAY_CARVEOUT="$DISPLAY_CARVEOUT"} \
    -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    -e CUDA_CACHE_PATH=/atlas-cuda-cache -e CUDA_CACHE_MAXSIZE=4294967296 \
    "$IMAGE" >/dev/null
  say "loading (about a minute; the first start also compiles CUDA kernels)"
  for ((i = 0; i < 90; i++)); do
    if curl -sf "$API/health" >/dev/null; then
      curl -fsS --max-time 300 "$API/v1/chat/completions" -H 'Content-Type: application/json' -d '{"model": "'"$SERVED"'",
        "max_tokens": 1024, "temperature": 0, "top_p": 1, "reasoning_effort": "low",
        "messages": [{"role": "user", "content": "What is 17*23? Answer with the number."}]}' |
        python3 -c 'import json,sys
try:
    choice = json.load(sys.stdin)["choices"][0]
    text = (choice.get("message", {}).get("content") or "").strip()
    finish = choice.get("finish_reason")
except (ValueError, KeyError, IndexError, AttributeError, TypeError) as error:
    sys.exit(f"smoke failed: invalid completion response ({error})")
if text != "391" or finish != "stop":
    sys.exit(f"smoke failed: expected 391 with normal stop; got {text!r}, finish_reason={finish!r}")
print("smoke: 17*23 =", text)'
      say "ready: $API/v1 model $SERVED"
      return
    fi
    [[ $(docker inspect -f '{{.State.Status}}' "$NAME" 2>/dev/null) == running ]] ||
      { docker logs --tail 40 "$NAME"; echo 'the server stopped' >&2; exit 1; }
    sleep 10
  done
  echo "not ready after 15 minutes; see ./start.sh --model ${SERVED%-atlas} logs" >&2; exit 1
}

case ${1:-up} in
  up) build; download; serve ;;
  build | download | stop | serve) "$1" ;;
  clock-cap) clock_cap ;;
  status)
    echo "image  $IMAGE"
    echo "checkpoint $CHECKPOINT_REPO @ $CHECKPOINT_REVISION as $SERVED"
    echo "weights $model"
    echo "server $(docker inspect -f '{{.State.Status}}' "$NAME" 2>/dev/null || echo absent)"
    curl -sf "$API/health" >/dev/null && echo "health ok ($API)" || echo 'health: not serving' ;;
  logs) docker logs -f --tail 100 "$NAME" ;;
  *) sed -n '2,19p' "$0" >&2; exit 2 ;;
esac
