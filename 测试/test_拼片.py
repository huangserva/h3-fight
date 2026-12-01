# 拼片.py 的测试：拼片表读法、四种接法的时长和字幕换算、样例拼片表能读。
# 时长和字幕换算只用标准库；真拼一次要 ffmpeg，缺了就跳过。
# 用法：python3 -m unittest discover -s 测试 -v
import glob, os, shutil, subprocess, sys, tempfile, unittest

根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(根, '工具'))
import 拼片

F = 1 / 24
有ffmpeg = bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))


def 写表(目录, 内容):
    p = os.path.join(目录, '拼片表.txt')
    open(p, 'w', encoding='utf-8').write(内容)
    return p


class 换算(unittest.TestCase):
    def test_四种接法的起点和字幕(self):
        段 = [('a.mp4', '首', [(1.0, 2.0, '一')]), ('b.mp4', '接', [(1.0, 2.0, '二')]),
             ('c.mp4', '叠', [(1.0, 2.0, '三')]), ('d.mp4', '切', [(1.0, 2.0, '四')])]
        _, _, 字幕, 明细, 长 = 拼片.排(段, [24, 24, 24, 24], 0.5)
        起 = [round(x[2], 4) for x in 明细]
        # 首 1 秒；接 去 1 帧 → 23 帧；叠 从总长减 0.5 秒开始、也去 1 帧；切 整段
        self.assertEqual(起, [0.0, 1.0, round(1 + 23 * F - 0.5, 4), round(1 + 23 * F - 0.5 + 23 * F, 4)])
        self.assertAlmostEqual(长, 1 + 23 * F - 0.5 + 23 * F + 1, places=6)
        # 去了头的段，段内时间要扣回那一帧
        self.assertEqual(字幕[0], (1.0, 2.0, '一'))
        self.assertEqual(字幕[1], (round(1.0 - F + 1, 2), round(1.0 - F + 2, 2), '二'))
        self.assertEqual(字幕[3], (round(起[3] + 1, 2), round(起[3] + 2, 2), '四'))

    def test_拼片表的读法和报错(self):
        with tempfile.TemporaryDirectory() as d:
            段 = 拼片.读表(写表(d, '# 注释\n\na.mp4 首 1 2 你好 | 2.5 3 再见\nb.mp4 接\n'))
            self.assertEqual(段, [('a.mp4', '首', [(1.0, 2.0, '你好'), (2.5, 3.0, '再见')]), ('b.mp4', '接', [])])
            for 坏 in ('a.mp4 接\n', 'a.mp4 首\nb.mp4 首\n', 'a.mp4 首\nb.mp4 拼\n', 'a.mp4 首 1 你好\n'):
                with self.assertRaises(SystemExit, msg=坏):
                    拼片.读表(写表(d, 坏))

    def test_样例的拼片表都能读(self):
        表 = glob.glob(os.path.join(根, '样例', '*', '*', '拼片表*.txt'))
        self.assertTrue(表)
        for p in 表:
            段 = 拼片.读表(p)
            self.assertEqual(段[0][1], '首', p)


@unittest.skipUnless(有ffmpeg, '没有 ffmpeg')
class 真拼(unittest.TestCase):
    def test_三段拼出来帧数和字幕表对得上(self):
        with tempfile.TemporaryDirectory() as d:
            for n in 'abc':
                subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc=s=160x96:r=24:d=1', '-f', 'lavfi',
                                '-i', 'sine=frequency=440:duration=1', '-shortest', '-c:a', 'aac', '-pix_fmt', 'yuv420p',
                                os.path.join(d, n + '.mp4')], check=True)
            表 = 写表(d, 'a.mp4 首 0.2 0.6 甲\nb.mp4 接\nc.mp4 切 0.1 0.5 乙\n')
            出 = os.path.join(d, '成片.mp4')
            r = subprocess.run([sys.executable, os.path.join(根, '工具', '拼片.py'), 表, 出], capture_output=True, text=True,
                               encoding='utf-8', errors='replace', env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
            self.assertEqual(r.returncode, 0, r.stderr)
            帧 = int(subprocess.check_output(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v', '-show_entries',
                                              'stream=nb_read_frames', '-of', 'csv=p=0', 出], text=True).strip())
            self.assertEqual(帧, 24 + 23 + 24)
            行 = [l.split(maxsplit=2) for l in open(os.path.join(d, '成片_字幕.txt'), encoding='utf-8') if not l.startswith('#')]
            self.assertEqual(行, [['0.20', '0.60', '甲\n'], [f'{1 + 23 * F + 0.1:.2f}', f'{1 + 23 * F + 0.5:.2f}', '乙\n']])


if __name__ == '__main__':
    unittest.main()
