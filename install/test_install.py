# SPDX-License-Identifier: AGPL-3.0-only
"""CPU checks for the launch contract, the profiles and the engine pin."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('atlas_serve', HERE/'serve.py')
serve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serve)
PROFILES = ('8x32k', '4x262k', '8x262k')
SHA = re.compile(r'[0-9a-f]{40}')
DISK_TIER = ('ATLAS_KV_NVME', 'ATLAS_SSM_TIER', 'ATLAS_GLM_NVME')


def load_profile(name):
    return json.loads(serve.profile_path({'SPARKQWEN_PROFILE': name}, HERE).read_text())


def _write_gid(dev, index, gid, kind):
    port = dev/'ports'/'1'
    (port/'gids').mkdir(parents=True, exist_ok=True)
    (port/'gid_attrs'/'types').mkdir(parents=True, exist_ok=True)
    (port/'gids'/str(index)).write_text(gid + '\n')
    (port/'gid_attrs'/'types'/str(index)).write_text(kind + '\n')


def _rocev2_gid(dev):
    """A rail whose netdev has an IPv4 address: link-local v1, then the IPv4 RoCE v2 GID."""
    _write_gid(dev, 0, 'fe80:0000:0000:0000:0000:0000:0000:0001', 'IB/RoCE v1')
    _write_gid(dev, 1, '0000:0000:0000:0000:0000:ffff:c0a8:0101', 'RoCE v2')


def _link_local_gid(dev):
    """A rail that is up but unaddressed: link-local only, no IPv4 RoCE v2 GID."""
    _write_gid(dev, 0, 'fe80:0000:0000:0000:0000:0000:0000:0002', 'IB/RoCE v1')
    _write_gid(dev, 1, 'fe80:0000:0000:0000:0000:0000:0000:0002', 'RoCE v2')


class LaunchContract(unittest.TestCase):
    def setUp(self):
        self.profile = json.loads(serve.profile_path({}, HERE).read_text())
        self.environment = {'SPARKQWEN_MODE': 'spark', 'NODE_RANK': '0', 'MASTER_ADDR': '192.0.2.1',
                            'FABRIC_INTERFACE': 'enp1s0f0np0', 'FABRIC_HCA': 'rocep1s0f0', 'MODEL_PATH': '/models/ckpt'}

    def test_two_rank_contract_and_private_ports(self):
        for rank in ('0', '1'):
            argv, env = serve.launch(dict(self.environment, NODE_RANK=rank), self.profile)
            self.assertEqual(argv[:3], ['/usr/local/bin/spark', 'serve', '--model-from-path=/models/ckpt'])
            for arg in ('--bind=127.0.0.1', f'--port={8893 + int(rank)}', f'--rank={rank}',
                        '--model-name=qwen3.8-flash-next-atlas', '--master-addr=192.0.2.1',
                        '--master-port=29510', '--world-size=2', '--tp-size=2', '--ep-size=2',
                        '--kernel-target=qwen3.8-flash-next'):
                self.assertIn(arg, argv)
            self.assertEqual(env['NCCL_SOCKET_IFNAME'], self.environment['FABRIC_INTERFACE'])
            self.assertNotIn('NCCL_IB_GID_INDEX', env)

    def test_default_profile_sizes_and_status_are_admissible(self):
        self.assertEqual(serve.profile_path({}, HERE), HERE/'profiles'/'8x262k.json')
        argv, _ = serve.launch(self.environment, self.profile)
        for arg in ('--max-seq-len=262144', '--max-num-seqs=8', '--max-batch-size=8'):
            self.assertIn(arg, argv)
        short_argv, _ = serve.launch(self.environment, load_profile('8x32k'))
        for arg in ('--max-seq-len=32768', '--max-num-seqs=8', '--max-batch-size=8'):
            self.assertIn(arg, short_argv)
        long_argv, _ = serve.launch(self.environment, load_profile('4x262k'))
        for arg in ('--max-seq-len=262144', '--max-num-seqs=4', '--max-batch-size=4'):
            self.assertIn(arg, long_argv)
        for name in PROFILES:
            self.assertIn(load_profile(name)['status'], ('candidate', 'validated'))
        for bad in ('../x', '', 'a/b', '.hidden'):
            with self.subTest(name=bad), self.assertRaises(ValueError):
                serve.profile_path({'SPARKQWEN_PROFILE': bad}, HERE)

    def test_profiles_share_everything_but_size_and_deadline(self):
        # Long profiles drop the QSA spare-buffer cap and allow queued long prefills
        # to finish; their target precision and kernel settings remain the same.
        size = ('--max-seq-len=', '--max-num-seqs=', '--max-batch-size=', '--tool-max-tokens=', '--request-timeout=')
        profiles = [load_profile(name) for name in PROFILES]
        base = profiles[0]
        for other in profiles[1:]:
            self.assertIn('--request-timeout=3600', other['server_argv'])
            env = dict(base['environment'])
            env.pop('ATLAS_QWEN4EXP_QSA_SPARE_MAX')
            self.assertEqual(env, other['environment'])
            self.assertEqual([x for x in base['server_argv'] if not x.startswith(size)],
                             [x for x in other['server_argv'] if not x.startswith(size)])

    def test_profiles_serve_bf16_kv_with_prefix_caching_and_mtp(self):
        for name in PROFILES:
            argv, _ = serve.launch(self.environment, load_profile(name))
            with self.subTest(profile=name):
                # The QSA indexer reads BF16 keys; FP8 KV is not supported for this model.
                self.assertIn('--kv-cache-dtype=bf16', argv)
                self.assertIn('--enable-prefix-caching', argv)
                self.assertIn('--speculative', argv)
                self.assertIn('--num-drafts=13', argv)
                self.assertIn('--gpu-memory-utilization=0.88', argv)
                self.assertIn('--oom-guard-mb=4096', argv)
                self.assertIn('--max-prefill-tokens=16384', argv)
                # The checkpoint's chat template decides the default reasoning
                # effort (xhigh), as NVIDIA's reference engine; no server budget.
                self.assertFalse(any(a.startswith('--default-chat-template-kwargs') for a in argv))
                seq = next(a for a in argv if a.startswith('--max-seq-len=')).split('=')[1]
                self.assertIn(f'--tool-max-tokens={seq}', argv)
                self.assertFalse(any('${' in a for a in argv))

    def test_profiles_enable_only_exact_engine_options(self):
        # Every engine option switched on is bit-exact against the engine with
        # the option off; the lossy and not-bit-identical ones stay opt-in.
        exact = ('ATLAS_QWEN4EXP_DECODE_GRAPH', 'ATLAS_QWEN4EXP_DECODE_GRAPH_COLLECTIVES',
                 'ATLAS_QWEN4EXP_DECODE_GRAPH_WIDE', 'ATLAS_QWEN4EXP_HC_FAST',
                 'ATLAS_QWEN4EXP_LMHEAD_SPLIT', 'ATLAS_QWEN4EXP_LMHEAD_BATCHM',
                 'ATLAS_QWEN4EXP_EXACT_VERIFY', 'ATLAS_QWEN4EXP_MOE_FAST', 'ATLAS_QWEN4EXP_DECODE_FUSE',
                 'ATLAS_QWEN4EXP_BATCH_FAST', 'ATLAS_QWEN4EXP_BATCH_SMALL', 'ATLAS_MTP_SINGLE_DEPTH_ADAPT',
                 'ATLAS_QWEN4EXP_DRAFT_HEAD_NVFP4', 'ATLAS_QWEN4EXP_PREFILL_MOE',
                 'ATLAS_QWEN4EXP_PREFILL_GDN', 'ATLAS_QWEN4EXP_PREFILL_QSA_SCORE',
                 'ATLAS_QWEN4EXP_PREFILL_HC', 'ATLAS_QWEN4EXP_PREFILL_SP', 'ATLAS_RDMA_ALLREDUCE',
                 'ATLAS_RDMA_ONESHOT', 'ATLAS_RDMA_PAIR_CHAIN', 'ATLAS_GLM_CMD_RDMA',
                 # RC15: exact batched speculation and exact prefix caching.
                 'ATLAS_MTP_DYNAMIC_DEPTH', 'ATLAS_QWEN4EXP_MTP_KV_KEEP', 'ATLAS_QWEN4EXP_EXACT_DEFER',
                 'ATLAS_QWEN4EXP_PREFILL_ROWINV', 'ATLAS_QWEN4EXP_PREFILL_MULTI',
                 'ATLAS_QWEN4EXP_PREFILL_MULTI_CACHED', 'ATLAS_QWEN4EXP_PREFILL_MOE_NODUP',
                 'ATLAS_QWEN4EXP_FINISH_LEAF', 'ATLAS_QWEN4EXP_QSA_TOPK_WIDE', 'ATLAS_QWEN4EXP_QSA_DECODE_ROWS',
                 'ATLAS_QWEN4EXP_MOE_TC', 'ATLAS_QWEN4EXP_MOE_NO_CLAMP', 'ATLAS_QWEN4EXP_HC_MMA',
                 'ATLAS_QWEN4EXP_LMHEAD_SPLIT_VERIFY', 'ATLAS_QWEN4EXP_ROWS32_TILE', 'ATLAS_QWEN4EXP_W4_ROWS',
                 'ATLAS_QWEN4EXP_W4_ROWS_WIDE', 'ATLAS_QWEN4EXP_GDN_COMMIT_FUSE',
                 'ATLAS_QWEN4EXP_QSA_COMMIT_TABLE', 'ATLAS_MTP_DFLASH_CTX_SCOPED', 'ATLAS_QWEN4EXP_EOS_BAN',
                 'ATLAS_NO_MTP_DCUT', 'ATLAS_RDMA_ONESHOT_SM_STAGE', 'ATLAS_STRICT_SPEC',
                 'ATLAS_PREFILL_SRPT', 'ATLAS_GLM_PC_EVICT',
                 # 0.9.2: exact GB10 prefill, replay, PDL, and K<=16 MTP levers.
                 'ATLAS_GDN_CHUNK_TC', 'ATLAS_QSA_SCORE_TC', 'ATLAS_QSA_PREFILL_FAST',
                 'ATLAS_QWEN4EXP_MXFP8_TILED', 'ATLAS_QWEN4EXP_PDL', 'ATLAS_QWEN4EXP_BF16_M32',
                 'ATLAS_QWEN4EXP_WIDE_FAST', 'ATLAS_QWEN4EXP_PREFILL_SMALL_MOE_ROWS',
                 'ATLAS_QWEN4EXP_MTP_SINGLE_TP', 'ATLAS_QWEN_COPY_DRAFTS',
                 'ATLAS_MARCONI_EXACT', 'ATLAS_EXACT_DIRECT')
        # Lossy or unproven options stay opt-in; diagnostics and mode-gated precision flags never ship in a profile.
        held_back = ('ATLAS_QWEN4EXP_FP8_GDN', 'ATLAS_PDL', 'ATLAS_MTP_SPEC_THINK',
                     'ATLAS_QWEN4EXP_HC_FP8', 'ATLAS_QSA_PREFILL_FP8',
                     'ATLAS_QWEN4EXP_PREFILL_HC_BF16', 'ATLAS_QWEN4EXP_PREFILL_HC_MX8',
                     'ATLAS_QWEN4EXP_LMHEAD_Q2_EXACT',
                     'ATLAS_QWEN4EXP_VERIFY_PROF', 'ATLAS_MTP_TIMING', 'ATLAS_DECODE_BATCH_LOG',
                     'ATLAS_QWEN4EXP_PREFILL_MOE_BF16', 'ATLAS_QWEN4EXP_PREFILL_BF16_PROJ',
                     'ATLAS_QWEN4EXP_SNAPSHOT_SLOTS', 'ATLAS_QWEN4EXP_PC_BRANCH', 'ATLAS_QWEN4EXP_DENSE_CKPT',
                     'ATLAS_GLM_PC_BRANCH',
                     'ATLAS_MTP_STEP_TRACE', 'ATLAS_MTP_ACCEPT_DEBUG', 'ATLAS_PREFILL_HOST_TIMING',
                     'ATLAS_GLM_WARM_TRACE', 'ATLAS_QWEN4EXP_MOE_ROUTE_DUMP', 'ATLAS_QWEN4EXP_PREFILL_GDN_DV',
                     # The reference engine has no output heuristics: they stay off.
                     'ATLAS_CONTENT_LOOP_WATCHDOG', 'ATLAS_CONTENT_LOOP_MIN_REPEATS', 'ATLAS_LOOP_STEER',
                     # Removed engine switch (the router is BF16 everywhere).
                     'ATLAS_QWEN4EXP_MTP_BF16_ROUTER')
        for name in PROFILES:
            env = load_profile(name)['environment']
            with self.subTest(profile=name):
                for key in exact:
                    self.assertEqual(env.get(key), '1', key)
                self.assertEqual(env.get('ATLAS_QWEN4EXP_MTP_DEPTH'), '13')
                self.assertEqual(env.get('ATLAS_MTP_MAX_SEQS'), '8')
                self.assertEqual(env.get('ATLAS_RDMA_ONESHOT_MAX'), '8388544')
                self.assertEqual(env.get('ATLAS_RDMA_ONESHOT_STRIPE_MIN'), '16384')
                self.assertEqual(env.get('ATLAS_RDMA_PAIR_SPIN_US'), '30000')
                self.assertEqual(env.get('ATLAS_PREFIX_SUBBLOCK'), '0')
                self.assertEqual(env.get('ATLAS_PLE_CACHE_GB'), '8')
                self.assertEqual(env.get('ATLAS_MTP_DEEP_MIN'), '2')
                self.assertEqual(env.get('ATLAS_MTP_DEEP_WINDOW'), '8')
                self.assertEqual(env.get('ATLAS_MTP_DEEP_THRESHOLDS'), '0.72,0.58,0.30,0.18')
                self.assertEqual(env.get('ATLAS_QWEN4EXP_PREFILL_MULTI_MAX_TOKENS'), '16384')
                self.assertEqual(env.get('ATLAS_QWEN4EXP_SNAPSHOT_AUX_MB'), '1024')
                self.assertEqual(env.get('ATLAS_QWEN4EXP_MTP_CONFIDENCE'), '0.35')
                self.assertEqual(env.get('ATLAS_EP_PROTOCOL'), 'v2')
                # FP4-Local's NVFP4 PLE table is read through a packed copy in
                # the per-node cache start-node.sh mounts at /atlas-ple.
                self.assertEqual(env.get('ATLAS_PLE_PACKED_DIR'), '/atlas-ple')
                for key in held_back:
                    self.assertNotIn(key, env)

    def test_ambient_experiments_cannot_change_qualified_profile(self):
        _, env = serve.launch(dict(self.environment, ATLAS_QWEN4EXP_EXACT_VERIFY='0',
                                   ATLAS_QWEN4EXP_FP8_GDN='1', ATLAS_UNREVIEWED_EXPERIMENT='1'),
                              self.profile)
        self.assertEqual(env['ATLAS_QWEN4EXP_EXACT_VERIFY'], '1')
        self.assertEqual(env['ATLAS_QWEN4EXP_FP8_GDN'], '0')
        self.assertNotIn('ATLAS_UNREVIEWED_EXPERIMENT', env)

    def test_reviewed_operational_flags_survive_ambient_strip(self):
        _, env = serve.launch(dict(self.environment, ATLAS_LOOP_NO_SUPPRESS='1',
                                   ATLAS_LOG_SPIN='1', ATLAS_LOOP_NO_SUPPRESSFOO='1',
                                   ATLAS_UNREVIEWED_EXPERIMENT='1'), self.profile)
        self.assertEqual(env['ATLAS_LOOP_NO_SUPPRESS'], '1')
        self.assertEqual(env['ATLAS_LOG_SPIN'], '1')
        self.assertNotIn('ATLAS_LOOP_NO_SUPPRESSFOO', env)
        self.assertNotIn('ATLAS_UNREVIEWED_EXPERIMENT', env)

    def test_profile_still_overrides_operational_flags(self):
        profile = dict(self.profile, environment=dict(self.profile['environment'],
                       ATLAS_LOOP_NO_SUPPRESS='0', ATLAS_LOG_SPIN='0'))
        _, env = serve.launch(dict(self.environment, ATLAS_LOOP_NO_SUPPRESS='1',
                                   ATLAS_LOG_SPIN='1'), profile)
        self.assertEqual(env['ATLAS_LOOP_NO_SUPPRESS'], '0')
        self.assertEqual(env['ATLAS_LOG_SPIN'], '0')

    def test_modes_reject_legacy_lossy_opt_ins(self):
        for mode in ('strict', 'spark'):
            for value in ('1', 'yes', 'true', '2', ' 1'):
                with self.subTest(mode=mode, value=value), self.assertRaises(ValueError):
                    serve.launch(dict(self.environment, SPARKQWEN_MODE=mode, SPARKQWEN_FP8_GDN=value), self.profile)

    def test_gpu_memory_utilization_override(self):
        argv, _ = serve.launch(dict(self.environment, SPARKQWEN_GPU_MEMORY_UTILIZATION='0.91'), self.profile)
        self.assertIn('--gpu-memory-utilization=0.91', argv)
        self.assertEqual(sum(a.startswith('--gpu-memory-utilization=') for a in argv), 1)
        for good in ('0.70', '0.80'):
            with self.subTest(util=good):
                argv, _ = serve.launch(dict(self.environment, SPARKQWEN_GPU_MEMORY_UTILIZATION=good), self.profile)
                self.assertIn(f'--gpu-memory-utilization={good}', argv)
        for bad in ('0.69', '0.96', '0.99', '1', '0.5', '0.9 ', '0.93x'):
            with self.subTest(util=bad), self.assertRaises(ValueError):
                serve.launch(dict(self.environment, SPARKQWEN_GPU_MEMORY_UTILIZATION=bad), self.profile)

    def test_sidecars_example_override_reaches_the_engine_on_both_ranks(self):
        # The sidecar share must survive launch() too: one
        # --gpu-memory-utilization that replaces the profile's 0.88, equal on
        # both ranks, with the 8x262k size limits intact.
        for rank in ('0', '1'):
            argv, _ = serve.launch(dict(self.environment, NODE_RANK=rank,
                                        SPARKQWEN_GPU_MEMORY_UTILIZATION='0.70'),
                                   load_profile('8x262k'))
            with self.subTest(rank=rank):
                self.assertIn('--gpu-memory-utilization=0.70', argv)
                self.assertNotIn('--gpu-memory-utilization=0.88', argv)
                self.assertEqual(sum(a.startswith('--gpu-memory-utilization=') for a in argv), 1)
                self.assertIn('--max-seq-len=262144', argv)
                self.assertIn('--max-num-seqs=8', argv)

    def test_defaults_stay_at_88_when_the_sidecar_file_is_not_used(self):
        # The default .env.example is unchanged: neither PROFILE nor the
        # utilization override is live there, and the shipped profiles still
        # carry 0.88.
        env_example = (HERE.parent/'.env.example').read_text().splitlines()
        self.assertFalse([l for l in env_example if l.startswith('PROFILE=')])
        self.assertFalse([l for l in env_example if 'GPU_MEMORY_UTILIZATION=' in l
                          and not l.startswith('#')])
        for name in PROFILES:
            argv, _ = serve.launch(self.environment, load_profile(name))
            with self.subTest(profile=name):
                self.assertIn('--gpu-memory-utilization=0.88', argv)

    def test_missing_hca_fails_and_explicit_rails_are_exact(self):
        missing = dict(self.environment)
        missing.pop('FABRIC_HCA', None)
        with self.assertRaises(ValueError):
            serve.launch(missing, self.profile)
        env = dict(self.environment, FABRIC_HCA='rocep1s0f1,roceP2p1s0f1')
        _, result = serve.launch(env, self.profile)
        self.assertEqual(result['ATLAS_RDMA_RAILS'], env['FABRIC_HCA'])
        self.assertEqual(result['NCCL_IB_HCA'], env['FABRIC_HCA'])

    def test_fabric_hca_lists_and_same_port_siblings(self):
        # GB10 attaches its ConnectX-7 through two PCIe domains, so one cable
        # appears as two RDMA devices (domain 0000 and 0002, same bus:dev.fn).
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            pci = root/'pci'
            for dev, addr, state in [('rocep1s0f0', '0000:01:00.0', '4: ACTIVE'),
                                     ('roceP2p1s0f0', '0002:01:00.0', '4: ACTIVE'),
                                     ('rocep1s0f1', '0000:01:00.1', '4: ACTIVE'),
                                     ('roceP2p1s0f1', '0002:01:00.1', '1: DOWN')]:
                (pci/addr).mkdir(parents=True)
                (root/dev/'ports'/'1').mkdir(parents=True)
                (root/dev/'ports'/'1'/'state').write_text(state + '\n')
                (root/dev/'device').symlink_to(pci/addr)
                _rocev2_gid(root/dev)
            self.assertEqual(serve.fabric_hcas('rocep1s0f0', root), ['rocep1s0f0', 'roceP2p1s0f0'])
            self.assertEqual(serve.fabric_hcas('rocep1s0f1', root), ['rocep1s0f1'])
            self.assertEqual(serve.fabric_hcas('rocep1s0f0,roceP2p1s0f0', root),
                             ['rocep1s0f0', 'roceP2p1s0f0'])
            self.assertEqual(serve.fabric_hcas('mlx5_0', root/'missing'), ['mlx5_0'])
        _, env = serve.launch(dict(self.environment, FABRIC_HCA='a0,b1'), self.profile)
        self.assertEqual(env['NCCL_IB_HCA'], 'a0,b1')
        self.assertEqual(env['ATLAS_RDMA_RAILS'], 'a0,b1')
        for bad in ('', 'a0,', 'a0,b1\nX=1', 'a0;b1', 'a0:1', 'a0,a0'):
            with self.subTest(hca=bad), self.assertRaises(ValueError):
                serve.launch(dict(self.environment, FABRIC_HCA=bad), self.profile)

    def test_fabric_hca_skips_a_sibling_without_an_ipv4_rocev2_gid(self):
        # A rail can be ACTIVE while its netdev carries no address, so it has no IPv4
        # RoCE v2 GID and NCCL cannot use it. Fall back to the rail that does have one
        # instead of failing to initialize NCCL after a full weight load.
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            pci = root/'pci'
            for dev, addr in [('rocep1s0f0', '0000:01:00.0'),
                              ('roceP2p1s0f0', '0002:01:00.0')]:
                (pci/addr).mkdir(parents=True)
                (root/dev/'ports'/'1').mkdir(parents=True)
                (root/dev/'ports'/'1'/'state').write_text('4: ACTIVE\n')
                (root/dev/'device').symlink_to(pci/addr)
            _rocev2_gid(root/'rocep1s0f0')
            _link_local_gid(root/'roceP2p1s0f0')
            self.assertEqual(serve.fabric_hcas('rocep1s0f0', root), ['rocep1s0f0'])
            # an explicitly requested rail is never dropped
            self.assertEqual(serve.fabric_hcas('rocep1s0f0,roceP2p1s0f0', root),
                             ['rocep1s0f0', 'roceP2p1s0f0'])

    def test_disk_prefix_cache_is_off_unless_sized(self):
        # Ambient tier variables are dropped like any other ATLAS_* flag.
        for extra in ({}, {'SPARKQWEN_PREFIX_CACHE_GB': ''}, {'SPARKQWEN_PREFIX_CACHE_GB': '0'},
                      {'ATLAS_KV_NVME_DIR': '/tmp/kv', 'ATLAS_KV_NVME_GB': '24', 'ATLAS_SSM_TIER': '1'}):
            _, env = serve.launch(dict(self.environment, **extra), self.profile)
            with self.subTest(extra=extra):
                self.assertEqual([k for k in env if k.startswith(DISK_TIER)], [])

    def test_disk_prefix_cache_splits_the_size_on_both_ranks(self):
        for rank in ('0', '1'):
            _, env = serve.launch(dict(self.environment, NODE_RANK=rank, SPARKQWEN_PREFIX_CACHE_GB='48'),
                                  self.profile)
            self.assertEqual({k: v for k, v in env.items() if k.startswith(DISK_TIER)}, {
                'ATLAS_KV_NVME_DIR': '/prefix-cache/spark/kv', 'ATLAS_KV_NVME_GB': '24',
                'ATLAS_GLM_NVME_FAST': '1', 'ATLAS_SSM_TIER': '1', 'ATLAS_SSM_TIER_UNIFIED': '1',
                'ATLAS_SSM_TIER_SWAP_DIR': '/prefix-cache/spark/ssm', 'ATLAS_SSM_TIER_DISK_GB': '24',
                'ATLAS_SSM_TIER_SLOTS': '2'})
        _, env = serve.launch(dict(self.environment, SPARKQWEN_PREFIX_CACHE_GB='17'), self.profile)
        self.assertEqual((env['ATLAS_KV_NVME_GB'], env['ATLAS_SSM_TIER_DISK_GB']), ('8', '9'))
        for bad in ('15', '101', '048', '48.5', '-48', ' 48', '48\n', 'x'):
            with self.subTest(gb=bad), self.assertRaises(ValueError):
                serve.launch(dict(self.environment, SPARKQWEN_PREFIX_CACHE_GB=bad), self.profile)

    def test_per_node_bootstrap_socket_and_gid_overrides(self):
        # A link netdev can also carry an address the peer reaches only off the
        # link (listed first, so NCCL advertises it). Such a node picks its
        # bootstrap socket interface and RoCE GID itself; rails are unchanged.
        _, env = serve.launch(dict(self.environment, FABRIC_SOCKET_INTERFACE='eno1',
                                   FABRIC_GID_INDEX='5'), self.profile)
        self.assertEqual((env['NCCL_SOCKET_IFNAME'], env['GLOO_SOCKET_IFNAME']), ('eno1', 'eno1'))
        self.assertEqual((env['NCCL_IB_GID_INDEX'], env['ATLAS_RDMA_GID']), ('5', '5'))
        self.assertEqual(env['NCCL_IB_HCA'], 'rocep1s0f0')
        _, env = serve.launch(dict(self.environment, FABRIC_SOCKET_INTERFACE='', FABRIC_GID_INDEX=''),
                              self.profile)
        self.assertEqual((env['NCCL_SOCKET_IFNAME'], env['GLOO_SOCKET_IFNAME']), ('enp1s0f0np0', 'enp1s0f0np0'))
        self.assertNotIn('NCCL_IB_GID_INDEX', env)
        self.assertNotIn('ATLAS_RDMA_GID', env)
        # Only the per-node setting reaches the engine; an ambient pin does not.
        _, env = serve.launch(dict(self.environment, ATLAS_RDMA_GID='3'), self.profile)
        self.assertNotIn('ATLAS_RDMA_GID', env)

    def test_invalid_cluster_configuration_fails_before_process_launch(self):
        for key, value in [('NODE_RANK', '2'), ('MASTER_ADDR', 'not-an-address'),
                           ('MASTER_PORT', '0'), ('FABRIC_INTERFACE', 'eth0\nINJECTED=1'),
                           ('FABRIC_SOCKET_INTERFACE', 'eth0\nINJECTED=1'), ('FABRIC_SOCKET_INTERFACE', '^eth0'),
                           ('FABRIC_GID_INDEX', '256'), ('FABRIC_GID_INDEX', '05'), ('FABRIC_GID_INDEX', 'x'),
                           ('MODEL_PATH', 'relative'), ('SERVED_MODEL_NAME', 'bad\nname')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                serve.launch(dict(self.environment, **{key: value}), self.profile)


class StartNode(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        repo = json.loads((HERE/'checkpoint.json').read_text())['repository']
        self.checkpoint = self.root/'models'/repo.replace('/', '--')
        self.checkpoint.mkdir(parents=True)
        for name in ('config.json', 'model.safetensors.index.json'):
            (self.checkpoint/name).touch()
        self.sysfs = self.root/'sysfs'
        (self.sysfs/'rocep1s0f0/device/net/enp1s0f0np0').mkdir(parents=True)
        (self.sysfs/'rocep1s0f0/ports/1').mkdir(parents=True)
        (self.sysfs/'rocep1s0f0/ports/1/state').write_text('4: ACTIVE')
        self.bin = self.root/'bin'
        self.bin.mkdir()
        # A recording docker; stat and df report ext4 and 100 GiB free unless told otherwise.
        for tool, body in (('docker', f'echo "$*" >> {self.root}/docker.log'),
                           ('stat', 'echo "${FSTYPE:-ext2/ext3}"'),
                           ('df', 'echo "Filesystem 1024-blocks Used Available Capacity Mounted"; '
                                  'echo "disk 0 0 ${FREE_KB:-104857600} 0 /"')):
            (self.bin/tool).write_text(f'#!/bin/sh\n{body}\n')
            (self.bin/tool).chmod(0o755)

    def start(self, rank, *extra, **fake):
        log = self.root/'docker.log'
        log.unlink(missing_ok=True)
        run = subprocess.run(
            ['bash', str(HERE/'start-node.sh'), '--rank', rank, '--leader-address', '192.0.2.1',
             '--model-root', str(self.root/'models'), '--image', 'img', '--fabric-interface', 'enp1s0f0np0',
             '--cuda-cache', str(self.root/'cuda'), '--ple-cache', str(self.root/'ple'), *extra],
            capture_output=True, text=True, env=dict(os.environ, PATH=f'{self.bin}:{os.environ["PATH"]}',
                                                     FABRIC_SYSFS=str(self.sysfs), NET_SYSFS=str(self.root/'net'), **fake))
        lines = log.read_text().splitlines() if log.exists() else []
        return run, [line for line in lines if line.startswith('run ')]

    def test_both_ranks_start_the_checkpoint_read_only_with_a_memory_cap(self):
        ckpt = self.checkpoint.resolve()
        for rank in ('0', '1'):
            run, docker_run = self.start(rank)
            with self.subTest(rank=rank):
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual(len(docker_run), 1)
                cmd = docker_run[0]
                self.assertIn(f'--name atlas-sparkqwen-rank{rank} ', cmd)
                self.assertIn('--memory 114g ', cmd)
                self.assertIn(f'--mount type=bind,src={ckpt},dst={ckpt},readonly ', cmd)
                self.assertIn(f'-e MODEL_PATH={ckpt} ', cmd)
                # The packed PLE n-gram table is written once per node and kept.
                self.assertIn(f'--mount type=bind,src={(self.root/"ple").resolve()},dst=/atlas-ple ', cmd)
                self.assertTrue((self.root/'ple').is_dir())
                self.assertIn(f'-e NODE_RANK={rank} ', cmd)
                self.assertIn('-e SPARKQWEN_PROFILE=8x262k ', cmd)
                self.assertIn('-e SPARKQWEN_MODE=spark ', cmd)
                self.assertNotIn('SPARKQWEN_FP8_GDN', cmd)
                self.assertNotIn('QSA_TC2R', cmd)
                self.assertTrue(cmd.endswith(' img'))

    def test_bootstrap_overrides_reach_the_container(self):
        (self.root/'net'/'eno1').mkdir(parents=True)
        run, docker_run = self.start('1', '--socket-interface', 'eno1', '--gid-index', '5')
        self.assertEqual(run.returncode, 0, run.stderr)
        for item in ('-e FABRIC_INTERFACE=enp1s0f0np0 ', '-e FABRIC_SOCKET_INTERFACE=eno1 ',
                     '-e FABRIC_GID_INDEX=5 ', '-e NCCL_SOCKET_IFNAME=eno1 ', '-e GLOO_SOCKET_IFNAME=eno1 '):
            self.assertIn(item, docker_run[0])
        run, docker_run = self.start('1')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn('-e NCCL_SOCKET_IFNAME=enp1s0f0np0 ', docker_run[0])
        self.assertIn('-e FABRIC_SOCKET_INTERFACE=enp1s0f0np0 ', docker_run[0])
        self.assertNotIn('GID', docker_run[0])

    def test_bad_bootstrap_overrides_fail_before_container_mutation(self):
        (self.root/'net'/'eno1').mkdir(parents=True)
        for extra in (['--socket-interface', 'eno9'], ['--socket-interface', 'eno1 x'],
                      ['--socket-interface', ''], ['--gid-index', '256'], ['--gid-index', '05'],
                      ['--gid-index', 'x'], ['--gid-index', '']):
            with self.subTest(extra=extra):
                run, _ = self.start('0', *extra)
                self.assertNotEqual(run.returncode, 0)
                self.assertFalse((self.root/'docker.log').exists(), 'validation must precede docker rm')

    def test_invalid_modes_and_lossy_switch_fail_before_container_mutation(self):
        for args in [('--mode', 'fast'), ('--mode', ''), ('--fp8-gdn',)]:
            run, commands = self.start('0', *args)
            self.assertNotEqual(run.returncode, 0)
            self.assertEqual(commands, [])
            log = self.root/'docker.log'
            self.assertFalse(log.exists(), 'validation must precede docker rm')

    def test_invalid_utilization_never_removes_a_running_rank(self):
        for value in ('0.69', '0.96', '0.9', '1.00', 'nan', '0.88\n'):
            with self.subTest(value=value):
                run, _ = self.start('0', '--gpu-memory-utilization', value)
                self.assertNotEqual(run.returncode, 0)
                self.assertFalse((self.root/'docker.log').exists(), 'validation must precede docker rm')

    def test_default_checkpoint_is_the_pinned_one_and_can_be_overridden(self):
        # start.sh passes the pinned checkpoint's directory; the default, used
        # when start-node.sh runs by hand, names the same pin.
        text = (HERE/'start-node.sh').read_text()
        self.assertIn(f'checkpoint_name={self.checkpoint.name}\n', text)
        old = self.root/'models'/'nvidia--Qwen3.8-Flash-Next-NVFP4'
        old.mkdir()
        for name in ('config.json', 'model.safetensors.index.json'):
            (old/name).touch()
        run, docker_run = self.start('0', '--checkpoint', old.name)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn(f'-e MODEL_PATH={old.resolve()} ', docker_run[0])
        for bad in ('../models', 'a/b', ''):
            run, docker_run = self.start('0', '--checkpoint', bad)
            with self.subTest(bad=bad):
                self.assertNotEqual(run.returncode, 0)
                self.assertEqual(docker_run, [])

    def test_opt_ins_and_profile_reach_the_container(self):
        run, docker_run = self.start('0', '--mode', 'spark', '--profile', '4x262k',
                                     '--gpu-memory-utilization', '0.90')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn('-e SPARKQWEN_MODE=spark ', docker_run[0])
        self.assertIn('-e SPARKQWEN_PROFILE=4x262k ', docker_run[0])
        self.assertIn('-e SPARKQWEN_GPU_MEMORY_UTILIZATION=0.90 ', docker_run[0])

    def test_sidecars_example_reaches_both_ranks_with_a_matching_share(self):
        # Both ranks use the same profile, including its memory and host-cache budgets.
        sidecars = [line for line in (HERE.parent/'.env.sidecars.example').read_text().splitlines()
                    if line and not line.startswith('#')]
        self.assertEqual(sidecars, ['WORKER=you@worker.example', 'PROFILE=saver-8x262k', 'MODE=spark'])
        for rank in ('0', '1'):
            run, docker_run = self.start(rank, '--profile', 'saver-8x262k')
            self.assertEqual(run.returncode, 0, run.stderr)
            with self.subTest(rank=rank):
                self.assertIn('-e SPARKQWEN_PROFILE=saver-8x262k ', docker_run[0])
                self.assertNotIn('SPARKQWEN_GPU_MEMORY_UTILIZATION=', docker_run[0])

    def test_prefix_cache_dir_mounts_a_disk_on_both_ranks(self):
        run, docker_run = self.start('0')
        self.assertNotIn('prefix-cache', docker_run[0])
        cache = self.root/'nvme'
        for rank in ('0', '1'):
            run, docker_run = self.start(rank, '--prefix-cache-dir', str(cache))
            with self.subTest(rank=rank):
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertIn(f'--mount type=bind,src={cache.resolve()},dst=/prefix-cache ', docker_run[0])
                self.assertIn('-e SPARKQWEN_PREFIX_CACHE_GB=48 ', docker_run[0])
                self.assertTrue((cache/'spark'/'kv').is_dir() and (cache/'spark'/'ssm').is_dir())
        run, docker_run = self.start('1', '--prefix-cache-dir', str(cache), '--prefix-cache-gb', '100')
        self.assertIn('-e SPARKQWEN_PREFIX_CACHE_GB=100 ', docker_run[0])
        for extra in (['--prefix-cache-dir', 'relative/nvme'], ['--prefix-cache-dir', f'{cache},readonly'],
                      ['--prefix-cache-gb', '48'], ['--prefix-cache-dir', str(cache), '--prefix-cache-gb', '8'],
                      ['--prefix-cache-dir', str(cache), '--prefix-cache-gb', '101']):
            run, docker_run = self.start('0', *extra)
            with self.subTest(extra=extra):
                self.assertNotEqual(run.returncode, 0)
                self.assertEqual(docker_run, [])
                self.assertFalse((self.root/'docker.log').exists(), 'invalid cache must not stop a container')
                self.assertIn('prefix-cache', run.stderr)
        for fake in ({'FSTYPE': 'tmpfs'}, {'FSTYPE': 'overlayfs'}, {'FREE_KB': str(47 * 1048576)}):
            run, docker_run = self.start('0', '--prefix-cache-dir', str(cache), **fake)
            with self.subTest(fake=fake):
                self.assertNotEqual(run.returncode, 0)
                self.assertEqual(docker_run, [])
                self.assertFalse((self.root/'docker.log').exists(), 'invalid cache must not stop a container')

    def test_refuses_an_incomplete_checkpoint_or_bad_arguments(self):
        (self.checkpoint/'model.safetensors.index.json').unlink()
        run, docker_run = self.start('0')
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('model.safetensors.index.json', run.stderr)
        self.assertEqual(docker_run, [])
        for extra in (['--rank', '2'], ['--profile', 'missing.json'], ['--bogus']):
            run, docker_run = self.start('0', *extra)
            with self.subTest(extra=extra):
                self.assertNotEqual(run.returncode, 0)
                self.assertEqual(docker_run, [])


class EnginePin(unittest.TestCase):
    def setUp(self):
        self.pin = json.loads((HERE/'atlas-source.json').read_text())

    def test_pin_is_whole_or_pending(self):
        pin = self.pin
        self.assertEqual(pin['schema'], 'sparkqwen.atlas-engine-source/v3')
        self.assertEqual(pin['repository'], 'https://github.com/Enntity/atlas.git')
        self.assertEqual((pin['kernel_target'], pin['model_type']), ('qwen3.8-flash-next', 'qwen4_exp'))
        self.assertEqual(pin['branch'], 'feat/qwen38-flash-next-092')
        pending = pin['commit'] == 'PENDING'
        for value in (pin['commit'], pin['tree']):
            # A half-filled pin is a mistake: either the series is cut or it is not.
            self.assertTrue(value == 'PENDING' if pending else SHA.fullmatch(value), value)

    def test_engine_docs_match_source_identity(self):
        pin = self.pin
        docs = (HERE.parent/'docs/ENGINE.md').read_text()
        self.assertIn(f"`{pin['branch']}`", docs)
        self.assertIn(f"`{pin['commit'][:8]}`", docs)
        self.assertIn(f"`{pin['tree'][:8]}`", docs)

    def test_build_refuses_a_pending_pin(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            shutil.copytree(HERE, root/'install', ignore=shutil.ignore_patterns('__pycache__'))
            pin = dict(self.pin, commit='PENDING', tree='PENDING')
            (root/'install'/'atlas-source.json').write_text(json.dumps(pin))
            git = ['git', '-C', str(root), '-c', 'user.name=t', '-c', 'user.email=t@example.invalid']
            subprocess.run(git[:3] + ['init', '-q'], check=True)
            subprocess.run(git + ['add', '-A'], check=True)
            subprocess.run(git + ['commit', '-qm', 'pin'], check=True)
            run = subprocess.run(['bash', str(root/'install'/'build.sh')], capture_output=True, text=True,
                                 env=dict(os.environ, SPARKQWEN_BUILD_DIR=str(root/'cache')))
            self.assertEqual(run.returncode, 2, run.stderr)
            self.assertIn('pins no engine yet', run.stderr)
            self.assertFalse((root/'cache').exists())
            tag = subprocess.run(['bash', str(root/'install'/'build.sh'), '--tag'], capture_output=True,
                                 text=True, check=True).stdout.strip()
            self.assertRegex(tag, r'^ghcr\.io/enntity/atlas-sparkqwen:[0-9a-f]{12}$')


if __name__ == '__main__':
    unittest.main()
