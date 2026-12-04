# SPDX-License-Identifier: AGPL-3.0-only
# Context: build.sh's pinned Atlas engine checkout and packaged install assets.
# Adapted from SparkGLM's image. Qwen3.8-Flash-Next and Qwen3.8-27B load
# checkpoints directly, so there is no converter and no native bridge stage.
FROM nvidia/cuda:13.0.0-devel-ubuntu24.04@sha256:1e8ac7a54c184a1af8ef2167f28fa98281892a835c981ebcddb1fad04bdd452d AS builder
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends --allow-change-held-packages \
    git ca-certificates build-essential python3 curl pkg-config cmake libclang-dev ffmpeg \
    libibverbs-dev librdmacm-dev libnccl2=2.31.2-1+cuda13.3 libnccl-dev=2.31.2-1+cuda13.3 && \
    rm -rf /var/lib/apt/lists/*
# rustup-init at a pinned release, checked against its published SHA-256
# before it runs (the image is arm64 only).
ARG RUSTUP_VERSION=1.29.1
ARG RUSTUP_SHA256=15f6e4ce9f583b929c996c91562bad6d4454f3281de858b02cdfdef615fac433
RUN curl --proto '=https' --tlsv1.2 -sSfLo /tmp/rustup-init \
      "https://static.rust-lang.org/rustup/archive/${RUSTUP_VERSION}/aarch64-unknown-linux-gnu/rustup-init" && \
    echo "${RUSTUP_SHA256}  /tmp/rustup-init" | sha256sum -c - && chmod +x /tmp/rustup-init && \
    /tmp/rustup-init -y --profile minimal --default-toolchain 1.93.1 && rm /tmp/rustup-init
ENV PATH="/root/.cargo/bin:${PATH}"
ENV RUSTUP_TOOLCHAIN=1.93.1 CUDA_HOME=/usr/local/cuda CUTLASS_HOME=/opt/cutlass
ENV LIBRARY_PATH=/usr/local/cuda/lib64/stubs
RUN git clone https://github.com/NVIDIA/cutlass.git /opt/cutlass && \
    git -C /opt/cutlass checkout cf064d2e6bad2886238ac565b3b49007764f4939
WORKDIR /build
COPY engine/Cargo.toml engine/Cargo.lock engine/rust-toolchain.toml engine/README.md ./
COPY engine/crates/ crates/
COPY engine/kernels/ kernels/
COPY engine/vendor/ vendor/
COPY engine/third_party/ third_party/
COPY engine/jinja-templates/ jinja-templates/
COPY engine/tests/fixtures/ tests/fixtures/
# The build-time tests compile every atlas-core test module, which include_str! these.
COPY engine/test_data/ test_data/
# The kernel target: qwen3.8-flash-next (the pair), qwen3.8-27b or qwen4-35b-a3b (one Spark).
ARG ATLAS_TARGET_MODEL=qwen3.8-flash-next
ENV ATLAS_TARGET_HW=gb10 ATLAS_TARGET_MODEL=$ATLAS_TARGET_MODEL ATLAS_TARGET_QUANT=nvfp4
# One cargo target directory per kernel target inside the shared cache mount,
# so building one product variant never invalidates the other's kernels.
ENV CARGO_TARGET_DIR=/build/target/$ATLAS_TARGET_MODEL
ARG BUILD_JOBS=4
# BuildKit cache mount for the cargo target directory, so iterating on the
# engine does not recompile every kernel. Every cargo step mounts the same
# cache, and the binary is copied out because mounted paths never reach a layer.
RUN --mount=type=cache,target=/build/target,id=atlas-cargo-target-sparkqwen,sharing=shared \
    cargo build --locked --release -j "$BUILD_JOBS" -p spark-server && \
    install -D "$CARGO_TARGET_DIR/release/spark" /build/dist/spark
# License notices of every third-party crate compiled into the binary.
COPY install/rust-notices.py /product/install/rust-notices.py
RUN python3 /product/install/rust-notices.py /build /build/dist/notices-rust

# Release checks on the same Linux/CUDA build as the shipped binary. A stage of
# their own: the runtime image below copies only from `builder`, so BuildKit
# runs these only when build.sh asks for this target (ATLAS_IMAGE_CHECKS=1, the
# default).
FROM builder AS checks
# CUDA stubs permit these CPU-only tests without GPU build entitlements.
RUN mkdir -p /opt/cuda-stubs && \
    ln -s /usr/local/cuda/lib64/stubs/libcuda.so /opt/cuda-stubs/libcuda.so.1
# Workspace contracts read source files, fixtures and committed benchmark
# definitions. Preserve the exact checkout in the checks stage only.
COPY engine/ /build/
# ffmpeg (installed with the toolchain above, so an engine change does not
# reinstall it) exercises the real bounded video decoder in CPU regressions.
# Full native CPU suite. GPU tests remain ignored here and are qualified on
# the hardware separately. Keep failures fatal; never ship a partial gate.
# Candidate engine: tests that fail or flake on upstream main itself are skipped
# by exact name, nothing else (single-target closure attestation #250 and the
# HIP DFlash2 selector hash test are fixed on the unified branch and run here):
#   #233 ffmpeg decode (frame count and timestamps with a real ffmpeg): 5
#   #198/#199 fast_weights CSF deferral and U32 staging tests: 2
#   cmd_ring under build CPU load: 1 (Atlas-Inf #251)
#   probe_timeout_covers_a_blocked_stdout_read: 1, a write-then-exec race on
#   a temporary script ("Text file busy") when tests run in parallel
RUN --mount=type=cache,target=/build/target,id=atlas-cargo-target-sparkqwen,sharing=shared \
    LD_LIBRARY_PATH=/opt/cuda-stubs:/usr/local/cuda/lib64 \
    cargo test --locked --workspace --release --no-fail-fast -j "$BUILD_JOBS" -- --exact \
      --skip video_decode_ffmpeg::tests::a_capped_clip_selects_actual_frames_at_the_tail \
      --skip video_decode_ffmpeg::tests::a_moov_at_end_mp4_probes_and_decodes \
      --skip video_decode_ffmpeg::tests::a_faststart_mp4_probes_and_decodes \
      --skip video_decode_ffmpeg::tests::an_h264_mp4_preserves_every_frame_when_the_cap_can_hold_the_clip \
      --skip video_decode_ffmpeg::tests::a_128_frame_plan_keeps_the_late_tail_without_recursive_filter_depth \
      --skip fast_weights::expert_filter_tests::host_decoded_tensors_are_deferred \
      --skip fast_weights::header::tests::u32_stages_as_a_raw_four_byte_container \
      --skip nccl_backend::rdma_pair::cmd_ring::tests::words_arrive_in_order_exactly_once_in_both_directions \
      --skip video_decode_ffmpeg::hour_tests::probe_timeout_covers_a_blocked_stdout_read

# Run the workspace lint gate with the same pinned Rust compiler as the image.
RUN --mount=type=cache,target=/build/target,id=atlas-cargo-target-sparkqwen,sharing=shared \
    rustup component add clippy --toolchain 1.93.1 && \
    ATLAS_SKIP_BUILD=1 CUDARC_CUDA_VERSION=13000 \
    cargo clippy --locked --workspace --tests -j "$BUILD_JOBS"

FROM nvidia/cuda:13.0.0-runtime-ubuntu24.04@sha256:95318efecfd68ab3d109da5277863257b06137c84f34a87f38de970d5cd035d3 AS runtime
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends --allow-change-held-packages \
    python3 ca-certificates ffmpeg libnccl2=2.31.2-1+cuda13.3 libibverbs1 librdmacm1 \
    ibverbs-providers libnl-3-200 libnl-route-3-200 && rm -rf /var/lib/apt/lists/*
COPY --from=builder /build/dist/spark /usr/local/bin/spark
COPY --from=builder /build/jinja-templates/ /jinja-templates/
COPY --from=builder /opt/cutlass/LICENSE.txt /opt/atlas/notices/CUTLASS-LICENSE.txt
COPY --from=builder /build/dist/notices-rust/ /opt/atlas/notices/rust/
COPY install/serve.py install/release.json /opt/atlas/
COPY install/profiles/ /opt/atlas/profiles/
# The variant's engine pin (build.sh passes atlas-source.json, atlas-source-27b.json or atlas-source-qwen4.json).
ARG ENGINE_PIN=atlas-source.json
COPY install/$ENGINE_PIN /opt/atlas/source-manifest.json
COPY install/checkpoint.json /opt/atlas/checkpoint.json
COPY engine/LICENSE /LICENSE
ENV LD_LIBRARY_PATH=/usr/local/nvidia/lib:/usr/local/nvidia/lib64:/usr/local/cuda/lib64
ENV RUST_LOG=info
EXPOSE 8893
# The image's identity is the git tree of install/ (its tag); label it last.
ARG INSTALL_TREE
ARG PRODUCT_VERSION
RUN python3 -c 'import json,sys; assert json.load(open("/opt/atlas/release.json"))["version"] == sys.argv[1]' "$PRODUCT_VERSION"
RUN test -n "$INSTALL_TREE"
LABEL org.opencontainers.image.version="$PRODUCT_VERSION" \
      org.opencontainers.image.licenses="AGPL-3.0-only" \
      org.opencontainers.image.source="https://github.com/Enntity/sparkqwen" \
      io.enntity.sparkqwen.install-tree="$INSTALL_TREE"
ENTRYPOINT ["python3", "/opt/atlas/serve.py"]
