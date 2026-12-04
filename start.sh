#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# SparkQwen: Qwen3.8-Flash-Next on two DGX Sparks, served by Atlas. Run on the
# Spark that will serve the API (rank 0); the other one (rank 1) is driven over ssh.
#
#   ./start.sh              prepare whatever is missing, then serve
#   ./start.sh fabric       inspect the selected ports without changing anything
#   ./start.sh clock-cap    cap the GPU clock on both Sparks (sudo; once per Spark)
#   ./start.sh --version    checkout product version and pinned engine
#   ./start.sh stop         stop both ranks
#   ./start.sh status       container state and health
#   ./start.sh logs [worker]
#   ./start.sh build | download    run one preparation step
#   ./start.sh --model qwen3.8-27b [up|stop|status|logs|build|download]
#                           Qwen3.8-27B on this one Spark instead (SPARKQWEN_MODEL=qwen3.8-27b);
#                           --model daisyrose-27b serves RadixArk's DaisyRose-27B the same way
#   ./start.sh --model qwen4-35b-a3b [--mode strict|spark] [up|stop|status|logs|build|download]
#                           Qwen4-35B-A3B on this one Spark instead (SPARKQWEN_MODEL=qwen4-35b-a3b)
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
if [[ ${1:-} == --version ]]; then exec python3 install/serve.py --version; fi
if [[ -f .env ]]; then set -a; . ./.env; set +a; fi
# SPARKQWEN_MODEL (or --model) selects the pair or one of the single-Spark variants.
# The earlier names flash-next, 27b and qwen4 still work; install/ keeps them as the variant names.
if [[ ${1:-} == --model ]]; then SPARKQWEN_MODEL=${2:?--model needs qwen3.8-flash-next, qwen3.8-27b, daisyrose-27b or qwen4-35b-a3b}; shift 2; fi
case ${SPARKQWEN_MODEL:-qwen3.8-flash-next} in
  qwen3.8-flash-next|flash-next) SPARKQWEN_MODEL=flash-next ;;
  qwen3.8-27b|27b) export SPARKQWEN_MODEL=27b CHECKPOINT=qwen; exec install/start-27b.sh "$@" ;;
  daisyrose-27b) export SPARKQWEN_MODEL=27b CHECKPOINT=daisyrose; exec install/start-27b.sh "$@" ;;
  qwen4-35b-a3b|qwen4|35b) export SPARKQWEN_MODEL=qwen4; exec install/start-qwen4.sh "$@" ;;
  *) echo 'SPARKQWEN_MODEL (--model) must be qwen3.8-flash-next, qwen3.8-27b, daisyrose-27b or qwen4-35b-a3b' >&2; exit 2 ;;
