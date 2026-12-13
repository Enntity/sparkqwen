#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# SparkQwen's single-Spark Qwen4-35B-A3B variant on this one DGX Spark, served
# by Atlas on 127.0.0.1:8893. Run through ./start.sh --model qwen4-35b-a3b
# (or SPARKQWEN_MODEL=qwen4-35b-a3b in .env); no worker, no fabric.
#
#   up (default)      prepare whatever is missing, then serve and smoke-test
#   --mode strict|spark  precision/acceleration mode (default spark: Enntity GPTQ NVFP4
#                        + calibrated native MXFP8 dense + ALDRISE QTIP MoE decode &
#                        hot-vocab BF16 lm_head refine; strict: official Qwen/Qwen4-35B-A3B-FP8
#                        with zero target requantization, BF16 dense/lm_head, bit-exact Q2 screen)
#   build | download  run one preparation step
#   clock-cap         cap the GPU clock on this Spark (sudo; once per Spark)
#   stop | status | logs
#
# Settings (environment or .env): MODEL_ROOT (default ~/models/sparkqwen),
# MODE (spark, the default; or strict), PROFILE (qwen4, the default; or a JSON
# file of your own), GPU_MEMORY_UTILIZATION (0.40-0.95), DISPLAY_CARVEOUT
# (0 or 1), PREFIX_CACHE_DIR / PREFIX_CACHE_GB (16-100), IMAGE, PULL=0 (always
# build), TOOL_GUARD* (on|off|stream) as for the pair.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
# shellcheck source=install/common.sh
. install/common.sh
export SPARKQWEN_MODEL=qwen4
MODEL_ROOT=${MODEL_ROOT:-$HOME/models/sparkqwen}
PROFILE=${PROFILE:-qwen4}
MODE=${MODE:-spark}
if [[ ${1:-} == --mode ]]; then
  [[ $# -ge 2 ]] || { echo '--mode requires strict or spark' >&2; exit 2; }
  MODE=$2; shift 2
fi
if [[ ${1:-up} == up || ${1:-up} == serve || ${1:-up} == download || ${1:-up} == status ]]; then
  [[ $MODE == strict || $MODE == spark ]] || { echo '--mode must be strict or spark' >&2; exit 2; }
fi
NAME=atlas-sparkqwen-qwen4
API=http://127.0.0.1:8893
read -r CHECKPOINT_REPO CHECKPOINT_REVISION SERVED DRAFT_REPO DRAFT_REVISION DRAFT_SUBDIR OVERLAY_REPO OVERLAY_REVISION < <(python3 -c 'import json,sys
m = json.load(open(sys.argv[1]))
c = m["strict"] if sys.argv[2] == "strict" else m
d = m["draft"]
o = m["spark_overlay"]
print(c["repository"], c["revision"], m["served_model_name"],
      d["repository"], d["revision"], d.get("subdir", ""),
      o["repository"], o["revision"])' install/checkpoint-qwen4.json "$MODE")
DRAFT_FILES=()
while IFS= read -r _f; do [[ -n $_f ]] && DRAFT_FILES+=("$_f"); done < <(python3 -c 'import json,sys
for f in json.load(open(sys.argv[1]))["draft"].get("files", []):
    print(f)' install/checkpoint-qwen4.json)
OVERLAY_FILES=()
while IFS= read -r _f; do [[ -n $_f ]] && OVERLAY_FILES+=("$_f"); done < <(python3 -c 'import json,sys
for f in json.load(open(sys.argv[1]))["spark_overlay"].get("files", []):
    print(f)' install/checkpoint-qwen4.json)
IMAGE=${IMAGE:-$(install/build.sh --tag)}
profile_file=$PROFILE; [[ -f $profile_file ]] || profile_file=install/profiles/$PROFILE.json
[[ -f $profile_file ]] || { echo "PROFILE: no $profile_file" >&2; exit 2; }
[[ -z ${GPU_MEMORY_UTILIZATION:-} || $GPU_MEMORY_UTILIZATION =~ ^0\.([4-8][0-9]|9[0-5])$ ]] ||
  { echo 'GPU_MEMORY_UTILIZATION must be 0.40 to 0.95' >&2; exit 2; }
mkdir -p "$MODEL_ROOT"; MODEL_ROOT=$(realpath "$MODEL_ROOT")
checkpoint=$MODEL_ROOT/${CHECKPOINT_REPO/\//--}
draft_root=$MODEL_ROOT/${DRAFT_REPO/\//--}
draft=${DRAFT_SUBDIR:+$draft_root/$DRAFT_SUBDIR}; draft=${draft:-$draft_root}
overlay=$MODEL_ROOT/${OVERLAY_REPO/\//--}

build() {
  say "image $IMAGE"
  docker image inspect "$IMAGE" >/dev/null 2>&1 && return
  if [[ ${PULL:-1} != 1 ]] || ! docker pull "$IMAGE"; then
    say "building $IMAGE from source (a cold build takes 30-60 minutes)"
    IMAGE=$(install/build.sh)
  fi
}

fetch() {  # STAMP REPO REVISION DIR [FILE...]
  local stamp=$1; shift
  [[ $(cat "$3/$stamp" 2>/dev/null) == "$2" ]] && return
  say "download $1 @ $2${4:+ (${*:4})}"
  hf_download "$@"
  echo "$2" > "$3/$stamp"
}

download() {
  fetch .sparkqwen-revision "$CHECKPOINT_REPO" "$CHECKPOINT_REVISION" "$checkpoint"
  fetch .sparkqwen-revision-draft "$DRAFT_REPO" "$DRAFT_REVISION" "$draft_root" "${DRAFT_FILES[@]}"
  if [[ $MODE == spark ]]; then
    fetch .sparkqwen-revision-overlay "$OVERLAY_REPO" "$OVERLAY_REVISION" "$overlay" "${OVERLAY_FILES[@]}"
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
  local profile_mount=() profile=$PROFILE pc_args=() cpuset_args=()
  local lock_dir=/run/lock/sparkglm pc_dir=${PREFIX_CACHE_DIR:-} pc_gb=${PREFIX_CACHE_GB:-} free_kb
  local cpuset=${CPUSET_CPUS:-auto}
  if [[ $cpuset == auto ]]; then
    cpuset=$(python3 -c 'import glob, os
p = []
for f in sorted(glob.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/cpuinfo_max_freq")):
    try:
        if int(open(f).read().strip()) >= 3500000:
            p.append(int(os.path.basename(os.path.dirname(os.path.dirname(f)))[3:]))
    except Exception:
        pass
print(",".join(str(x) for x in sorted(p)) if p else "")' 2>/dev/null || true)
  fi
  if [[ -n $cpuset && $cpuset != off ]]; then
    cpuset_args=(--cpuset-cpus "$cpuset")
  fi
  [[ -z ${DISPLAY_CARVEOUT:-} || $DISPLAY_CARVEOUT == 0 || $DISPLAY_CARVEOUT == 1 ]] ||
    { echo 'DISPLAY_CARVEOUT must be 0 or 1' >&2; exit 2; }
  if [[ -n $pc_dir || -n $pc_gb ]]; then
    pc_gb=${pc_gb:-48}
    [[ $pc_dir == /* && $pc_dir != *,* ]] || { echo "PREFIX_CACHE_DIR must be an absolute path without commas" >&2; exit 2; }
    [[ $pc_gb =~ ^[1-9][0-9]{1,2}$ ]] && (( pc_gb >= 16 && pc_gb <= 100 )) ||
      { echo "PREFIX_CACHE_GB must be a whole number from 16 to 100" >&2; exit 2; }
    mkdir -p "$pc_dir/qwen4-$MODE/kv" "$pc_dir/qwen4-$MODE/ssm"
    pc_dir=$(realpath "$pc_dir")
    case $(stat -f -c %T "$pc_dir" 2>/dev/null) in
      tmpfs | ramfs | overlayfs) echo "PREFIX_CACHE_DIR $pc_dir is not on a disk" >&2; exit 2 ;;
    esac
    free_kb=$(df -Pk "$pc_dir" | awk 'NR == 2 {print $4}')
    (( free_kb >= pc_gb * 1048576 )) ||
      { echo "PREFIX_CACHE_DIR $pc_dir has $((free_kb / 1048576)) GiB free; PREFIX_CACHE_GB needs $pc_gb" >&2; exit 2; }
    pc_args=(--mount "type=bind,src=$pc_dir,dst=/prefix-cache" -e SPARKQWEN_PREFIX_CACHE_GB="$pc_gb")
  fi
  if [[ -f $profile ]]; then
    profile_mount=(--mount "type=bind,src=$(realpath "$profile"),dst=/opt/atlas/profiles/custom.json,readonly")
    profile=custom
  fi
  mkdir -p "$HOME/.cache/atlas-cuda"
  stop
  say "serving $CHECKPOINT_REPO on this Spark (profile $PROFILE, mode $MODE)"
  # GB10 memory is shared with the host, and a host that runs out of it hangs
  # instead of killing a process: the container is capped at 114 GiB.
  local overlay_args=()
  if [[ $MODE == spark ]]; then
    if [[ $overlay != "$draft_root" ]]; then
      overlay_args+=(--mount "type=bind,src=$overlay,dst=$overlay,readonly")
    fi
    overlay_args+=(-e QTIP_OVERLAY_PATH="$overlay")
  fi
  docker run -d --name "$NAME" --restart no --network host --ipc host \
    --shm-size 16g --memory 114g --gpus all ${cpuset_args[@]+"${cpuset_args[@]}"} --security-opt no-new-privileges=true --stop-timeout 60 \
    --volume "$lock_dir:$lock_dir" \
    --mount "type=bind,src=$checkpoint,dst=$checkpoint,readonly" \
    --mount "type=bind,src=$draft_root,dst=$draft_root,readonly" \
    --mount "type=bind,src=$HOME/.cache/atlas-cuda,dst=/atlas-cuda-cache" ${profile_mount[@]+"${profile_mount[@]}"} \
    ${overlay_args[@]+"${overlay_args[@]}"} \
    ${pc_args[@]+"${pc_args[@]}"} \
    -e SPARKQWEN_MODE="$MODE" \
    -e MODEL_PATH="$checkpoint" -e DRAFT_PATH="$draft" -e SPARKQWEN_PROFILE="$profile" -e SERVED_MODEL_NAME="$SERVED" \
    -e SPARKQWEN_TOOL_GUARD="${TOOL_GUARD:-on}" -e SPARKQWEN_TOOL_GUARD_MAX_BYTES="${TOOL_GUARD_MAX_BYTES:-1048576}" \
    -e SPARKQWEN_TOOL_GUARD_ALLOW_HOSTS="${TOOL_GUARD_ALLOW_HOSTS:-}" -e SPARKQWEN_TOOL_GUARD_DENY_HOSTS="${TOOL_GUARD_DENY_HOSTS:-}" \
    ${GPU_MEMORY_UTILIZATION:+-e SPARKQWEN_GPU_MEMORY_UTILIZATION="$GPU_MEMORY_UTILIZATION"} \
    ${DISPLAY_CARVEOUT:+-e SPARKQWEN_DISPLAY_CARVEOUT="$DISPLAY_CARVEOUT"} \
    -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    -e CUDA_CACHE_PATH=/atlas-cuda-cache -e CUDA_CACHE_MAXSIZE=4294967296 \
    "$IMAGE" >/dev/null
  say "loading (about 80 seconds; the first start also compiles CUDA kernels)"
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
      say "ready: $API/v1 model $SERVED (mode $MODE)"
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
    echo "checkpoint $CHECKPOINT_REPO @ $CHECKPOINT_REVISION as $SERVED (mode $MODE)"
    echo "draft      $DRAFT_REPO @ $DRAFT_REVISION${DRAFT_SUBDIR:+ ($DRAFT_SUBDIR)}"
    [[ $MODE == spark ]] && echo "overlay    $OVERLAY_REPO @ $OVERLAY_REVISION (QTIP MoE + 32K hot vocab)"
    echo "server $(docker inspect -f '{{.State.Status}}' "$NAME" 2>/dev/null || echo absent)"
    curl -sf "$API/health" >/dev/null && echo "health ok ($API)" || echo 'health: not serving' ;;
  logs) docker logs -f --tail 100 "$NAME" ;;
  *) sed -n '2,18p' "$0" >&2; exit 2 ;;
esac
