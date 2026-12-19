# 产品出片.py 的离线与本地 mock HTTP 回归测试（只用标准库，不用显卡和 ComfyUI）
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse

根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(根, '工具'))
import 产品出片 as P


class 工作流结构(unittest.TestCase):
    def test_studio_clean不含打戏与动作修复LoRA(self):
        g = P.建产品工作流('studio prompt', ['a.jpg', 'b.jpg'], 配方='studio_clean', 帧数=73, 种子=42, 输出前缀='product_ad/s01', 宽=1664, 高=928)
        self.assertEqual(P.校验工作流(g), [])
        loras = [v['inputs']['lora_name'] for v in g.values() if 'lora_name' in v['inputs']]
        self.assertEqual(len(loras), 1)
        self.assertIn('turbo', loras[0].lower())
        self.assertEqual(g['14']['inputs']['model'], ['6', 0])
        self.assertEqual(g['16']['inputs']['low_res_model'], ['6', 0])
        self.assertEqual(g['16']['inputs']['seed'], 42)
        self.assertEqual(g['11']['inputs']['length'], 73)
        self.assertEqual(g['11']['inputs']['width'], 1664)
        self.assertEqual(g['11']['inputs']['height'], 928)
        self.assertEqual(g['11']['inputs']['ref_images.ref_image_0'], ['20', 0])
        self.assertEqual(g['11']['inputs']['ref_images.ref_image_1'], ['21', 0])
        self.assertEqual(g['20']['inputs']['image'], 'a.jpg')
        self.assertEqual(g['21']['inputs']['image'], 'b.jpg')
        self.assertEqual(g['19']['inputs']['filename_prefix'], 'product_ad/s01')

    def test_group_b只加Motion_Repair不加武打双LoRA(self):
        g = P.建产品工作流('aerial prompt', ['a.jpg', 'b.jpg'], 配方='group_b', 帧数=107, 宽=1280, 高=736)
        self.assertEqual(P.校验工作流(g), [])
        loras = [v['inputs']['lora_name'] for v in g.values() if 'lora_name' in v['inputs']]
        self.assertEqual(len(loras), 2)
        self.assertTrue(any('motion_repair' in x.lower() for x in loras))
        self.assertFalse(any('fight_flow' in x.lower() or 'combat' in x.lower() for x in loras))
        self.assertEqual(g['9']['inputs']['strength_model'], 0.25)
        self.assertEqual(g['14']['inputs']['model'], ['9', 0])
        self.assertEqual(g['16']['inputs']['low_res_model'], ['9', 0])

    def test_非法帧数和尺寸被拦下(self):
        with self.assertRaises(ValueError):
            P.建产品工作流('p', ['a.jpg'], 帧数=100)
        with self.assertRaises(ValueError):
            P.建产品工作流('p', ['a.jpg'], 宽=1000, 高=736)
        with self.assertRaises(ValueError):
            P.建产品工作流('p', [])

    def test_缺失模型文件在提交前被拦下(self):
        g = P.建产品工作流('p', ['a.jpg'], 配方='studio_clean')
        oi = {
            n: {'input': {'required': {}}}
            for n in {v['class_type'] for v in g.values()}
        }
        oi['UNETLoader'] = {'input': {'required': {'unet_name': [['other_model.safetensors']]}}}
        errs, warns = P.核验工作流详情(g, 节点信息=oi)
        self.assertTrue(any('找不到模型文件' in e and 'unet_name' in e for e in errs), errs)
        self.assertTrue(any('未提供候选列表' in w for w in warns), warns)

    def test_配方版本不符被拦下(self):
        # 目录名干扰、非 int8 精度、带或不带下划线的非 V1 动作修复均应按文件名严格判别
        cases_reject = [
            ('加速', 'studio_clean', 'minimax_h3_turbo_v3.safetensors', 'turbo_v4'),
            ('加速', 'studio_clean', 'v4/minimax_h3_turbo_v3.safetensors', 'turbo_v4'),
            ('加速', 'studio_clean', 'minimax_h3_turboV3.safetensors', 'turbo_v4'),
            ('主模型', 'studio_clean', 'minimax_h3_hybrid_fl2va_ref2va_b25-49-fp16.safetensors', 'int8'),
            ('动作修复', 'group_b', 'bunny_Motion_Repair_V3.safetensors', 'Motion_Repair'),
            ('动作修复', 'group_b', 'bunny_Motion_RepairV3.safetensors', 'Motion_Repair'),
            ('动作修复', 'group_b', 'bunny_Motion_Repairv2.safetensors', 'Motion_Repair'),
        ]
        for key, recipe, val, expect in cases_reject:
            with self.subTest(case=val):
                名 = P.挑文件(None)[0]
                名[key] = val
                g = P.建产品工作流('p', ['a.jpg'], 配方=recipe, 模型名=名)
                errs, _ = P.核验工作流详情(g, 节点信息=None, 校验配方=True)
                self.assertTrue(any(expect in e for e in errs), errs)
                # 显式关闭配方校验时放行
                errs_off, _ = P.核验工作流详情(g, 节点信息=None, 校验配方=False)
                self.assertEqual(errs_off, [])

        # 标准别名与带或不带干扰目录的 V1 均应放行
        for mr_val in ('Motion_Repair.safetensors', 'v2/bunny_Motion_Repair_V1.safetensors', 'bunny_Motion_RepairV1.safetensors'):
            with self.subTest(allow=mr_val):
                名 = P.挑文件(None)[0]
                名['动作修复'] = mr_val
                g = P.建产品工作流('p', ['a.jpg'], 配方='group_b', 模型名=名)
                errs, _ = P.核验工作流详情(g, 节点信息=None, 校验配方=True)
                self.assertEqual(errs, [], errs)


