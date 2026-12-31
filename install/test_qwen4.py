# SPDX-License-Identifier: AGPL-3.0-only
"""CPU checks for the single-Spark Qwen4-35B-A3B variant's launch contract."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('atlas_serve', HERE/'serve.py')
serve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serve)
ROOT = HERE.parent


def profile(name='qwen4'):
    return json.loads((HERE/'profiles'/f'{name}.json').read_text())


def flag(argv, name):
    hits = [a.split('=', 1)[1] for a in argv if a.startswith(name + '=')]
    return hits[0] if len(hits) == 1 else None


class SingleSparkQwen4(unittest.TestCase):
    MODEL = '/models/Enntity--Qwen4-35B-A3B-NVFP4'
    OVERLAY = '/models/ALDRISE--Qwen4-35B-A3B-ALDRISE-SM121'
    DRAFT = '/models/ALDRISE--Qwen4-35B-A3B-ALDRISE-SM121/dspark16_v3_q3'

    def launch(self, profile_name='qwen4', **env):
        base = {'MODEL_PATH': self.MODEL, 'DRAFT_PATH': self.DRAFT}
        if env.get('SPARKQWEN_MODE', 'spark') == 'spark':
            base['QTIP_OVERLAY_PATH'] = self.OVERLAY
        base.update(env)
        return serve.launch(base, profile(profile_name))

    def test_one_rank_on_the_qwen4_kernel_target_without_fabric(self):
        argv, env = self.launch()
        self.assertEqual(argv[0], '/usr/local/bin/spark')
        self.assertEqual(flag(argv, '--kernel-target'), 'qwen4-35b-a3b')
        self.assertEqual(flag(argv, '--model-from-path'), self.MODEL)
        for multi in ('--world-size', '--tp-size', '--ep-size', '--rank', '--master-addr'):
            self.assertFalse(any(a.split('=', 1)[0] == multi for a in argv), multi)
        self.assertFalse(any(k.startswith('NCCL_') or k == 'ATLAS_RDMA_RAILS' for k in env))

    def test_serves_the_api_on_loopback_8893_under_the_qwen4_name(self):
        argv, _ = self.launch()
        self.assertEqual(flag(argv, '--bind'), '127.0.0.1')
        self.assertEqual(flag(argv, '--port'), '8893')
        self.assertEqual(flag(argv, '--model-name'), 'qwen4-35b-a3b-atlas')
        self.assertIn('--tool-guard=on', argv)

    def test_dflash2_drafter_and_bf16_kv(self):
        argv, _ = self.launch()
        self.assertIn('--dflash', argv)
        self.assertEqual(flag(argv, '--draft-model'), self.DRAFT)
        self.assertEqual(flag(argv, '--dflash-gamma'), '16')
        self.assertEqual(flag(argv, '--dflash-window-size'), '2048')
        self.assertEqual(flag(argv, '--max-prefill-tokens'), '32768')
        self.assertNotIn('--speculative', argv)
        self.assertEqual(flag(argv, '--kv-cache-dtype'), 'bf16')
        self.assertIn('--enable-prefix-caching', argv)
        self.assertEqual(flag(argv, '--max-seq-len'), '270336')
        self.assertEqual(flag(argv, '--max-num-seqs'), '32')
        self.assertEqual(flag(argv, '--max-batch-size'), '32')

    def test_spark_and_strict_mode_precision_contract(self):
        # Default (spark): QTIP decode overlay + hot-vocab 1-bit/BF16 lm_head refine + FP4 mHC + FP8 QSA prefill.
        for extra in ({}, {'SPARKQWEN_MODE': 'spark'}):
            with self.subTest(extra=extra):
                argv, env = self.launch(**extra)
                self.assertEqual(env['SPARKQWEN_MODE'], 'spark')
                self.assertEqual(env['ATLAS_QWEN4EXP_BF16_TO_MXFP8'], '1')
                self.assertEqual(env['ATLAS_QWEN4EXP_HC_FP8'], '4')
                self.assertEqual(env['ATLAS_QWEN4EXP_HC_FIN_CL3'], '0')
                self.assertEqual(env['ATLAS_QWEN4EXP_MXFP8_DECODE'], '1')
                self.assertEqual(env['ATLAS_QWEN4EXP_MXFP8_SHARED'], '1')
                self.assertEqual(env['ATLAS_QWEN4EXP_PREFILL_W8A8'], '1')
                self.assertEqual(env['ATLAS_QWEN4EXP_DENSE_DECODE_NVFP4'], 'all')
                self.assertEqual(env['ATLAS_QWEN4EXP_PREFILL_HC_SLAB'], '2048')
                self.assertEqual(env['ATLAS_QSA_PREFILL_FP8'], '1')
                self.assertEqual(env['ATLAS_GDN_CHUNK_TC_FAST'], '1')
                self.assertEqual(env['ATLAS_QWEN4_LMHEAD_1BIT_REFINE'], '1')
                self.assertEqual(env['ATLAS_QWEN4_QTIP_MOE_DIR'], self.OVERLAY)
                self.assertEqual(env['ATLAS_QWEN4_LMHEAD_HOT_VOCAB_FILE'],
                                 f'{self.OVERLAY}/vocab_q4_32768_hot.bin')
                self.assertEqual(env['ATLAS_QWEN4EXP_FP8_GDN'], '0')
                self.assertEqual(env['ATLAS_PREFILL_YIELD_MS'], '1400')
                self.assertIsNone(flag(argv, '--lm-head-dtype'))
                self.assertIsNone(flag(argv, '--attn-proj-dtype'))
        # Strict: zero load-time target requantization (BF16 GDN, BF16 full-attn, BF16 shared, bit-exact Q2 BF16 lm_head).
        argv, env = self.launch(SPARKQWEN_MODE='strict')
        self.assertEqual(env['SPARKQWEN_MODE'], 'strict')
        for key in ('ATLAS_QWEN4EXP_BF16_TO_MXFP8', 'ATLAS_QWEN4EXP_HC_FP8',
                    'ATLAS_QWEN4EXP_MXFP8_DECODE', 'ATLAS_QWEN4EXP_MXFP8_SHARED',
                    'ATLAS_QWEN4EXP_PREFILL_W8A8', 'ATLAS_QWEN4EXP_FP8_GDN',
                    'ATLAS_QSA_PREFILL_FP8', 'ATLAS_GDN_CHUNK_TC_FAST',
                    'ATLAS_QWEN4_ROUTER_PREFILL_TC', 'ATLAS_QWEN4_LMHEAD_1BIT_REFINE'):
            self.assertEqual(env[key], '0', key)
        self.assertEqual(env['ATLAS_QWEN4EXP_HC_FIN_CL3'], '1')
        self.assertEqual(env['ATLAS_QWEN4EXP_LMHEAD_Q2_EXACT'], '1')
        self.assertEqual(env['ATLAS_QWEN4_MOE_W8A8_FUSED_GU'], '1')
        self.assertEqual(env['ATLAS_QWEN4EXP_PREFILL_HC_SLAB'], '512')
        self.assertEqual(env['ATLAS_DECODE_SHARE_MAX_CHUNK'], '6144')
        self.assertNotIn('ATLAS_QWEN4_QTIP_MOE_DIR', env)
        self.assertNotIn('ATLAS_QWEN4_LMHEAD_HOT_VOCAB_FILE', env)
        self.assertEqual(flag(argv, '--attn-proj-dtype'), 'bf16')
        self.assertIsNone(flag(argv, '--lm-head-dtype'))
        # Ambient flags cannot override the selected mode.
        _, env = self.launch(SPARKQWEN_MODE='strict', ATLAS_QWEN4EXP_BF16_TO_MXFP8='1', ATLAS_QWEN4EXP_FP8_GDN='1',
                             ATLAS_QWEN4_LMHEAD_1BIT_REFINE='1')
        self.assertEqual(env['ATLAS_QWEN4EXP_BF16_TO_MXFP8'], '0')
        self.assertEqual(env['ATLAS_QWEN4EXP_FP8_GDN'], '0')
        self.assertEqual(env['ATLAS_QWEN4_LMHEAD_1BIT_REFINE'], '0')
        _, env = self.launch(SPARKQWEN_MODE='spark', ATLAS_QWEN4EXP_BF16_TO_MXFP8='0', ATLAS_QWEN4EXP_HC_FP8='0')
        self.assertEqual(env['ATLAS_QWEN4EXP_BF16_TO_MXFP8'], '1')
        self.assertEqual(env['ATLAS_QWEN4EXP_HC_FP8'], '4')
        for bad in ('', 'fast', 'STRICT', 'spark '):
            with self.subTest(mode=bad), self.assertRaises(ValueError):
                self.launch(SPARKQWEN_MODE=bad)

    def test_strict_keeps_decode_batched_without_multi_sequence_speculation(self):
        settings = {
            'ATLAS_PREFILL_CODISPATCH': '0',
            'ATLAS_QWEN4EXP_PREFILL_MULTI': '0',
            'ATLAS_QWEN4EXP_PREFILL_MULTI_CACHED': '0',
            'ATLAS_DFLASH_BATCH_DEPTH': '2:0',
        }
        for name in ('qwen4', 'qwen4-max', 'qwen4-saver', 'qwen4-swarm'):
            with self.subTest(profile=name):
                defaults = profile(name)['environment']
                argv, strict = self.launch(name, SPARKQWEN_MODE='strict',
                                           ATLAS_DFLASH_BATCH_DEPTH='4:7')
                spark_argv, spark = self.launch(name, SPARKQWEN_MODE='spark')
                for key, value in settings.items():
                    self.assertEqual(strict[key], value, key)
                    self.assertEqual(spark.get(key), defaults.get(key), key)
                self.assertIn('--dflash', argv)
                for key in ('--max-num-seqs', '--max-batch-size', '--dflash-gamma'):
                    self.assertEqual(flag(argv, key), flag(spark_argv, key), key)

    def test_swarm_max_and_saver_profiles(self):
        # qwen4-swarm: 48 live slots x 270K, util 0.90, 96 SSM cache slots, wide spec up to 48.
        argv, env = self.launch('qwen4-swarm')
        self.assertEqual(flag(argv, '--max-num-seqs'), '48')
        self.assertEqual(flag(argv, '--max-batch-size'), '48')
        self.assertEqual(flag(argv, '--max-seq-len'), '270336')
        self.assertEqual(flag(argv, '--gpu-memory-utilization'), '0.90')
        self.assertEqual(flag(argv, '--ssm-cache-slots'), '96')
        self.assertEqual(env['ATLAS_MTP_MAX_SEQS'], '48')
        self.assertEqual(env['ATLAS_QWEN4EXP_WIDE_FAST'], '1')
        self.assertEqual(env['ATLAS_QWEN4EXP_PREFILL_MULTI'], '1')
        # qwen4-max: 4 live slots x 1M native context (no YaRN), util 0.90, display carveout.
        argv, env = self.launch('qwen4-max')
        self.assertEqual(argv[:2], ['/usr/local/bin/spark', 'display-carveout'])
        self.assertEqual(flag(argv, '--max-num-seqs'), '4')
        self.assertEqual(flag(argv, '--max-batch-size'), '4')
        self.assertEqual(flag(argv, '--max-seq-len'), '1048576')
        self.assertEqual(flag(argv, '--gpu-memory-utilization'), '0.90')
        self.assertFalse(any(a.startswith('--qwen-yarn-factor') for a in argv))
        self.assertEqual(env['ATLAS_MTP_MAX_SEQS'], '4')
        self.assertEqual(env['ATLAS_QWEN4EXP_SNAPSHOT_AUX_MB'], '1024')
        # qwen4-saver: 8 live slots x 270K, util 0.65, capped vision pixels.
        argv, env = self.launch('qwen4-saver')
        self.assertEqual(flag(argv, '--max-num-seqs'), '8')
        self.assertEqual(flag(argv, '--max-batch-size'), '8')
        self.assertEqual(flag(argv, '--max-seq-len'), '270336')
        self.assertEqual(flag(argv, '--gpu-memory-utilization'), '0.65')
        self.assertEqual(flag(argv, '--vision-max-pixels'), '1638400')
        self.assertEqual(env['ATLAS_MTP_MAX_SEQS'], '8')

    def test_profile_cannot_hardcode_precision_flags_or_multi_rank(self):
        for extra in (['--world-size=2'], ['--tp-size=2'], ['--kernel-target=qwen3.8-flash-next'],
                      ['--kv-cache-dtype=fp8'], ['--attn-proj-dtype=bf16'], ['--lm-head-dtype=fp8']):
            bad = profile()
            key = extra[0].split('=', 1)[0]
            bad['server_argv'] = [a for a in bad['server_argv'] if a.split('=', 1)[0] != key] + extra
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                serve.launch({'MODEL_PATH': self.MODEL, 'DRAFT_PATH': self.DRAFT}, bad)

    def test_qwen4_profile_must_speculate(self):
        bad = profile()
        bad['server_argv'] = [a for a in bad['server_argv']
                              if a.split('=', 1)[0] not in ('--dflash', '--draft-model', '--dflash-gamma')]
        with self.assertRaises(ValueError):
            serve.launch({'MODEL_PATH': self.MODEL, 'DRAFT_PATH': self.DRAFT}, bad)

    def test_paths_must_be_given_and_absolute(self):
        for bad in ({'DRAFT_PATH': ''}, {'DRAFT_PATH': 'models/draft'}, {'DRAFT_PATH': '/m\n--x'},
                    {'MODEL_PATH': ''}, {'MODEL_PATH': 'models/ckpt'},
                    {'QTIP_OVERLAY_PATH': ''}, {'QTIP_OVERLAY_PATH': 'models/overlay'}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.launch(**bad)

    def test_disk_prefix_cache_is_isolated_between_strict_and_spark_modes(self):
        dirs = {}
        for mode in ('strict', 'spark'):
            _, env = self.launch(SPARKQWEN_MODE=mode, SPARKQWEN_PREFIX_CACHE_GB='48')
            dirs[mode] = (env['ATLAS_KV_NVME_DIR'], env['ATLAS_SSM_TIER_SWAP_DIR'])
            self.assertEqual(dirs[mode], (f'/prefix-cache/qwen4-{mode}/kv', f'/prefix-cache/qwen4-{mode}/ssm'))
            self.assertEqual((env['ATLAS_KV_NVME_GB'], env['ATLAS_SSM_TIER_DISK_GB']), ('24', '24'))
        self.assertFalse(set(dirs['strict']) & set(dirs['spark']))
        _, env_off = self.launch()
        self.assertNotIn('ATLAS_KV_NVME_DIR', env_off)
        with self.assertRaises(ValueError):
            self.launch(SPARKQWEN_PREFIX_CACHE_GB='8')

    def test_display_carveout_memory_share_and_tool_guard_stream(self):
        argv, _ = self.launch(SPARKQWEN_DISPLAY_CARVEOUT='1', SPARKQWEN_GPU_MEMORY_UTILIZATION='0.45',
                              SPARKQWEN_TOOL_GUARD='stream')
        self.assertEqual(argv[:5], ['/usr/local/bin/spark', 'display-carveout',
                         '--lock=/run/lock/sparkglm/display-carveout.lock', '--', '/usr/local/bin/spark'])
        self.assertEqual(flag(argv, '--gpu-memory-utilization'), '0.45')
        self.assertIn('--tool-guard=stream', argv)
        for bad in ({'SPARKQWEN_DISPLAY_CARVEOUT': 'maybe'}, {'SPARKQWEN_GPU_MEMORY_UTILIZATION': '0.39'},
                    {'SPARKQWEN_GPU_MEMORY_UTILIZATION': '0.96'}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.launch(**bad)

    def test_ambient_engine_switches_cannot_change_the_profile(self):
        _, env = self.launch(ATLAS_DFLASH_CONF_WIDTH='1', ATLAS_QWEN4_35B_PDL='0', ATLAS_LOG_LEVEL='debug')
        self.assertEqual(env['ATLAS_DFLASH_CONF_WIDTH'], '0')
        self.assertEqual(env['ATLAS_QWEN4_35B_PDL'], '1')
        self.assertEqual(env['ATLAS_LOG_LEVEL'], 'debug')

    def test_profile_carries_the_measured_gb10_levers(self):
        env = profile()['environment']
        for lever in ('ATLAS_BF16_GEMM_CUTLASS', 'ATLAS_GDN_CHUNK_TC', 'ATLAS_PLE_RESIDENT',
                      'ATLAS_QSA_SCORE_TC', 'ATLAS_QSA_PREFILL_FAST', 'ATLAS_QWEN4EXP_PREFILL_QSA_LEAN',
                      'ATLAS_QWEN4EXP_PREFILL_W4A4', 'ATLAS_QWEN4EXP_PREFILL_HOST_IDS',
                      'ATLAS_QWEN4EXP_MOE_TC', 'ATLAS_QWEN4EXP_HC_MMA', 'ATLAS_QWEN4EXP_DECODE_GRAPH',
                      'ATLAS_QWEN4EXP_DECODE_GRAPH_WIDE', 'ATLAS_QWEN4EXP_BF16_M32', 'ATLAS_SKINNY_MMA',
                      'ATLAS_SKINNY_FAST', 'ATLAS_QWEN4_35B_PDL', 'ATLAS_QWEN4EXP_EXACT_VERIFY',
                      'ATLAS_QWEN4EXP_EXACT_DEFER', 'ATLAS_DSPARK16_CONF_M', 'ATLAS_DFLASH_COPY_DRAFTS',
                      'ATLAS_DFLASH_COPY_SKIP_PROPOSE', 'ATLAS_EXACT_DIRECT', 'ATLAS_MARCONI_EXACT',
                      'ATLAS_DFLASH_NVFP4_TC', 'ATLAS_DFLASH_CTX_NVFP4',
                      'ATLAS_DFLASH_HEAD_TGEMM', 'ATLAS_DFLASH_SPEC_THINK',
                      'ATLAS_STRICT_SPEC', 'ATLAS_VERIFY_PICK_PAR', 'ATLAS_MTP_GATE_FORCE',
                      'ATLAS_PREFILL_QUEUE_FIRST_CHUNK', 'ATLAS_PREFILL_BURST',
                      'ATLAS_QWEN4EXP_WIDE_FAST', 'ATLAS_QWEN4EXP_PREFILL_ROWINV',
                      'ATLAS_QWEN4EXP_PREFILL_MULTI', 'ATLAS_QWEN4EXP_PREFILL_MULTI_CACHED',
                      'ATLAS_QWEN4EXP_PREFILL_MIDCHUNK_CKPT'):
            self.assertEqual(env.get(lever), '1', lever)
        self.assertEqual(env.get('ATLAS_PREFILL_SRPT'), '0')
        self.assertEqual(env.get('ATLAS_DFLASH_CONF_WIDTH'), '0')
        self.assertEqual(env.get('ATLAS_DECODE_TIME_SHARE'), '0.05')
        self.assertEqual(env.get('ATLAS_DECODE_SHARE_MAX_CHUNK'), '10240')
        self.assertEqual(env.get('ATLAS_DFLASH_SKINNY_MAX_M'), '64')
        self.assertEqual(env.get('ATLAS_DFLASH_BATCH_DEPTH'), '2:5,4:3,8:3,16:2,32:1,48:1')
        self.assertEqual(env.get('ATLAS_DFLASH_CONV_TWIN'), 'nvfp4')
        self.assertEqual(env.get('ATLAS_MTP_MAX_SEQS'), '32')
        # Mode selects precision in serve.py; base profiles must not hardcode it.
        for key in ('ATLAS_QWEN4EXP_BF16_TO_MXFP8', 'ATLAS_QWEN4EXP_FP8_GDN',
                    'ATLAS_QWEN4EXP_HC_FP8', 'ATLAS_QWEN4EXP_HC_FIN_CL3',
                    'ATLAS_QWEN4EXP_MXFP8_DECODE', 'ATLAS_QWEN4EXP_MXFP8_SHARED',
                    'ATLAS_QWEN4EXP_PREFILL_W8A8', 'ATLAS_QWEN4EXP_PREFILL_HC_SLAB',
                    'ATLAS_QWEN4_LMHEAD_1BIT_REFINE', 'ATLAS_QWEN4EXP_LMHEAD_Q2_EXACT'):
            self.assertNotIn(key, env, key)
        # TC2 lean / qsa_attn_gqa8 prefill beat TC3 QSA prefill on GB10; keep TC3 off.
        self.assertNotIn('ATLAS_QSA_ATTN_TC3', env)

    def test_build_tags_the_qwen4_image_separately(self):
        tag = lambda **e: subprocess.run([str(HERE/'build.sh'), '--tag'], capture_output=True, text=True,
                                         env={**os.environ, **e}, check=True).stdout.strip()
        pair, qwen4 = tag(), tag(SPARKQWEN_MODEL='qwen4')
        self.assertEqual(qwen4, pair + '-qwen4')

    def test_qwen4_engine_pin_is_whole_and_matches_docs(self):
        pin = json.loads((HERE/'atlas-source-qwen4.json').read_text())
        self.assertEqual(pin['schema'], 'sparkqwen.atlas-engine-source/v3')
        self.assertEqual(pin['repository'], 'https://github.com/Enntity/atlas.git')
        self.assertRegex(pin['commit'], r'^[0-9a-f]{40}$')
        self.assertRegex(pin['tree'], r'^[0-9a-f]{40}$')
        self.assertEqual(pin['kernel_target'], 'qwen4-35b-a3b')
        self.assertEqual(pin['model_type'], 'qwen4_exp')
        build = (HERE/'build.sh').read_text()
        self.assertIn('pin=atlas-source-qwen4.json', build)
        docs = (ROOT/'docs'/'ENGINE.md').read_text()
        self.assertIn(f"`{pin['branch']}`", docs)
        self.assertIn(f"`{pin['commit'][:8]}`", docs)
        self.assertIn(f"`{pin['tree'][:8]}`", docs)

    def test_qwen4_checkpoint_pin_and_attribution(self):
        pin = json.loads((HERE/'checkpoint-qwen4.json').read_text())
        self.assertEqual(pin['repository'], 'Enntity/Qwen4-35B-A3B-NVFP4')
        self.assertEqual(pin['revision'], '1b897f6298f069b4c738eed6fb00499cdb82ea90')
        self.assertEqual(pin['base_model'], 'Qwen/Qwen4-35B-A3B')
        self.assertEqual(pin['license'], 'apache-2.0')
        self.assertEqual(pin['served_model_name'], 'qwen4-35b-a3b-atlas')
        strict_pin = pin['strict']
        self.assertEqual(strict_pin['repository'], 'Qwen/Qwen4-35B-A3B-FP8')
        self.assertEqual(strict_pin['revision'], '4d35041fcd017a5608bd83bb65388757919d029c')
        self.assertEqual(strict_pin['license'], 'apache-2.0')
        draft = pin['draft']
        self.assertEqual(draft['repository'], 'ALDRISE/Qwen4-35B-A3B-ALDRISE-SM121')
        self.assertEqual(draft['revision'], 'e4a1629fd7a50695edf74bf4dc8bcd7e9c7a8a06')
        self.assertEqual(draft['subdir'], 'dspark16_v3_q3')
        self.assertEqual(draft['gamma'], 16)
        self.assertEqual(draft['license'], 'apache-2.0')
        overlay = pin['spark_overlay']
        self.assertEqual(overlay['repository'], 'ALDRISE/Qwen4-35B-A3B-ALDRISE-SM121')
        self.assertEqual(overlay['revision'], 'e4a1629fd7a50695edf74bf4dc8bcd7e9c7a8a06')
        self.assertEqual(overlay['license'], 'apache-2.0')
        for doc in ('NOTICE', 'docs/LICENSING.md', 'README.md'):
            text = ' '.join((ROOT/doc).read_text().split())
            with self.subTest(doc=doc):
                self.assertIn('Enntity/Qwen4-35B-A3B-NVFP4', text)
                self.assertIn('Qwen/Qwen4-35B-A3B-FP8', text)
                self.assertIn('ALDRISE/Qwen4-35B-A3B-ALDRISE-SM121', text)
                self.assertIn('Qwen/Qwen4-35B-A3B', text)
                self.assertRegex(text, r'Apache(-2\.0| License 2\.0)')
        notice = (ROOT/'NOTICE').read_text()
        self.assertIn(pin['revision'], notice)
        self.assertIn(strict_pin['revision'], notice)
        self.assertIn(draft['revision'], notice)

    def test_start_qwen4_status_and_mode_validation(self):
        with tempfile.TemporaryDirectory() as root:
            base = {k: v for k, v in os.environ.items()
                    if k not in ('MODE', 'PROFILE', 'GPU_MEMORY_UTILIZATION')}
            env = {**base, 'IMAGE': 'sparkqwen:test-qwen4', 'MODEL_ROOT': root}
            default = subprocess.run(['bash', str(HERE/'start-qwen4.sh'), 'status'],
                                     capture_output=True, text=True, env=env)
            self.assertEqual(default.returncode, 0, default.stderr)
            self.assertIn('Enntity/Qwen4-35B-A3B-NVFP4 @ 1b897f6298f069b4c738eed6fb00499cdb82ea90'
                          ' as qwen4-35b-a3b-atlas (mode spark)', default.stdout)
            self.assertIn('ALDRISE/Qwen4-35B-A3B-ALDRISE-SM121 @ e4a1629fd7a50695edf74bf4dc8bcd7e9c7a8a06'
                          ' (dspark16_v3_q3)', default.stdout)
            self.assertIn('overlay    ALDRISE/Qwen4-35B-A3B-ALDRISE-SM121 @ e4a1629fd7a50695edf74bf4dc8bcd7e9c7a8a06',
                          default.stdout)
            strict = subprocess.run(['bash', str(HERE/'start-qwen4.sh'), '--mode', 'strict', 'status'],
                                    capture_output=True, text=True, env=env)
            self.assertEqual(strict.returncode, 0, strict.stderr)
            self.assertIn('Qwen/Qwen4-35B-A3B-FP8 @ 4d35041fcd017a5608bd83bb65388757919d029c'
                          ' as qwen4-35b-a3b-atlas (mode strict)', strict.stdout)
            self.assertNotIn('overlay    ', strict.stdout)
            bad = subprocess.run(['bash', str(HERE/'start-qwen4.sh'), '--mode', 'bogus', 'up'],
                                 capture_output=True, text=True, env=env)
            self.assertEqual(bad.returncode, 2)
            self.assertIn('--mode must be strict or spark', bad.stderr)


if __name__ == '__main__':
    unittest.main()
