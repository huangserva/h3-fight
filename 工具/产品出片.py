#!/usr/bin/env python3
# 产品广告出片工具：生成不含打戏双 LoRA 的产品工作流（studio_clean / group_b），
# 并可直接连本地或 Colab ComfyUI（默认 http://127.0.0.1:8190）完成上传参考图、校验、提交、按 prompt_id 轮询与下载核验。
# 用法：
#   python3 工具/产品出片.py shot01_studio.txt --名字 shot01 --输出 out/ --参考图 refs/front.jpg refs/dark.jpg --配方 studio_clean --帧数 73 --只导出
#   python3 工具/产品出片.py shot07_aerial.txt --名字 shot07 --输出 out/ --参考图 refs/flight.jpg refs/hero.jpg --配方 group_b --帧数 107 --校验运动 --url http://127.0.0.1:8190
import argparse
import hashlib
import json
import mimetypes
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from 建模板 import 文件位, 挑文件, 选项
from 检查 import 查

配方说明 = {
    'studio_clean': '棚拍静物（2549 int8 + turbo_v4 0.7 + SelfLift TST 0.2 + H3SigmaRefiner，不挂任何打戏 LoRA 与 Motion_Repair）',
    'group_b': 'B 组高动态 / 去颗粒（2549 int8 + turbo_v4 0.7 + SelfLift TST 0.2 + H3SigmaRefiner + Motion_Repair 0.25，不挂武打双 LoRA）',
}

产品文件位 = [x for x in 文件位 if x[0] not in ('打斗交互', '武打基础')]


def 校验参数(宽, 高, 帧数, 参考图数):
    错 = []
    if 宽 < 32 or 宽 % 32 != 0:
        错.append(f'宽度 {宽} 必须是 32 的倍数（常用 1664 或 1280）')
    if 高 < 32 or 高 % 32 != 0:
        错.append(f'高度 {高} 必须是 32 的倍数（常用 928 或 736）')
    if 帧数 < 5 or (帧数 - 5) % 17 != 0:
        错.append(f'帧数 {帧数} 必须满足 17k+5（常用 73、90、107、124、243）')
    if 参考图数 < 1 or 参考图数 > 9:
        错.append(f'参考图需要 1–9 张（产品镜头建议 1–2 张），当前为 {参考图数} 张')
    return 错


