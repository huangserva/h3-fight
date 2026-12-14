# 只造短音频、假切点和纯色片，不用真实素材。
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

工具 = Path(__file__).resolve().parents[1] / '工具'
sys.path.insert(0, str(工具))
有数组 = importlib.util.find_spec('numpy') is not None
if 有数组:
    import numpy as np
    import 精准卡点 as 卡点


def 造鼓(频率=65, 采样率=48000):
    音 = np.zeros(采样率 * 4)
    t = np.arange(采样率 // 5) / 采样率
    for 秒, 强度 in [(0.50, 0.45), (0.94, 0.6), (2.0, 0.95), (2.55, 0.45)]:
        i = round(秒 * 采样率)
        音[i:i + len(t)] = 强度 * np.sin(2 * np.pi * 频率 * t) * np.exp(-10 * t)
    return 音


@unittest.skipUnless(有数组, '要 numpy')
class 重鼓(unittest.TestCase):
    def test_非等距重鼓和抽空后的强拍(self):
        _, 点 = 卡点.找鼓(造鼓())
        np.testing.assert_allclose([p.秒 for p in 点], [0.5, 0.94, 2, 2.55], atol=0.003)
        self.assertEqual(卡点.强落点(点), 点[2])
        self.assertTrue(1.0 < 点[2].谷起 < 1.25)
        self.assertEqual([p.谷起 for p in 点 if p != 点[2]], [None] * 3)

    def test_静音和高音不冒充重鼓(self):
        for 音 in [np.zeros(48000), 造鼓(1000)]:
            with self.assertRaisesRegex(ValueError, '低频重鼓'):
                卡点.找鼓(音)

    def test_第一刀选最近就接不上第二刀(self):
        点 = [卡点.鼓点(t, 0.5, 0.2) for t in (0.8, 1.0, 1.5)]
        排法 = 卡点.排([0, 24, 48, 72], 24, 点, 0, 3)
        self.assertEqual([s.帧 for s in 排法], [19, 36])
        self.assertEqual([s.裁 for s in 排法], [2, 4])
        self.assertAlmostEqual(排法[1].倍速, 20 / 17)
        self.assertAlmostEqual(排法[0].误差, -1000 / 120)

    def test_锁大招也不能越过帧误差和歌尾(self):
        点 = [卡点.鼓点(1, 0.4, 0.3), 卡点.鼓点(1.125, 0.9, 0.8)]
        for 歌长, 起点 in [(2, 0), (3, 0.0205)]:
            with self.assertRaises(ValueError):
                卡点.排([0, 25, 49], 24, 点, 起点, 歌长, 大招=1)
        self.assertEqual(卡点.排([0, 25, 49], 24, 点, 0, 3, 大招=1)[0].帧, 27)

    def test_换乐段后大招仍锁原曲的强拍(self):
        点 = [卡点.鼓点(3, 0.4, 0.3), 卡点.鼓点(4, 0.9, 0.8, 3.2)]
        排法 = 卡点.排([0, 24, 48, 72], 24, 点, 2, 5, 大招=2)
        self.assertEqual([(s.帧, s.鼓.秒) for s in 排法], [(24, 3), (48, 4)])
        with self.assertRaises(ValueError):
            卡点.排([0, 24, 48, 72], 24, 点, 2, 5, 大招=1)

    @unittest.skipUnless(shutil.which('ffmpeg') and importlib.util.find_spec('cv2')
                         and importlib.util.find_spec('PIL'), '要 ffmpeg、opencv、Pillow')
    def test_从纯色母片和非48k配乐出图(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as d:
            片, 歌, 图 = [Path(d) / 名 for 名 in ('母片.mp4', '鼓.wav', '对比.png')]
            with wave.open(str(歌), 'wb') as w:
                w.setparams((1, 2, 44100, 0, 'NONE', ''))
                w.writeframes((造鼓(采样率=44100) * 32767).astype('<i2').tobytes())
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            'color=red:s=96x64:r=24:d=1[a];'
                            'color=blue:s=96x64:r=24:d=1[b];color=white:s=96x64:r=24:d=1[c];'
                            '[a][b][c]concat=n=3:v=1:a=0', '-c:v', 'mpeg4', str(片)], check=True)
            self.assertEqual(len(卡点.读歌(歌)), 192000)
            self.assertEqual(卡点.读片(片, None)[1], [0, 24, 48, 72])
            subprocess.run([sys.executable, str(工具 / '精准卡点.py'), str(片), str(歌),
                            '--大招', '2', '--输出', str(图)], check=True)
            with Image.open(图) as im:
                self.assertEqual(im.format, 'PNG')
                im.verify()
