# 多段拼成一集：按“拼片表”把各段接起来，同时把每段的台词时间换算成整片的字幕表，可以顺手烧中文字幕。
# 用法：python3 工具/拼片.py 拼片表.txt 输出.mp4 [--字幕表 字幕.txt] [--烧字幕 成片_中字.mp4] [--叠化 0.333]
#
# 拼片表每行一段，按播放顺序写（# 开头是注释，文件路径相对拼片表所在目录）：
#   文件.mp4  接法  [段内开始秒 段内结束秒 字幕 | 段内开始秒 段内结束秒 字幕 …]
# 接法：
#   首  第一段，整段用；
#   接  这段钉了上一段最后一帧（出片时 --首帧），去掉它的第 1 帧再硬接，音频 40ms 淡入；
#   叠  钉了首帧但接缝跳（新人物凭空出现、首帧不是紧接着的那一段），去掉第 1 帧，和上一段叠化（默认 0.333 秒）；
#   切  换地点没钉首帧，整段硬切。
# 台词时间写“在这一段原文件里第几秒”（看那段的每半秒拼图或用语音转写找），工具会换算成整片时间。
# 例（样例/龙珠两集/第二集_悟饭觉醒/拼片表_150秒.txt）：
#   db_d1.mp4  首  5.40 6.90 可惜啊，孙悟空。 | 6.90 8.60 我是不死的。
#   db_d3.mp4  叠  7.467 9.237 悟饭，快跑！
#   db_d3e.mp4 切  0.80 3.90 孙……还有气！
import argparse, os, subprocess, sys

F = 1 / 24
接法们 = ('首', '接', '叠', '切')


def 读表(路径):
    段 = []
    for 号, 行 in enumerate(open(路径, encoding='utf-8'), 1):
        行 = 行.strip()
        if not 行 or 行.startswith('#'): continue
        头 = 行.split(maxsplit=2)
        if len(头) < 2 or 头[1] not in 接法们:
            sys.exit(f'{路径} 第 {号} 行：要写“文件 接法 [台词…]”，接法只能是 {"/".join(接法们)}：{行}')
        词 = []
        for 块 in (头[2].split('|') if len(头) > 2 else []):
            块 = 块.strip()
            if not 块: continue
            try:
                a, b, 字 = 块.split(maxsplit=2); 词.append((float(a), float(b), 字))
            except ValueError:
                sys.exit(f'{路径} 第 {号} 行：台词要写“段内开始秒 段内结束秒 字幕”：{块}')
        段.append((头[0], 头[1], 词))
    if not 段: sys.exit(f'{路径} 里没有段')
    if 段[0][1] != '首': sys.exit('第一段的接法要写“首”')
    if any(法 == '首' for _, 法, _ in 段[1:]): sys.exit('只有第一段能写“首”')
    return 段


def 帧数(f):
    r = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v', '-show_entries',
                        'stream=nb_read_frames', '-of', 'csv=p=0', f], capture_output=True, text=True)
    if r.returncode or not r.stdout.strip(): sys.exit(f'读不出帧数：{f}\n{r.stderr.strip()}')
    return int(r.stdout.strip())