def 建产品工作流(提示词, 参考图列表, 配方='studio_clean', 帧数=73, 种子=1, 输出前缀='product_ad/shot01', 宽=1664, 高=928, 模型名=None):
    """生成产品广告用的 ComfyUI API 节点图（裸节点字典，提交时外层只包一层 {"prompt": ...}）。"""
    if 配方 not in 配方说明:
        raise ValueError(f'未知配方：{配方}，可选 {list(配方说明)}')
    参数错 = 校验参数(宽, 高, 帧数, len(参考图列表))
    if 参数错:
        raise ValueError('；'.join(参数错))
    if not 提示词.strip():
        raise ValueError('提示词为空')

    名 = dict(模型名) if 模型名 else 挑文件(None)[0]
    j = {
        '1': {'class_type': 'VAELoader', 'inputs': {'vae_name': 名['视频VAE']}},
        '2': {'class_type': 'VAELoader', 'inputs': {'vae_name': 名['音频VAE']}},
        '3': {'class_type': 'CLIPLoader', 'inputs': {'clip_name': 名['文本编码'], 'type': 'minimax', 'device': 'default'}},
        '4': {'class_type': 'UNETLoader', 'inputs': {'unet_name': 名['主模型'], 'weight_dtype': 'default'}},
        '5': {'class_type': 'LoraLoaderBypassModelOnly', 'inputs': {'model': ['4', 0], 'lora_name': 名['加速'], 'strength_model': 0.7}},
        '6': {'class_type': 'SelfLiftAvatarH3TST', 'inputs': {'model': ['5', 0], 'tau': 0.2, 'log_diagnostics': False}},
    }
    if 配方 == 'group_b':
        j['9'] = {'class_type': 'LoraLoaderModelOnly', 'inputs': {'model': ['6', 0], 'lora_name': 名['动作修复'], 'strength_model': 0.25}}
        模型末节 = '9'
    else:
        模型末节 = '6'

    条件入 = {
        'clip': ['3', 0],
        'vae': ['1', 0],
        'audio_vae': ['2', 0],
        'prompt': 提示词,
        'width': int(宽),
        'height': int(高),
        'length': int(帧数),
        'ref_image_size': 'match',
    }
    for i, 图名 in enumerate(参考图列表):
        nid = str(20 + i)
        j[nid] = {'class_type': 'LoadImage', 'inputs': {'image': 图名}}
        条件入[f'ref_images.ref_image_{i}'] = [nid, 0]

    j['11'] = {'class_type': 'MiniMaxH3ReferenceToVideo', 'inputs': 条件入}
    j['12'] = {'class_type': 'ConditioningZeroOut', 'inputs': {'conditioning': ['11', 0]}}
    j['13'] = {'class_type': 'KSamplerSelect', 'inputs': {'sampler_name': 'euler'}}
    j['14'] = {'class_type': 'BasicScheduler', 'inputs': {'model': [模型末节, 0], 'scheduler': 'simple', 'steps': 8, 'denoise': 1.0}}
    j['15'] = {'class_type': 'H3SigmaRefiner', 'inputs': {'sigmas': ['14', 0], 'extra_steps': 1, 'start_at_sigma': 0.7, 'end_at_sigma': 0.0, 'spacing': 'cosine'}}
    j['16'] = {
        'class_type': 'SelfLiftAvatarH3Sampler',
        'inputs': {
            'low_res_model': [模型末节, 0],
            'positive': ['11', 0],
            'negative': ['12', 0],
            'vae': ['1', 0],
            'latent_image': ['11', 1],
            'sampler': ['13', 0],
            'sigmas': ['15', 0],
            'seed': int(种子),
            'cfg': 1.0,
            'transition_step': 6,
            'lowres_scale': 0.5,
            'rho': 0.0,
            'w_min': 0.5,
            'w_max': 1.0,
            'upscaler_model': 名['放大器'],
            'highres_tiling': False,
            'tiling_mode': 'auto',
            'tiling_tiles': 2,
            'tiling_axis': 'auto',
        },
    }
    j['17'] = {'class_type': 'MiniMaxH3AVDecodeT8', 'inputs': {'av_latent': ['16', 0], 'video_vae': ['1', 0], 'audio_vae': ['2', 0]}}
    j['18'] = {'class_type': 'CreateVideo', 'inputs': {'images': ['17', 0], 'audio': ['17', 1], 'fps': 24.0}}
    j['19'] = {'class_type': 'SaveVideo', 'inputs': {'video': ['18', 0], 'format': 'mp4', 'codec': 'h264', 'filename_prefix': 输出前缀}}
    return dict(sorted(j.items(), key=lambda kv: int(kv[0])))


def _基名(路径):
    return str(路径 or '').replace('\\', '/').rsplit('/', 1)[-1].lower()


def _匹配独立标记(文本, 模式):
    return bool(re.search(rf'(?:^|[^a-z0-9])(?:{模式})(?:$|[^a-z0-9])', 文本))


def 校验工作流(节点图, 节点信息=None, 校验配方=True):
    """核对节点连线完整；提供 /object_info 时一并核对节点类型、模型存在性与配方版本。
    返回 错（列表）。如需区分“无法核验”提醒，调用 核验工作流详情()。"""
    错, _ = 核验工作流详情(节点图, 节点信息=节点信息, 校验配方=校验配方)
    return 错