esac
: "${WORKER:?set WORKER in .env to the ssh destination of the other Spark (see .env.example)}"
[[ $WORKER != -* ]] || { echo "WORKER must be an ssh destination, not an option: $WORKER" >&2; exit 2; }
MODEL_ROOT=${MODEL_ROOT:-$HOME/models/sparkqwen}
PROFILE=${PROFILE:-8x262k}
MODE=${MODE:-spark}
if [[ ${1:-} == --mode ]]; then
  [[ $# -ge 2 ]] || { echo '--mode requires strict or spark' >&2; exit 2; }
  MODE=$2; shift 2
fi
# Launch-only checks must not prevent inspecting or stopping an older deployment.
if [[ ${1:-up} == up ]]; then
  [[ $MODE == strict || $MODE == spark ]] || { echo '--mode must be strict or spark' >&2; exit 2; }
  [[ ${FP8_GDN:-0} == 0 ]] || { echo 'Strict/Spark require native FP4-Local projections' >&2; exit 2; }
  [[ -z ${GPU_MEMORY_UTILIZATION:-} || $GPU_MEMORY_UTILIZATION =~ ^0\.(7[0-9]|8[0-9]|9[0-5])$ ]] ||
    { echo 'GPU_MEMORY_UTILIZATION must be 0.70 to 0.95' >&2; exit 2; }
fi
IMAGE=${IMAGE:-}
MODEL=qwen3.8-flash-next-atlas
API=http://127.0.0.1:8893
NAME=atlas-sparkqwen-rank

# shellcheck source=install/common.sh
. install/common.sh
# Run a command on the worker; ssh joins its arguments into one shell line, so quote each.
on_worker() { ssh -o BatchMode=yes "$WORKER" "$(printf '%q ' "$@")"; }
# Run a local script on the worker with safely quoted arguments.
script_on_worker() { local script=$1; shift; on_worker bash -s -- "$@" < "$script"; }
has_image() { docker image inspect "$IMAGE" >/dev/null 2>&1; }
# Legacy images inherited Ubuntu's version label (for example 24.04).
# Only a product semantic version is a SparkQwen release number.
running_identity() {
  local rank=$1 identity version image_id
  local format='{{index .Config.Labels "org.opencontainers.image.version"}}|{{.Image}}'
  if [[ $rank == 0 ]]; then
    identity=$(docker inspect -f "$format" "${NAME}$rank" 2>/dev/null) || return 0
  else
    identity=$(on_worker docker inspect -f "$format" "${NAME}$rank" 2>/dev/null) || return 0
  fi
  IFS='|' read -r version image_id <<< "$identity"
  [[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+([+-].*)?$ ]] || version='unversioned (legacy image)'
  printf 'running rank %s: version=%s image=%s\n' "$rank" "$version" "$image_id"
}


# Inventory is read on each host. No device-name or physical-port convention.
fabric_ports() { bash install/fabric-ports.sh; }

pick_fabric() {
  local here there choice
  here=$(fabric_ports)
  there=$(on_worker bash -s < install/fabric-ports.sh)
  choice=$(python3 fabric.py "$here" "$there" \
    "${LEADER_FABRIC_HCA:-${FABRIC_HCA:-}}" "${WORKER_FABRIC_HCA:-${FABRIC_HCA:-}}" \
    "${LEADER_FABRIC_INTERFACE:-${FABRIC_INTERFACE:-}}" "${WORKER_FABRIC_INTERFACE:-${FABRIC_INTERFACE:-}}" \
    "${LEADER_ADDRESS:-}") || return 2
  read -r hca0 iface0 ip0 hca1 iface1 ip1 <<< "$choice"
  say "fabric: $hca0 ($iface0, $ip0) here; $hca1 ($iface1, $ip1) on $WORKER"
}

# Sustained full GPU load can power an uncapped Spark off, with no log.
clock_cap() {
  local max=${GPU_CLOCK_MAX_MHZ:-2200}
  # It reaches a root shell on the worker unquoted, so it must be a plain number.
  [[ $max =~ ^[0-9]+$ ]] || { echo "GPU_CLOCK_MAX_MHZ must be a number of MHz" >&2; exit 2; }
  say "GPU clock cap 300,$max MHz here (sudo)"
  sudo bash gpu-clock-cap.sh "$max"
  say "GPU clock cap 300,$max MHz on $WORKER (sudo)"
  ssh -t "$WORKER" "sudo bash -c $(printf '%q' "$(cat gpu-clock-cap.sh)") gpu-clock-cap $max"
}

# The image for this checkout is pulled from ghcr.io/enntity/atlas-sparkqwen
# (its tag is the install/ tree); if that tag is not published, it is built
# from source. PULL=0 always builds.
build() {
  say "image $IMAGE"
  if ! has_image; then
    if [[ ${PULL:-1} != 1 ]] || ! docker pull "$IMAGE"; then
      say "building $IMAGE from source (a cold build takes 30-60 minutes)"
      IMAGE=$(install/build.sh)
    fi
  fi
  if ! on_worker docker image inspect "$IMAGE" >/dev/null 2>&1; then
    if [[ ${PULL:-1} != 1 ]] || ! on_worker docker pull "$IMAGE"; then
      say "copying the image to $WORKER"; docker save "$IMAGE" | on_worker docker load
    fi
  fi
}


# One ssh stream moves ~0.5 GB/s; eight parallel streams fill ~3.5 GB/s of the
# cable. The final rsync picks up the small files and anything left over.
copy_to_worker() {  # directory name under MODEL_ROOT
  on_worker mkdir -p "$MODEL_ROOT"
  (cd "$MODEL_ROOT" && find "$1" -type f -size +64M ! -name '*.incomplete' -print0) |
    xargs -0 -P8 -I{} rsync -aR -e 'ssh -c aes128-gcm@openssh.com' "$MODEL_ROOT/./{}" "$WORKER:$MODEL_ROOT/"
  rsync -a --exclude "*.incomplete" "$MODEL_ROOT/$1" "$WORKER:$MODEL_ROOT/"
}

# Download the pinned checkpoint once, then mirror it to the worker. The marker
# is written only after both copies are complete.
download() {
  local dir="$MODEL_ROOT/${CHECKPOINT_REPO/\//--}"
  [[ $(cat "$dir/.sparkqwen-revision" 2>/dev/null) == "$CHECKPOINT_REVISION" ]] && return
  say "download $CHECKPOINT_REPO @ $CHECKPOINT_REVISION"
  hf_download "$CHECKPOINT_REPO" "$CHECKPOINT_REVISION" "$dir"
  say "copy $CHECKPOINT_REPO to $WORKER:$MODEL_ROOT"
  copy_to_worker "${dir##*/}"
  echo "$CHECKPOINT_REVISION" > "$dir/.sparkqwen-revision"
}

stop() {
  docker rm -f "${NAME}0" >/dev/null 2>&1 || true
  on_worker docker rm -f "${NAME}1" >/dev/null 2>&1 || true
}

state() { docker inspect -f '{{.State.Status}}' "${NAME}0" 2>/dev/null || echo absent; }
worker_state() { on_worker docker inspect -f '{{.State.Status}}' "${NAME}1" 2>/dev/null || echo absent; }

serve() {
  local common address
  address=$ip0
  common=(--leader-address "$address" --model-root "$MODEL_ROOT" --checkpoint "${CHECKPOINT_REPO/\//--}" --image "$IMAGE"
          --profile "$PROFILE" --mode "$MODE"
          --tool-guard "${TOOL_GUARD:-on}" --tool-guard-max-bytes "${TOOL_GUARD_MAX_BYTES:-1048576}"
          --tool-guard-allow-hosts "${TOOL_GUARD_ALLOW_HOSTS:-}" --tool-guard-deny-hosts "${TOOL_GUARD_DENY_HOSTS:-}"
          ${GPU_MEMORY_UTILIZATION:+--gpu-memory-utilization "$GPU_MEMORY_UTILIZATION"}
          ${PREFIX_CACHE_DIR:+--prefix-cache-dir "$PREFIX_CACHE_DIR"} ${PREFIX_CACHE_GB:+--prefix-cache-gb "$PREFIX_CACHE_GB"})
  say "start rank 1 on $WORKER, then rank 0 here (leader $address, profile $PROFILE, mode $MODE)"
  stop
  script_on_worker install/start-node.sh --rank 1 --fabric-hca "$hca1" --fabric-interface "$iface1" --no-fabric-siblings \
    ${WORKER_SOCKET_INTERFACE:+--socket-interface "$WORKER_SOCKET_INTERFACE"} \
    ${WORKER_GID_INDEX:+--gid-index "$WORKER_GID_INDEX"} "${common[@]}"
  install/start-node.sh --rank 0 --fabric-hca "$hca0" --fabric-interface "$iface0" --no-fabric-siblings \
    ${LEADER_SOCKET_INTERFACE:+--socket-interface "$LEADER_SOCKET_INTERFACE"} \
    ${LEADER_GID_INDEX:+--gid-index "$LEADER_GID_INDEX"} "${common[@]}"
  say "loading (a few minutes; the first start also compiles CUDA kernels)"
  for ((i = 0; i < 90; i++)); do
    if curl -sf "$API/health" >/dev/null; then
      curl -fsS --max-time 300 "$API/v1/chat/completions" -H 'Content-Type: application/json' -d '{"model": "'"$MODEL"'",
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
      say "ready: $API/v1 model $MODEL"
      return
    fi
    if [[ $(state) != running ]]; then docker logs --tail 40 "${NAME}0"; echo 'rank 0 stopped' >&2; exit 1; fi
    if [[ $(worker_state) != running ]]; then on_worker docker logs --tail 40 "${NAME}1"; echo 'rank 1 stopped' >&2; exit 1; fi
    sleep 10
  done
  echo 'not ready after 15 minutes; see ./start.sh logs' >&2; exit 1
}

if [[ ${1:-up} == fabric ]]; then pick_fabric; exit; fi
if [[ ${1:-up} == clock-cap ]]; then clock_cap; exit; fi
if [[ ${1:-up} == up ]]; then
  SPARKQWEN_TOOL_GUARD="${TOOL_GUARD:-on}" SPARKQWEN_TOOL_GUARD_MAX_BYTES="${TOOL_GUARD_MAX_BYTES:-1048576}" \
  SPARKQWEN_TOOL_GUARD_ALLOW_HOSTS="${TOOL_GUARD_ALLOW_HOSTS:-}" SPARKQWEN_TOOL_GUARD_DENY_HOSTS="${TOOL_GUARD_DENY_HOSTS:-}" \
    python3 -c 'import os,sys; sys.path.insert(0,"install"); import serve; serve.tool_guard_args(os.environ, [])'
  pick_fabric
fi
# .env may name another checkpoint (both values or neither); the image stays the same.
if [[ -n ${CHECKPOINT_REPO:-} || -n ${CHECKPOINT_REVISION:-} ]]; then
  [[ ${CHECKPOINT_REPO:-} =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ && ${CHECKPOINT_REVISION:-} =~ ^[0-9a-f]{40}$ ]] ||
    { echo 'set both CHECKPOINT_REPO (owner/name) and CHECKPOINT_REVISION (a 40-hex commit) in .env, or neither' >&2; exit 2; }
else
  read -r CHECKPOINT_REPO CHECKPOINT_REVISION < <(python3 -c 'import json,sys; m=json.load(open(sys.argv[1])); print(m["repository"], m["revision"])' install/checkpoint.json)
fi
IMAGE=${IMAGE:-$(install/build.sh --tag)}
mkdir -p "$MODEL_ROOT"; MODEL_ROOT=$(realpath "$MODEL_ROOT")
case ${1:-up} in
  up) build; download; serve ;;
  build | download | stop) "$1" ;;
  status)
    echo "checkout: $(python3 install/serve.py --version | head -1)"
    running_identity 0
    running_identity 1
    echo "image  $IMAGE"
    echo "rank 0 $(state)"; echo "rank 1 $(worker_state) ($WORKER)"
    curl -sf "$API/health" >/dev/null && echo "health ok ($API)" || echo 'health: not serving' ;;
  logs) if [[ ${2:-} == worker ]]; then on_worker docker logs -f --tail 100 "${NAME}1"; else docker logs -f --tail 100 "${NAME}0"; fi ;;
  *) sed -n '5,16p' "$0" >&2; exit 2 ;;
esac