def 排(段, 帧数表, X):
    """算滤镜和字幕。返回 (滤镜列表, 最后的视频/音频标签, 字幕[(开始, 结束, 字)], 每段[(文件, 接法, 起, 长)], 总长)。"""
    滤, 字幕, 明细 = [], [], []
    acc = None; 长 = 0.0
    for i, (f, 法, 词) in enumerate(段):
        去头 = 法 in ('接', '叠')
        L = (帧数表[i] - (1 if 去头 else 0)) * F
        滤.append(f"[{i}:v]" + ("trim=start_frame=1,setpts=PTS-STARTPTS," if 去头 else "") + f"setsar=1,fps=24[v{i}]")
        滤.append(f"[{i}:a]" + ("atrim=start=0.041667,asetpts=PTS-STARTPTS," if 去头 else "")
                 + "aresample=48000,aformat=channel_layouts=stereo"
                 + f",atrim=end={L:.6f},asetpts=PTS-STARTPTS"   # 音频比画面长时（AAC 补帧）截到画面长度，否则拼接会多出一帧画面
                 + (",afade=t=in:d=0.04" if i and 法 != '叠' else "") + f"[a{i}]")
        if acc is None:
            acc = (f"v{i}", f"a{i}"); 起 = 0.0; 长 = L
        elif 法 == '叠':
            起 = 长 - X
            滤.append(f"[{acc[0]}]fps=24,settb=1/24[P{i}];[v{i}]settb=1/24[Q{i}];[P{i}][Q{i}]xfade=transition=fade:duration={X}:offset={round(起, 4)}[V{i}]")
            滤.append(f"[{acc[1]}][a{i}]acrossfade=d={X}[A{i}]")
            acc = (f"V{i}", f"A{i}"); 长 = 起 + L
        else:
            起 = 长
            滤.append(f"[{acc[0]}][{acc[1]}][v{i}][a{i}]concat=n=2:v=1:a=1[V{i}][A{i}]")
            acc = (f"V{i}", f"A{i}"); 长 = 起 + L
        偏 = 起 - (F if 去头 else 0)   # 段内时间是按原文件算的，去掉的第 1 帧要扣回来
        字幕 += [(round(偏 + s, 2), round(偏 + e, 2), t) for s, e, t in 词]
        明细.append((f, 法, 起, L))
    return 滤, acc, 字幕, 明细, 长


def main():
    a = argparse.ArgumentParser(description='按拼片表把多段拼成一集，并算出整片字幕表')
    a.add_argument('拼片表'); a.add_argument('输出')
    a.add_argument('--字幕表', help='整片字幕表写到哪（默认：输出文件名_字幕.txt；没有台词就不写）')
    a.add_argument('--烧字幕', help='再用 加字幕.py 烧一版中文字幕，写到这个文件')
    a.add_argument('--叠化', type=float, default=0.333, help='“叠”的叠化秒数，默认 0.333')
    o = a.parse_args()
    目录 = os.path.dirname(os.path.abspath(o.拼片表))
    段 = 读表(o.拼片表)
    文件 = [f if os.path.isabs(f) else os.path.join(目录, f) for f, _, _ in 段]
    缺 = [f for f in 文件 if not os.path.exists(f)]
    if 缺: sys.exit('找不到这些段：\n  ' + '\n  '.join(缺))
    滤, acc, 字幕, 明细, 长 = 排(段, [帧数(f) for f in 文件], o.叠化)
    for f, 法, 起, L in 明细: print(f'{os.path.basename(f):24s} {法}  起 {起:8.3f}  长 {L:.3f}')
    输入 = [x for f in 文件 for x in ('-i', f)]
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *输入, '-filter_complex', ';'.join(滤), '-map', f'[{acc[0]}]', '-map', f'[{acc[1]}]',
                    '-c:v', 'libx264', '-crf', '14', '-preset', 'slow', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k',
                    '-movflags', '+faststart', o.输出], check=True)
    print('拼好：', o.输出, '预计总长', round(长, 3), '秒')
    if 字幕:
        表 = o.字幕表 or os.path.splitext(o.输出)[0] + '_字幕.txt'
        with open(表, 'w', encoding='utf-8') as w:
            w.write(f'# 开始秒 结束秒 中文字幕（由 拼片.py 按 {os.path.basename(o.拼片表)} 的段内台词时间算出）\n')
            for s, e, t in 字幕: w.write(f'{s:.2f} {e:.2f} {t}\n')
        print('字幕表：', 表, f'{len(字幕)} 条')
        if o.烧字幕:
            subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), '加字幕.py'), o.输出, 表, o.烧字幕], check=True)
    elif o.烧字幕:
        print('拼片表里没写台词，不烧字幕')


if __name__ == '__main__':
    main()