def 核验工作流详情(节点图, 节点信息=None, 校验配方=True):
    """返回 (错, 醒)：
    - 错：连线断裂、缺少节点、模型文件不在 ComfyUI 选项中、或配方版本/精度不符；
    - 醒：/object_info 未提供下拉选项列表导致无法核验的模型项。"""
    错, 醒 = [], []
    for k, v in 节点图.items():
        for inp, val in v.get('inputs', {}).items():
            if isinstance(val, list) and len(val) == 2 and isinstance(val[0], str) and val[0] not in 节点图:
                错.append(f'节点 {k}.{inp} 指向不存在的节点 {val[0]}')
    if 节点信息 is not None:
        缺节点 = sorted({v['class_type'] for v in 节点图.values() if v['class_type'] not in 节点信息})
        if 缺节点:
            错.append('ComfyUI 缺少节点：' + ', '.join(缺节点))
        模型键 = ('unet_name', 'clip_name', 'vae_name', 'lora_name', 'upscaler_model')
        for k, v in 节点图.items():
            ct = v['class_type']
            if ct not in 节点信息:
                continue
            for mk in 模型键:
                if mk in v.get('inputs', {}):
                    可选 = 选项(节点信息, ct, mk)
                    val = v['inputs'][mk]
                    if 可选 is None:
                        醒.append(f'节点 {k}（{ct}.{mk}）未提供候选列表，无法核验模型文件：{val}')
                    elif val not in 可选:
                        错.append(f'节点 {k}（{ct}.{mk}）找不到模型文件：{val}')
    if 校验配方:
        if '4' in 节点图:
            u_raw = 节点图['4']['inputs'].get('unet_name', '')
            u = _基名(u_raw)
            if not (_匹配独立标记(u, r'b?25[-_]?49') and _匹配独立标记(u, r'int8')):
                错.append(f'主模型与产品配方不符（文件名须含 2549 与 int8）：{u_raw}')
        if '5' in 节点图:
            t_raw = 节点图['5']['inputs'].get('lora_name', '')
            t = _基名(t_raw)
            t_vers = re.findall(r'v(\d+)(?:$|[^a-z0-9])', t)
            if not ('turbo' in t and t_vers and all(ver == '4' for ver in t_vers)):
                错.append(f'加速 LoRA 与产品配方不符（文件名须为 turbo_v4）：{t_raw}')
        if '9' in 节点图:
            m_raw = 节点图['9']['inputs'].get('lora_name', '')
            m = _基名(m_raw)
            m_vers = re.findall(r'v(\d+)(?:$|[^a-z0-9])', m)
            has_mr = 'motion_repair' in m or 'motion-repair' in m
            is_std_alias = m == 'motion_repair.safetensors'
            if not (is_std_alias or (has_mr and m_vers and all(ver == '1' for ver in m_vers))):
                错.append(f'动作修复 LoRA 与 B 组配方不符（文件名须为 Motion_Repair.safetensors 或明确 V1）：{m_raw}')
    return 错, 醒


def _http_json(url, data=None, timeout=60):
    body = json.dumps(data).encode('utf-8') if data is not None else None
    headers = {'Content-Type': 'application/json'} if body is not None else {}
    req = urllib.request.Request(url, data=body, headers=headers, method='POST' if body is not None else 'GET')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            msg = e.read().decode('utf-8', errors='replace')[:500]
        except (TimeoutError, socket.timeout, OSError) as read_err:
            raise ConnectionError(f'HTTP {e.code} 读取错误正文超时或中断 {url}：{read_err}') from None
        finally:
            e.close()
        raise RuntimeError(f'HTTP {e.code} {url}：{msg}') from None
    except urllib.error.URLError as e:
        raise ConnectionError(f'连不上 {url}：{e.reason}') from None
    except (TimeoutError, socket.timeout, OSError) as e:
        raise ConnectionError(f'请求或读取超时 {url}：{e}') from None