class 模拟ComfyUI联调(unittest.TestCase):
    def setUp(self):
        self.state = {
            'uploaded': [],
            'submitted': [],
            'mode': 'success',
            'oi_mode': 'full',
            'polls': 0,
            'queue_polls': 0,
            'mp4_bytes': b'\x00\x00\x00\x18ftypmp42FAKE_MP4_DATA',
        }
        state = self.state
        默认名 = P.挑文件(None)[0]

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send_json(self, obj, code=200):
                b = json.dumps(obj).encode('utf-8')
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                u = urllib.parse.urlparse(self.path)
                if u.path == '/object_info':
                    nodes = {
                        n: {'input': {'required': {}}}
                        for n in (
                            'VAELoader', 'CLIPLoader', 'UNETLoader', 'LoraLoaderBypassModelOnly',
                            'SelfLiftAvatarH3TST', 'LoraLoaderModelOnly', 'LoadImage',
                            'MiniMaxH3ReferenceToVideo', 'ConditioningZeroOut', 'KSamplerSelect',
                            'BasicScheduler', 'H3SigmaRefiner', 'SelfLiftAvatarH3Sampler',
                            'MiniMaxH3AVDecodeT8', 'CreateVideo', 'SaveVideo',
                        )
                    }
                    if state['oi_mode'] == 'full':
                        nodes['UNETLoader']['input']['required']['unet_name'] = [[默认名['主模型']]]
                        nodes['CLIPLoader']['input']['required']['clip_name'] = [[默认名['文本编码']]]
                        nodes['VAELoader']['input']['required']['vae_name'] = [[默认名['视频VAE'], 默认名['音频VAE']]]
                        nodes['LoraLoaderBypassModelOnly']['input']['required']['lora_name'] = [[默认名['加速']]]
                        nodes['LoraLoaderModelOnly']['input']['required']['lora_name'] = [[默认名['动作修复']]]
                        nodes['SelfLiftAvatarH3Sampler']['input']['required']['upscaler_model'] = [[默认名['放大器']]]
                    elif state['oi_mode'] == 'empty_unet':
                        nodes['UNETLoader']['input']['required']['unet_name'] = [[]]
                    elif state['oi_mode'] == 'turbo_v3_only':
                        nodes['UNETLoader']['input']['required']['unet_name'] = [[默认名['主模型']]]
                        nodes['CLIPLoader']['input']['required']['clip_name'] = [[默认名['文本编码']]]
                        nodes['VAELoader']['input']['required']['vae_name'] = [[默认名['视频VAE'], 默认名['音频VAE']]]
                        nodes['LoraLoaderBypassModelOnly']['input']['required']['lora_name'] = [['minimax_h3_turbo_v3.safetensors']]
                        nodes['LoraLoaderModelOnly']['input']['required']['lora_name'] = [[默认名['动作修复']]]
                        nodes['SelfLiftAvatarH3Sampler']['input']['required']['upscaler_model'] = [[默认名['放大器']]]
                    self._send_json(nodes)
                elif u.path == '/queue':
                    state['queue_polls'] += 1
                    if state['mode'] == 'queue_always_530':
                        self.send_response(530)
                        self.end_headers()
                        self.wfile.write(b'queue 530')
                    elif state['mode'] == 'queue_flaky_then_ok' and state['queue_polls'] == 1:
                        self.send_response(530)
                        self.end_headers()
                        self.wfile.write(b'queue hiccup')
                    elif state['mode'] in ('missing', 'timeout'):
                        running = [] if state['mode'] == 'missing' else [['0', 'pid_test_1', {}, {}]]
                        self._send_json({'queue_running': running, 'queue_pending': []})
                    else:
                        self._send_json({'queue_running': [['0', 'pid_test_1', {}, {}]], 'queue_pending': []})
                elif u.path.startswith('/history/'):
                    pid = u.path.rsplit('/', 1)[-1]
                    state['polls'] += 1
                    if state['mode'] in ('slow_body_then_ok', 'slow_530_then_ok') and state['polls'] == 1:
                        self.send_response(530 if state['mode'] == 'slow_530_then_ok' else 200)
                        self.send_header('Content-Type', 'application/json')
                        self.send_header('Content-Length', '2')
                        self.end_headers()
                        time.sleep(0.25)
                        try:
                            self.wfile.write(b'{}')
                        except OSError:
                            pass
                    elif state['mode'] in ('slow_200_always', 'slow_530_always'):
                        self.send_response(530 if state['mode'] == 'slow_530_always' else 200)
                        self.send_header('Content-Type', 'application/json')
                        self.send_header('Content-Length', '2')
                        self.end_headers()
                        time.sleep(0.15)
                        try:
                            self.wfile.write(b'{}')
                        except OSError:
                            pass
                    elif state['mode'] == 'flaky_then_ok' and state['polls'] == 1:
                        self.send_response(530)
                        self.end_headers()
                        self.wfile.write(b'tunnel hiccup')
                    elif state['mode'] in ('success', 'flaky_then_ok', 'slow_body_then_ok', 'slow_530_then_ok') and state['polls'] >= 2:
                        self._send_json({
                            pid: {
                                'status': {'status_str': 'success', 'completed': True},
                                'outputs': {'19': {'videos': [{'filename': 'shot01_00001_.mp4', 'subfolder': 'product_ad', 'type': 'output'}]}},
                            }
                        })
                    elif state['mode'] == 'queue_flaky_then_ok' and state['polls'] >= 3:
                        self._send_json({
                            pid: {
                                'status': {'status_str': 'success', 'completed': True},
                                'outputs': {'19': {'videos': [{'filename': 'shot01_00001_.mp4', 'subfolder': 'product_ad', 'type': 'output'}]}},
                            }
                        })
                    elif state['mode'] == 'error':
                        self._send_json({
                            pid: {
                                'status': {
                                    'status_str': 'error',
                                    'messages': [['execution_error', {'node_id': '16', 'node_type': 'SelfLiftAvatarH3Sampler', 'exception_message': 'OOM test'}]],
                                }
                            }
                        })
                    else:
                        self._send_json({})
                elif u.path == '/view':
                    q = urllib.parse.parse_qs(u.query)
                    if q.get('filename') == ['shot01_00001_.mp4'] and q.get('subfolder') == ['product_ad']:
                        b = state['mp4_bytes']
                        self.send_response(200)
                        self.send_header('Content-Type', 'video/mp4')
                        self.send_header('Content-Length', str(len(b)))
                        self.end_headers()
                        self.wfile.write(b)
                    else:
                        self.send_response(404)
                        self.end_headers()
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                length = int(self.headers.get('Content-Length', '0'))
                raw = self.rfile.read(length)
                if self.path == '/upload/image':
                    idx = len(state['uploaded']) + 1
                    name = f'uploaded_{idx}.jpg'
                    state['uploaded'].append(name)
                    self._send_json({'name': name, 'subfolder': '', 'type': 'input'})
                elif self.path == '/prompt':
                    body = json.loads(raw.decode('utf-8'))
                    state['submitted'].append(body)
                    if state['mode'] == 'node_errors':
                        self._send_json({'node_errors': {'4': {'errors': ['missing model']}}})
                    else:
                        self._send_json({'prompt_id': 'pid_test_1', 'number': 1, 'node_errors': {}})
                else:
                    self.send_response(404)
                    self.end_headers()

        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self.srv.server_address[1]}'
        self.th = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.th.start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def test_上传两图_单层prompt提交_轮询并下载(self):
        with tempfile.TemporaryDirectory() as d:
            img1 = os.path.join(d, 'front.jpg')
            img2 = os.path.join(d, 'dark.jpg')
            with open(img1, 'wb') as f:
                f.write(b'IMG1')
            with open(img2, 'wb') as f:
                f.write(b'IMG2')

            n1 = P.上传参考图(self.url, img1)
            n2 = P.上传参考图(self.url, img2)
            self.assertEqual([n1, n2], ['uploaded_1.jpg', 'uploaded_2.jpg'])

            g = P.建产品工作流('dark studio shot', [n1, n2], 配方='studio_clean', 帧数=73)
            pid = P.提交工作流(self.url, g)
            self.assertEqual(pid, 'pid_test_1')
            # 确认只包了一层 prompt，且绑定了上传返回的图名
            sent = self.state['submitted'][0]
            self.assertIn('prompt', sent)
            self.assertNotIn('prompt', sent['prompt'])
            self.assertEqual(sent['prompt']['20']['inputs']['image'], 'uploaded_1.jpg')
            self.assertEqual(sent['prompt']['21']['inputs']['image'], 'uploaded_2.jpg')

            out_item = P.轮询完成(self.url, pid, 轮询秒=0.01, 最多等分钟=1, 睡=lambda _: None)
            self.assertEqual(out_item['filename'], 'shot01_00001_.mp4')
            self.assertEqual(out_item['subfolder'], 'product_ad')

            # 用临时关闭 ffprobe 的方式直接校验下载字节
            orig_which = P.shutil.which
            P.shutil.which = lambda _: None
            try:
                out_mp4 = os.path.join(d, 'sub', 'shot01.mp4')
                meta = P.下载并核验(self.url, out_item, out_mp4)
                self.assertEqual(meta['bytes'], len(self.state['mp4_bytes']))
                with open(out_mp4, 'rb') as f:
                    self.assertEqual(f.read(), self.state['mp4_bytes'])
            finally:
                P.shutil.which = orig_which

    def test_失败与超时处理(self):
        g = P.建产品工作流('p', ['a.jpg'], 配方='studio_clean')

        self.state['mode'] = 'node_errors'
        with self.assertRaises(RuntimeError) as cm:
            P.提交工作流(self.url, g)
        self.assertIn('节点校验失败', str(cm.exception))

        self.state['mode'] = 'error'
        with self.assertRaises(RuntimeError) as cm:
            P.轮询完成(self.url, 'pid_test_1', 轮询秒=0, 最多等分钟=1, 睡=lambda _: None)
        self.assertIn('OOM test', str(cm.exception))

        self.state['mode'] = 'missing'
        with self.assertRaises(RuntimeError) as cm:
            P.轮询完成(self.url, 'pid_test_1', 轮询秒=0, 最多等分钟=1, 睡=lambda _: None)
        self.assertIn('不在队列', str(cm.exception))

        self.state['mode'] = 'timeout'
        with self.assertRaises(TimeoutError):
            P.轮询完成(self.url, 'pid_test_1', 轮询秒=0.01, 最多等分钟=0.0001, 睡=lambda _: time.sleep(0.01))

    def test_轮询偶发530自动恢复(self):
        self.state['mode'] = 'flaky_then_ok'
        self.state['polls'] = 0
        out = P.轮询完成(self.url, 'pid_test_1', 轮询秒=0, 最多等分钟=1, 睡=lambda _: None)
        self.assertEqual(out['filename'], 'shot01_00001_.mp4')

    def test_历史空且队列持续530触发上限不无限等(self):
        self.state['mode'] = 'queue_always_530'
        self.state['polls'] = 0
        self.state['queue_polls'] = 0
        with self.assertRaises(ConnectionError) as cm:
            P.轮询完成(self.url, 'pid_test_1', 轮询秒=0, 最多等分钟=5, 睡=lambda _: None, 最多连续异常=3)
        self.assertIn('连续 3 次', str(cm.exception))
        self.assertEqual(self.state['queue_polls'], 3)

    def test_队列持续失败未达上限但先触发总时限(self):
        self.state['mode'] = 'queue_always_530'
        now = [0.0]

        def fake_sleep(dt):
            now[0] += dt

        with self.assertRaises(TimeoutError):
            P.轮询完成(self.url, 'pid_test_1', 轮询秒=25, 最多等分钟=1, 睡=fake_sleep, 最多连续异常=10, 时钟=lambda: now[0])
        self.assertLessEqual(now[0], 60.0)

    def test_队列短暂530后恢复成功(self):
        self.state['mode'] = 'queue_flaky_then_ok'
        self.state['polls'] = 0
        self.state['queue_polls'] = 0
        out = P.轮询完成(self.url, 'pid_test_1', 轮询秒=0, 最多等分钟=1, 睡=lambda _: None)
        self.assertEqual(out['filename'], 'shot01_00001_.mp4')

    def test_响应体读取超时重试后恢复(self):
        for mode in ('slow_body_then_ok', 'slow_530_then_ok'):
            with self.subTest(mode=mode):
                self.state['mode'] = mode
                self.state['polls'] = 0
                out = P.轮询完成(self.url, 'pid_test_1', 轮询秒=0, 最多等分钟=1, 睡=lambda _: None, 请求超时秒=0.05)
                self.assertEqual(out['filename'], 'shot01_00001_.mp4')

    def test_200与530持续慢正文均受重试上限和总时限约束(self):
        for mode in ('slow_200_always', 'slow_530_always'):
            with self.subTest(limit_mode=mode):
                self.state['mode'] = mode
                self.state['polls'] = 0
                with self.assertRaises(ConnectionError):
                    P.轮询完成(self.url, 'pid_test_1', 轮询秒=0, 最多等分钟=1, 睡=lambda _: None, 最多连续异常=3, 请求超时秒=0.05)
                self.assertEqual(self.state['polls'], 3)
            with self.subTest(timeout_mode=mode):
                self.state['mode'] = mode
                self.state['polls'] = 0
                with self.assertRaises(TimeoutError):
                    P.轮询完成(self.url, 'pid_test_1', 轮询秒=0, 最多等分钟=0.0015, 睡=lambda _: None, 最多连续异常=10, 请求超时秒=0.05)
                self.assertLess(self.state['polls'], 10)

    def test_缺模型或非标配方在上传前即中止(self):
        with tempfile.TemporaryDirectory() as d:
            pt = os.path.join(d, 'shot01_studio.txt')
            img1 = os.path.join(d, 'front.jpg')
            img2 = os.path.join(d, 'dark.jpg')
            with open(pt, 'w', encoding='utf-8') as f:
                f.write('subject_definitions:\n<Subject 1> drone.\ndetailed_description:\nSingle studio take.\n')
            with open(img1, 'wb') as f:
                f.write(b'IMG1')
            with open(img2, 'wb') as f:
                f.write(b'IMG2')
            out_dir = os.path.join(d, 'out')

            for oi_mode, expect_kw in (('empty_unet', '找不到模型文件'), ('turbo_v3_only', 'turbo_v4')):
                self.state['oi_mode'] = oi_mode
                self.state['uploaded'].clear()
                self.state['submitted'].clear()
                with self.assertRaises(SystemExit) as cm:
                    P.main([
                        pt, '--名字', 'shot01', '--输出', out_dir,
                        '--参考图', img1, img2, '--配方', 'studio_clean',
                        '--帧数', '73', '--url', self.url, '--轮询', '0',
                    ])
                self.assertIn(expect_kw, str(cm.exception))
                self.assertEqual(self.state['uploaded'], [], f'{oi_mode} 校验失败前不应上传参考图')
                self.assertEqual(self.state['submitted'], [], f'{oi_mode} 校验失败前不应提交任务')

    def test_联网命令行全链路上传提交轮询下载(self):
        with tempfile.TemporaryDirectory() as d:
            pt = os.path.join(d, 'shot01_studio.txt')
            img1 = os.path.join(d, 'front.jpg')
            img2 = os.path.join(d, 'dark.jpg')
            with open(pt, 'w', encoding='utf-8') as f:
                f.write('subject_definitions:\n<Subject 1> drone.\ndetailed_description:\nSingle studio take.\n')
            with open(img1, 'wb') as f:
                f.write(b'IMG1')
            with open(img2, 'wb') as f:
                f.write(b'IMG2')
            out_dir = os.path.join(d, 'out')
            orig_which = P.shutil.which
            P.shutil.which = lambda _: None
            try:
                P.main([
                    pt, '--名字', 'shot01', '--输出', out_dir,
                    '--参考图', img1, img2, '--配方', 'studio_clean',
                    '--帧数', '73', '--url', self.url, '--轮询', '0',
                ])
            finally:
                P.shutil.which = orig_which
            self.assertEqual(self.state['uploaded'], ['uploaded_1.jpg', 'uploaded_2.jpg'])
            self.assertEqual(len(self.state['submitted']), 1)
            sent = self.state['submitted'][0]
            self.assertEqual(sent['prompt']['20']['inputs']['image'], 'uploaded_1.jpg')
            self.assertEqual(sent['prompt']['21']['inputs']['image'], 'uploaded_2.jpg')
            with open(os.path.join(out_dir, 'shot01.mp4'), 'rb') as f:
                self.assertEqual(f.read(), self.state['mp4_bytes'])

    def test_命令行只导出不走打戏检查(self):
        with tempfile.TemporaryDirectory() as d:
            pt = os.path.join(d, 'shot01_studio.txt')
            with open(pt, 'w', encoding='utf-8') as f:
                f.write('subject_definitions:\n<Subject 1> drone.\ndetailed_description:\nSingle studio take.\n')
            out_dir = os.path.join(d, 'out')
            r = subprocess.run(
                [sys.executable, os.path.join(根, '工具', '产品出片.py'), pt, '--名字', 'shot01', '--输出', out_dir,
                 '--参考图', 'front.jpg', 'dark.jpg', '--配方', 'studio_clean', '--帧数', '73', '--只导出', '--包prompt'],
                capture_output=True, text=True,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn('跳过打戏检查', r.stdout)
            with open(os.path.join(out_dir, 'shot01_workflow.json'), encoding='utf-8') as f:
                wf = json.load(f)
            self.assertIn('prompt', wf)
            self.assertEqual(wf['prompt']['11']['inputs']['length'], 73)


if __name__ == '__main__':
    unittest.main()
