# 用法：python3 工具/精准卡点.py 母片.mp4 配乐.wav [--切帧 24 48 84] [--大招 3]
# 只排剪辑表、画诊断图，不改母片。帧从 0 数，切点从 1 数。
import argparse
import math
import subprocess
from pathlib import Path
from typing import NamedTuple, Optional

import numpy as np

采样率 = 48000
步长 = 240  # 5 毫秒


class 鼓点(NamedTuple):
    秒: float
    强度: float
    跃升: float
    谷起: Optional[float] = None


def 读歌(文件):
    raw = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-nostdin', '-i', str(文件), '-map', '0:a:0',
        '-ac', '1', '-ar', str(采样率), '-f', 'f32le', '-'])
    return np.frombuffer(raw, '<f4')


def 细定位(音, i):
    """居中频谱窗可能提前报峰。在附近逐毫秒比较前后各 10 ms 的 PCM 能量。"""
    中心 = i * 步长
    宽 = 采样率 // 100
    if 中心 < 2 * 宽 or 中心 + 2 * 宽 > len(音):
        return 中心 / 采样率
    段 = 音[中心 - 2 * 宽:中心 + 2 * 宽]
    积分 = np.cumsum(np.r_[0, 段 ** 2], dtype=float)
    位置 = np.arange(宽, 3 * 宽 + 1, 采样率 // 1000)
    增量 = 积分[位置 + 宽] + 积分[位置 - 宽] - 2 * 积分[位置]
    return (中心 + 位置[np.argmax(增量)] - 2 * 宽) / 采样率


def 找鼓(音):
    """居中窗看低频起音和正向频谱通量。分块算，避免整首歌的频谱一起放进内存。"""
    if len(音) < 采样率 // 4 or not np.isfinite(音).all():
        raise ValueError('配乐过短或采样异常')
    窗长 = 2400
    窗 = np.hanning(窗长)
    补 = np.pad(音, 窗长 // 2)
    帧 = np.lib.stride_tricks.sliding_window_view(补, 窗长)[::步长]
    频谱, 全频 = [], []
    for i in range(0, len(帧), 512):
        谱 = np.fft.rfft(帧[i:i + 512] * 窗, axis=1)
        频谱.append(np.abs(谱[:, 1:8]))  # 20–140 Hz
        全频.append(np.linalg.norm(谱, axis=1))
    低 = np.vstack(频谱)
    能量 = np.linalg.norm(低, axis=1)
    低频占比 = 能量 / (np.concatenate(全频) + 1e-9)
    基准 = max(np.percentile(能量, 98), 能量.max() * 0.1, 1e-6)
    能量 /= 基准
    攻击 = np.maximum(0, np.diff(能量, prepend=能量[0]))
    通量 = np.maximum(0, np.diff(低, axis=0, prepend=低[:1])).sum(axis=1) / 基准
    起音 = 0.65 * 攻击 + 0.35 * 通量
    门槛 = max(0.045, np.percentile(起音, 99) * 0.40)
    峰 = np.flatnonzero((起音[1:-1] > 起音[:-2]) & (起音[1:-1] >= 起音[2:])
                       & (起音[1:-1] >= 门槛)) + 1
    # 鼓尾的振荡不重复计数；看前后 100 ms 的低音差，持续抽空 600 ms 才算谷。
    保留 = []
    for i in 峰:
        if 保留 and i - 保留[-1] < 24:
            if 起音[i] > 起音[保留[-1]]:
                保留[-1] = i
        else:
            保留.append(i)
    平滑 = np.convolve(能量, np.ones(21) / 21, 'same')
    有低音 = np.flatnonzero(平滑 > 0.18)
    点 = []
    for i in 保留:
        前 = 能量[max(0, i - 20):i].mean()
        后 = 能量[i:i + 20].mean()
        if 后 < 0.12 or 低频占比[i:i + 20].mean() < 0.1:
            continue
        # 跳过这次起音自身的窗宽，片头静音不算中途抽空。
        j = np.searchsorted(有低音, i - 15) - 1
        谷 = None
        if j >= 0 and i - 有低音[j] >= 120 and 后 - 前 > 0.15:
            谷 = float(有低音[j] * 步长 / 采样率)
        点.append(鼓点(float(细定位(音, i)), float(起音[i]), float(后 - 前), 谷))
    if not 点:
        raise ValueError('没找到低频重鼓，换一段配乐或人工标拍')
    return 能量, 点


def 强落点(点):
    候选 = [p for p in 点 if p.跃升 >= 0.15]
    return max(候选, key=lambda p: p.跃升 + p.强度 + (0.3 if p.谷起 is not None else 0), default=None)


def 读片(文件, 切帧):
    import cv2

    片 = cv2.VideoCapture(str(文件))
    try:
        fps = 片.get(cv2.CAP_PROP_FPS)
        if not 片.isOpened() or not math.isfinite(fps) or fps <= 0:
            raise ValueError('读不到母片或帧率')
        自动 = []
        上次 = None
        n = 0
        while 片.grab():
            if 切帧 is None:
                ok, 图 = 片.retrieve()
                if not ok:
                    raise ValueError(f'第 {n} 帧解码失败')
                小图 = cv2.resize(图, (160, 90), interpolation=cv2.INTER_AREA)
                直方图 = cv2.calcHist([小图], [0, 1, 2], None, [8] * 3, [0, 256] * 3)
                if 上次 is not None and cv2.compareHist(上次, 直方图, cv2.HISTCMP_CORREL) < 0.6:
                    if not 自动 or n - 自动[-1] > 0.15 * fps:
                        自动.append(n)
                上次 = 直方图
            n += 1
    finally:
        片.release()
    切 = 自动 if 切帧 is None else 切帧
    if not 切 or 切 != sorted(set(切)) or not 0 < 切[0] <= 切[-1] < n:
        raise ValueError(f'请用 --切帧 指定递增的镜头起帧（不含片头、片尾，共 {n} 帧）')
    return fps, [0, *切, n]


class 落点(NamedTuple):
    帧: int
    鼓: 鼓点
    裁: int
    倍速: float
    误差: float


def 排(边界, fps, 点, 起点, 歌长, 大招=None):
    """每层是一刀，同一输出帧只留累计得分最高的路径。按取整后的帧数算倍速。"""
    drop = 强落点(点)
    if 大招 is not None and (not 1 <= 大招 <= len(边界) - 2 or drop is None):
        raise ValueError('大招切点编号越界或没有强 Drop')
    上层 = {0: (0, [])}
    for k, (a, b) in enumerate(zip(边界, 边界[1:-1]), 1):
        本层 = {}
        原长 = b - a
        for p in 点:
            if k == 大招 and p != drop:
                continue
            f = round((p.秒 - 起点) * fps)
            差 = (f / fps + 起点 - p.秒) * 1000
            if abs(差) > 20 + 1e-8 or f <= 0:
                continue
            for 上帧, (分, 路) in 上层.items():
                长 = f - 上帧
                if 长 <= 0 or 原长 < 0.91 * 长 - 1e-8:
                    continue
                裁 = max(0, 原长 - math.floor(1.18 * 长 + 1e-8))
                if 裁 > min(10, int(原长 * 0.30)):
                    continue
                速 = (原长 - 裁) / 长
                得分 = 分 + p.强度 + 0.4 * p.跃升 - 5 * (速 - 1) ** 2 - 0.08 * 裁 - abs(差) / 100
                if p == drop:
                    得分 += 0.5
                    if p.谷起 is not None:
                        得分 -= min(1, abs(起点 + 上帧 / fps - p.谷起))
                if f not in 本层 or 得分 > 本层[f][0]:
                    本层[f] = 得分, 路 + [落点(f, p, 裁, 速, 差)]
        if not 本层:
            raise ValueError(f'第 {k} 刀起无可行排法，检查 --切帧、--起点 和大招位置')
        上层 = 本层
    # 收尾保留原速原长，不把最后一刀排到歌尾之外。
    尾长 = 边界[-1] - 边界[-2]
    可行 = [项 for f, 项 in 上层.items() if 起点 + (f + 尾长) / fps <= 歌长 + 1e-8]
    if not 可行:
        raise ValueError('配乐装不下收尾，提前起点或缩短母片')
    return max(可行, key=lambda 项: 项[0])[1]


def 画图(文件, 能量, 点, 前后):
    from PIL import Image, ImageDraw

    图 = Image.new('RGB', (1280, 520), '#101923')
    画 = ImageDraw.Draw(图)
    drop = 强落点(点)
    for 行, (标题, 起点, 长, 切, 差) in enumerate(前后):
        y = 38 + 行 * 235
        误差 = np.abs([e for e in 差 if e is not None])
        统计 = f'{标题}   |   BGM +{起点:.4f}s   |   scored cuts: {len(误差)}/{len(切)}'
        if len(误差):
            统计 += (f'   |   mean {误差.mean():.1f} ms   |   max {误差.max():.1f} ms'
                   f'   |   within 20 ms: {sum(误差 <= 20 + 1e-8)}/{len(误差)}')
        画.text((36, y - 24), 统计, fill='white')
        def x(t):
            return 36 + round(1200 * t / 长)

        for p in 点:
            if p.谷起 is not None and p.秒 > 起点 and p.谷起 < 起点 + 长:
                画.rectangle((x(max(0, p.谷起 - 起点)), y, x(min(长, p.秒 - 起点)), y + 142), '#43355a')
        区间 = np.rint(np.linspace(起点, 起点 + 长, 1201) * 采样率 / 步长).astype(int)
        for i, (a, b) in enumerate(zip(区间, 区间[1:])):
            峰 = 能量[a:max(a + 1, b)].max(initial=0)
            画.line((36 + i, y + 142, 36 + i, y + 142 - int(100 * min(1.35, 峰))), '#3088bb')
        for p in 点:
            if 起点 <= p.秒 <= 起点 + 长:
                u = x(p.秒 - 起点)
                画.ellipse((u - 2, y + 136, u + 2, y + 140), fill='#ffcf49')
                if p == drop:
                    画.text((u, y + 4), 'DROP', fill='#ffcf49', anchor='mt')
        for i, (t, e) in enumerate(zip(切, 差)):
            色 = '#bccedb' if e is None else ('#64efb7' if abs(e) <= 20 + 1e-8 else '#ff7979')
            画.line((x(t), y + 22, x(t), y + 142), 色, 2)
            if len(切) <= 40:
                标签 = 'N/A' if e is None else f'{e:+.1f}'
                画.text((x(t), y + 150 + i % 2 * 14), f'{i+1}: {标签}', fill=色, anchor='mt')
        for t in range(0, math.ceil(长), max(1, math.ceil(长 / 12))):
            画.text((x(t), y + 182), f'{t}s', fill='#bccedb')
    画.text((36, 495), 'Blue: bass    Yellow: kicks    Purple: bass vacuum    Cuts: green within 20 ms / red outside'
            '    Signed ms (+ late)    Plan only - listen before delivery', fill='white')
    图.save(文件, format='PNG')


def 主():
    a = argparse.ArgumentParser(description='48 kHz 重鼓卡点建议，输出对比图，不渲染成片')
    a.add_argument('母片', type=Path)
    a.add_argument('配乐', type=Path)
    a.add_argument('--切帧', nargs='+', type=int, help='手填各刀在母片的帧号，默认自动找硬切')
    a.add_argument('--起点', type=float, default=0, help='配乐从第几秒开始用')
    a.add_argument('--原起点', type=float, help='对比用的旧版配乐起点，默认同新起点')
    a.add_argument('--大招', type=int, help='第几刀锁最强 Drop，从 1 数')
    a.add_argument('--输出', type=Path, default=Path('beat_sync_audit.png'))
    o = a.parse_args()
    try:
        if not o.母片.is_file() or not o.配乐.is_file():
            raise ValueError('找不到母片或配乐')
        if o.输出.suffix.lower() != '.png' or (o.输出.exists() and
                (o.输出.samefile(o.母片) or o.输出.samefile(o.配乐))):
            raise ValueError('请给诊断图单独指定一个 PNG 文件')
        音 = 读歌(o.配乐)
        歌长 = len(音) / 采样率
        原 = o.起点 if o.原起点 is None else o.原起点
        if not all(0 <= t < 歌长 for t in (原, o.起点)):
            raise ValueError('配乐起点超出范围')
        能量, 点 = 找鼓(音)
        fps, 边界 = 读片(o.母片, o.切帧)
        print('母片切帧', *边界[1:-1])
        print(f'配乐共 {len(点)} 个重鼓候选')
        for p in 点:
            if p.谷起 is not None:
                print(f'低音真空谷 {p.谷起:.3f}–{p.秒:.3f} 秒')
        drop = 强落点(点)
        print(f'最强 Drop 候选 {drop.秒:.3f} 秒' if drop else '没有明显 Drop')
        方案 = 排(边界, fps, 点, o.起点, 歌长, o.大招)
        旧切 = [f / fps for f in 边界[1:-1]]
        旧点 = [p for p in 点 if 原 <= p.秒 < 原 + 边界[-1] / fps]
        旧差 = []
        for t in 旧切:
            if 旧点 and 原 + t < 歌长:
                最近 = min(旧点, key=lambda p: abs(t + 原 - p.秒))
                旧差.append((t + 原 - 最近.秒) * 1000)
            else:
                旧差.append(None)
        新长 = (方案[-1].帧 + 边界[-1] - 边界[-2]) / fps
        for k, s in enumerate(方案, 1):
            旧值 = 'N/A' if 旧差[k-1] is None else f'{旧差[k-1]:+.2f}'
            print(f'第 {k} 刀  f{边界[k]} → f{s.帧}  配乐 {s.鼓.秒:.3f}s  '
                  f'前一镜裁 {s.裁} 帧、{s.倍速:.4f} 倍  {旧值} → {s.误差:+.2f} ms')
        画图(o.输出, 能量, 点, [
            ('Before (reference)', 原, 边界[-1] / fps, 旧切, 旧差),
            ('After (DP plan)', o.起点, 新长, [s.帧 / fps for s in 方案], [s.误差 for s in 方案])])
        print(f'{o.输出}，建议时长 {新长:.3f} 秒。仅为工程预估，交付前请人工亲耳核听高潮落点。')
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        a.error(str(e))


if __name__ == '__main__':
    主()