def 上传参考图(base_url, 本地路径, timeout=180):
    with open(本地路径, 'rb') as f:
        raw = f.read()
    remote_name = hashlib.md5(raw).hexdigest()[:8] + '_' + os.path.basename(本地路径)
    ctype = mimetypes.guess_type(remote_name)[0] or 'application/octet-stream'
    boundary = f'----H3ProdUpload{uuid.uuid4().hex}'
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'.encode('utf-8'),
        f'--{boundary}\r\nContent-Disposition: form-data; name="type"\r\n\r\ninput\r\n'.encode('utf-8'),
        f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{remote_name}"\r\nContent-Type: {ctype}\r\n\r\n'.encode('utf-8')
        + raw
        + b'\r\n',
        f'--{boundary}--\r\n'.encode('utf-8'),
    ]
    req = urllib.request.Request(
        f'{base_url}/upload/image',
        data=b''.join(parts),
        headers={'Content-Type': f'multipart/form-data; boundary={boundary}'},
        method='POST',
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            resp = json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            err_msg = e.read().decode('utf-8', errors='replace')[:300]
        except (TimeoutError, socket.timeout, OSError) as read_err:
            err_msg = str(read_err)
        finally:
            e.close()
        raise RuntimeError(f'上传 {本地路径} 失败（HTTP {e.code}）：{err_msg}') from None
    name = resp.get('name')
    if not name:
        raise RuntimeError(f'上传返回缺少 name 字段：{resp}')
    return name


def 提交工作流(base_url, 节点图):
    # 无论调用方传入裸节点图还是已包 {"prompt": ...}，确保只包一层 prompt
    graph = 节点图['prompt'] if isinstance(节点图, dict) and 'prompt' in 节点图 and len(节点图) <= 2 else 节点图
    payload = {'prompt': graph, 'extra_data': {'h3_product_token': uuid.uuid4().hex}}
    resp = _http_json(f'{base_url}/prompt', payload, timeout=60)
    if resp.get('node_errors'):
        raise RuntimeError('ComfyUI 节点校验失败：' + json.dumps(resp['node_errors'], ensure_ascii=False))
    pid = resp.get('prompt_id')
    if not pid:
        raise RuntimeError(f'ComfyUI 未返回 prompt_id：{resp}')
    return pid


def 轮询完成(base_url, pid, 轮询秒=15, 最多等分钟=60, 睡=time.sleep, 最多连续异常=5, 请求超时秒=30, 时钟=time.monotonic):
    起 = 时钟()
    总时限秒 = 最多等分钟 * 60 if 最多等分钟 else 0
    不见 = 0
    连续异常 = 0

    def 剩余秒():
        if not 总时限秒:
            return None
        return 总时限秒 - (时钟() - 起)

    def 查总超时():
        rem = 剩余秒()
        if rem is not None and rem <= 0:
            raise TimeoutError(f'等待超过 {最多等分钟:g} 分钟仍未完成（prompt_id={pid}）')
        return rem

    def 本次超时():
        rem = 查总超时()
        if rem is None:
            return 请求超时秒
        return max(0.05, min(请求超时秒, rem))

    def 退避等待(阶段, 错因):
        nonlocal 连续异常
        连续异常 += 1
        if 连续异常 >= 最多连续异常:
            raise ConnectionError(f'连续 {连续异常} 次{阶段}失败（prompt_id={pid}）：{错因}') from None
        print(f'[{时钟() - 起:.0f}s] {阶段}暂连不上（{连续异常}/{最多连续异常}）：{错因}', flush=True)
        rem = 查总超时()
        睡(min(轮询秒, rem) if rem is not None else 轮询秒)

    while True:
        查总超时()
        try:
            hist = _http_json(f'{base_url}/history/{pid}', timeout=本次超时())
        except (ConnectionError, RuntimeError) as e:
            退避等待('轮询', e)
            continue

        item = hist.get(pid) if isinstance(hist, dict) else None
        if item:
            st = item.get('status') or {}
            if st.get('status_str') == 'error':
                msgs = [m for m in (st.get('messages') or []) if isinstance(m, (list, tuple)) and len(m) > 1]
                err = [m[1] for m in msgs if m[0] == 'execution_error']
                if err:
                    e0 = err[0]
                    raise RuntimeError(f'执行出错：节点 {e0.get("node_id", "?")}（{e0.get("node_type", "?")}）：{str(e0.get("exception_message", ""))[:400]}')
                if any(m[0] == 'execution_interrupted' for m in msgs):
                    raise RuntimeError('任务在 ComfyUI 中被中断')
                raise RuntimeError(f'任务失败：{st}')
            files = [
                x
                for out in (item.get('outputs') or {}).values()
                for key in ('videos', 'gifs', 'images')
                for x in (out.get(key) or [])
                if isinstance(x, dict) and str(x.get('filename', '')).endswith('.mp4')
            ]
            if files:
                return files[-1]
            raise RuntimeError(f'任务已完成但 outputs 里没有 mp4：{json.dumps(item.get("outputs") or {}, ensure_ascii=False)[:300]}')

        try:
            q = _http_json(f'{base_url}/queue', timeout=本次超时())
        except (ConnectionError, RuntimeError) as e:
            退避等待('查队列', e)
            continue

        # 整轮所需请求（history + queue）都成功后才清零连续异常计数
        连续异常 = 0
        in_q = any(
            isinstance(x, (list, tuple)) and len(x) > 1 and x[1] == pid
            for x in list(q.get('queue_running') or []) + list(q.get('queue_pending') or [])
        )
        if in_q:
            不见 = 0
        else:
            不见 += 1
            if 不见 >= 2:
                raise RuntimeError(f'任务 {pid} 不在队列也无历史记录，ComfyUI 可能重启或队列被清空')

        rem = 查总超时()
        睡(min(轮询秒, rem) if rem is not None else 轮询秒)


def 下载并核验(base_url, 输出项, 本地路径, timeout=300):
    params = urllib.parse.urlencode({
        'filename': 输出项['filename'],
        'subfolder': 输出项.get('subfolder', ''),
        'type': 输出项.get('type', 'output'),
    })
    dl_url = f'{base_url}/view?{params}'
    os.makedirs(os.path.dirname(os.path.abspath(本地路径)), exist_ok=True)
    with urllib.request.urlopen(dl_url, timeout=timeout) as r, open(本地路径, 'wb') as f:
        shutil.copyfileobj(r, f)
    size = os.path.getsize(本地路径)
    if size <= 0:
        raise RuntimeError(f'下载文件为空：{本地路径}')
    info = {'bytes': size}
    if shutil.which('ffprobe'):
        p = subprocess.run(
            ['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height,nb_frames,r_frame_rate:format=duration', '-of', 'json', 本地路径],
            capture_output=True,
            text=True,
        )
        if p.returncode != 0:
            raise RuntimeError(f'ffprobe 校验下载文件失败：{p.stderr.strip()[:300]}')
        parsed = json.loads(p.stdout)
        streams = parsed.get('streams') or []
        if not streams:
            raise RuntimeError('下载的文件不包含视频流')
        dur = float((parsed.get('format') or {}).get('duration') or 0)
        if dur <= 0:
            raise RuntimeError(f'下载的视频时长异常：{dur}')
        info.update(streams[0])
        info['duration'] = dur
    return info


def main(argv=None):
    ap = argparse.ArgumentParser(description='产品广告 H3 工作流生成、提交与回取工具（不套打戏双 LoRA）')
    ap.add_argument('提示词', help='提示词文本文件路径')
    ap.add_argument('--名字', required=True, help='输出文件名前缀（字母、数字、汉字、_、-、.）')
    ap.add_argument('--输出', required=True, help='输出目录（不存在会自动创建）')
    ap.add_argument('--参考图', nargs='+', required=True, help='官网实机参考图（建议 1–2 张，最多 9 张）')
    ap.add_argument('--配方', default='studio_clean', choices=list(配方说明), help='studio_clean（棚拍静物）或 group_b（B 组高动态/去颗粒）')
    ap.add_argument('--帧数', type=int, default=73, help='生成帧数，须满足 17k+5（棚拍常用 73/90/107，航拍常用 107）')
    ap.add_argument('--宽', type=int, default=1664, help='输出宽度（32 的倍数，常用 1664 或 1280）')
    ap.add_argument('--高', type=int, default=928, help='输出高度（32 的倍数，常用 928 或 736）')
    ap.add_argument('--种子', type=int, default=1)
    ap.add_argument('--子目录', default='product_ad', help='ComfyUI output 下保存前缀子目录')
    ap.add_argument('--url', default=os.environ.get('COMFY_URL', 'http://127.0.0.1:8190'), help='ComfyUI 地址（默认读 COMFY_URL 或 http://127.0.0.1:8190）')
    ap.add_argument('--校验运动', action='store_true', help='仅多镜头高动态航拍/穿越段需要：提交前用 检查.py --题材 运动 校验')
    ap.add_argument('--只导出', action='store_true', help='只离线生成并校验工作流 JSON，不连 ComfyUI')
    ap.add_argument('--包prompt', action='store_true', help='与 --只导出 同用时，外层包一层 {"prompt": ...} 方便直接 POST /prompt')
    ap.add_argument('--轮询', type=float, default=15, help='轮询间隔秒数')
    ap.add_argument('--最多等', type=float, default=60, help='最长等待分钟数（0 表示不超时）')
    ap.add_argument('--允许非标模型', action='store_true', help='允许使用非标准配方版本文件名（例如自定义重命名的底模或 LoRA）')
    o = ap.parse_args(argv)

    if not re.fullmatch(r'[\w.\-]+', o.名字):
        sys.exit(f'--名字 只能用字母、数字、汉字、下划线、连字符和点：{o.名字!r}')
    if len(o.参考图) > 2:
        print(f'提醒：当前挂了 {len(o.参考图)} 张参考图，产品镜头建议控制在 1–2 张以减少多图冲突。')

    if o.校验运动:
        错, 醒, 数 = 查(o.提示词, 题材='运动')
        print('运动检查：', '通过' if not 错 else '不通过', 数)
        for x in 错 + 醒:
            print('  ', x)
        if 错:
            sys.exit('运动检查不通过，没有提交。')
    else:
        print(f'配方 {o.配方}：跳过打戏检查（棚拍单镜不适用 5 镜头打戏门槛）。')

    with open(o.提示词, encoding='utf-8') as f:
        prompt_text = f.read()

    os.makedirs(o.输出, exist_ok=True)
    base_url = o.url.rstrip('/')
    节点信息 = None
    模型名 = None
    占位图名 = [os.path.basename(p) for p in o.参考图]

    if not o.只导出:
        for p in o.参考图:
            if not os.path.exists(p):
                sys.exit(f'找不到参考图：{p}')
        节点信息 = _http_json(f'{base_url}/object_info', timeout=60)
        模型名, 话 = 挑文件(节点信息)
        for line in 话:
            if not any(k in line for k in ('打斗交互', '武打基础')):
                print(line)

    # 先用本地图名构图并核验节点、模型与配方版本，全部通过后再上传参考图，避免失败前白传图片
    try:
        节点图 = 建产品工作流(
            prompt_text,
            占位图名,
            配方=o.配方,
            帧数=o.帧数,
            种子=o.种子,
            输出前缀=f'{o.子目录}/{o.名字}',
            宽=o.宽,
            高=o.高,
            模型名=模型名,
        )
    except ValueError as e:
        sys.exit(f'参数错误：{e}')

    wf_err, wf_warn = 核验工作流详情(节点图, 节点信息=节点信息, 校验配方=not o.允许非标模型)
    for w in wf_warn:
        print('提醒：', w)
    if wf_err:
        sys.exit('工作流校验失败（未上传参考图、未提交）：\n  ' + '\n  '.join(wf_err))

    if not o.只导出:
        图名列表 = [上传参考图(base_url, p) for p in o.参考图]
        print('已上传参考图：', ', '.join(图名列表))
        for i, 图名 in enumerate(图名列表):
            节点图[str(20 + i)]['inputs']['image'] = 图名
    else:
        图名列表 = 占位图名

    wf_path = os.path.join(o.输出, f'{o.名字}_workflow.json')
    out_obj = {'prompt': 节点图} if (o.只导出 and o.包prompt) else 节点图
    with open(wf_path, 'w', encoding='utf-8') as f:
        json.dump(out_obj, f, ensure_ascii=False, indent=2)
    print(f'已生成并通过校验：{wf_path}（配方={o.配方}，{o.宽}x{o.高}，{o.帧数} 帧，图槽={len(图名列表)}）')

    if o.只导出:
        return

    pid = 提交工作流(base_url, 节点图)
    print(f'已提交：{o.名字} -> prompt_id={pid}')
    输出项 = 轮询完成(base_url, pid, 轮询秒=o.轮询, 最多等分钟=o.最多等)
    mp4_path = os.path.join(o.输出, f'{o.名字}.mp4')
    meta = 下载并核验(base_url, 输出项, mp4_path)
    print(f'下载并核验完成：{mp4_path}（{meta}）')


if __name__ == '__main__':
    main()
