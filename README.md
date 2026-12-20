# h3-fight：MiniMax H3 打戏提示词库 + 检查 + 出片

[English](README_en.md)

[代码 · MIT](LICENSE) · [提示词库与演示 GIF · CC BY-NC 4.0](库/LICENSE.md)

**一句话：** 让 AI 助手（Claude Code、Codex）或你自己，照出过好片的写法写 MiniMax H3 打戏提示词；写完自动检查，过了再一条命令出片。

| 以小打大（C1） | 一对一（k3b） | 空中对决（k4d） |
|---|---|---|
| ![](docs/效果/以小打大_C1.gif) | ![](docs/效果/一对一_k3b.gif) | ![](docs/效果/空中对决_k4d.gif) |

以上都是原创内容，用库里的 `C1`、`k3b`、`k4d` 提示词出的片（1664×928，截 4 秒）。

## 它是什么

一套写 H3 打戏提示词的方法，分三层：

| 层 | 内容 | 需要什么 |
|---|---|---|
| **核心：写提示词** | 镜头块库（493 块）、词句零件、招式表、踩坑表、六段式写法、`检查.py`、`查重复.py`；滑雪这类运动大动作与广告系列见 [运动.md](运动.md) 和 [样例/滑雪广告系列](样例/滑雪广告系列/说明.md) | 只要 Python 3.9+，**不用显卡** |
| 可选：出片 | `建模板.py`（生成工作流，搭法见 [工作流怎么搭](docs/工作流怎么搭.md)）+ `出片.py`（检查 → 提交 → 等待 → 下载 → 拼图 → 查字幕） | 能跑 MiniMax H3 的 ComfyUI |
| 可选：广告后期 | 做法见 [广告后期.md](广告后期.md)（放大、Suno 配乐、旁白、品牌结尾、响度）；苹果风科技/硬件产品广告、Colab G4 出片、B 组去颗粒与 Lyria 4 配乐见 [产品广告.md](产品广告.md) 和 [样例/大疆无人机广告系列](样例/大疆无人机广告系列/说明.md) | ffmpeg、Pillow；放大还要 FlashVSR_Plus 和显卡。商用前先看下面的“[商用](#商用)” |
| 不包含 | 出参考图（定妆图） | 任何出图工具；只写了做法：[参考图怎么出](docs/参考图怎么出.md)。不用 FlashVSR 的放大做法见 [放大（可选）](docs/放大（可选）.md) |

为什么要它：从剧情出发每次重写打戏，H3 常常打得像流水账、机位死板、刀插进身体、两人换边。这个库里的写法都出过片、人工看过；踩过的坑写成了检测规则，写错了提交前就会被拦下。

## 三种用法

1. **当 AI 助手的 skill（推荐）**：装进 Claude Code 或 Codex，说“帮我写一段打戏：……”，它会自动挑镜头块、整句搬、跑检查。
2. **不用 AI 助手，只写提示词**：翻 `库对照.md` 挑镜头块，照 `SKILL.md` 的写法拼，跑 `python3 工具/检查.py 提示词.txt`，再拿到你自己的 H3 环境去跑。
3. **有 ComfyUI + H3**：再用 `工具/出片.py` 一条命令出片，或 `--只导出` 拿填好提示词的工作流 JSON 自己在 ComfyUI 里跑。

## 安装

```bash
# Claude Code
git clone https://github.com/huangserva/h3-fight.git ~/.claude/skills/h3-fight
# Codex
git clone https://github.com/huangserva/h3-fight.git ~/.codex/skills/h3-fight
# 不用 AI 助手：放哪都行
git clone https://github.com/huangserva/h3-fight.git h3-fight
```

然后：

```bash
cd <装好的目录>
pip install -r requirements.txt        # Pillow、numpy（字幕工具用）
python3 工具/自检.py                    # 缺什么会直接列出来
```

还要装 [ffmpeg](https://ffmpeg.org/)（出片后的拼图、字幕要用）。装进 Claude Code / Codex 后重开一个会话，skill 就会被认出来。

> Windows：文件名是中文，clone 前先跑 `git config --global core.quotepath false`，并确保终端是 UTF-8。

要出片的话，复制 `config.example.json` 为 `config.json`，填 ComfyUI 地址：

| 字段 | 说明 |
|---|---|
| `mode` | `local`：ComfyUI 在本机或局域网，走 HTTP；`ssh`：ComfyUI 在远程机器上，经 ssh/scp 上传、提交、下载 |
| `comfy_url` | ComfyUI 地址。`ssh` 模式下是**远程机器上**看到的地址 |
| `ssh_host` / `remote_comfy_dir` | 只有 `ssh` 模式要填：ssh 主机名（`~/.ssh/config` 里的名字）、远程 ComfyUI 根目录 |
| `subtitle_font` | 加字幕用的中文字体文件，不填就自动找 |

`config.json` 已写进 `.gitignore`，不会被提交。

## 显卡

**写提示词不用显卡。** 下面只说出片。

| 配置 | 状态 |
|---|---|
| RTX 4090 **48GB 改装版** + 123GB 内存 | **实测**。1664×928、243 帧（约 10 秒）一段，提交到下载完约 6–8 分钟 |
| Google Colab **G4（RTX PRO 6000 96GB）** | **实测**（本次用了 Google 送的套餐额度，未另付现金；受供应限制不一定随时抢得到）。720P 单采 158 帧冷启动约 5 分 12 秒，热态折算 124 帧（约 5.17 秒）约 3.3–3.8 分钟，峰值显存约 37.6 GB；可选把约 45–55 GB 模型缓存在足够空间的 Google Drive 实现 2–3 分钟恢复，用完务必断开并删除运行时，从空白 Colab 搭建步骤见 [产品广告.md](产品广告.md#4-从空白-google-colab-开始搭-h3-环境并出第一镜) |
| Google Colab **A100-SXM4-80GB** | **实测**（同样用了 Google 送的套餐额度）。跑原生 2K 新路线（1080P 一采 + H3 原生 3D Latent 二采 `refine_scale=1.35` 直出 `2592×1472`，配自编 `sm_80` SageAttention）：8.0 秒（192 帧）约 43.6 分钟，拆 `3.75–4.46 秒`（90–107 帧）高密子段后单条约 `14.8–18.4 分钟`（单位帧吞吐约 `1.36×`），这 11 条在 80 GB 显存上顺利跑完，详见 [快剪.md](快剪.md#进阶实测原生-2k-新路线与预告片级声音12-20-验证) |
| 其他 48GB 以上专业卡（RTX 6000 Ada、L40S、H100 等） | 显存够，理论上可以，**未测**（H100 未测） |
| 24GB（普通 4090、3090） | **未验证**。光模型就超过 24GB（主模型 int8 21GB + 文本编码器 int8 27GB + 视频 VAE 5GB），只能靠把模型轮流放进显存、换 nvfp4 文本编码器（15.7GB）等办法，会慢很多，能不能跑通没试过 |
| 更小的显卡 / 没有显卡 | 不建议本地跑。只用写提示词那部分，或者租云显卡 |

实测机器内存 123GB；模型轮流放进显存时会占内存，内存小的机器可能装不下。硬盘留 60GB 给模型。

## 模型清单

搭工作流时在加载节点里选这些文件（文件名可以不同，选对就行）。

| 用途 | 文件 | 大小 | 放到 `ComfyUI/models/` 下 | 下载 |
|---|---|---|---|---|
| 主模型（fl2va/ref2va 混合，int8） | `minimax_h3_hybrid_fl2va_ref2va_b25-49-int8.safetensors` | 21.0GB | `diffusion_models/` | [smhfacct/Minimax-H3-fl2va-ref2va-hybrid-models](https://huggingface.co/smhfacct/Minimax-H3-fl2va-ref2va-hybrid-models) |
| 文本编码器 | `qwen3vl_32b_minimax_h3_int8_convrot.safetensors`（显存紧可试 `…_nvfp4_awq`，15.7GB，未测） | 27.1GB | `text_encoders/` | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3) |
| 视频 VAE | `minimax_h3_video_vae_fp16.safetensors` | 5.2GB | `vae/` | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3) |
| 音频 VAE | `minimax_h3_audio_vae_fp32.safetensors` | 0.6GB | `vae/` | [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3) |
| 加速（turbo）LoRA，强度 0.7 | `minimax_h3_turbo_v4_step600_ema_pruned_comfyui.safetensors` | 0.6GB | `loras/` | [drbaph/MiniMax-H3-Turbo-Lora-ComfyUI](https://huggingface.co/drbaph/MiniMax-H3-Turbo-Lora-ComfyUI) |
| 打斗交互 LoRA，强度 0.65 | `H3_Fight_Flow_V1.safetensors` | 155MB | `loras/` | [JOKER141/H3-Fight-Flow-Fight-Interaction-LoRA](https://huggingface.co/JOKER141/H3-Fight-Flow-Fight-Interaction-LoRA) |
| 武打基础 LoRA，强度 0.5 | `H3_Combat_V2.safetensors` | 155MB | `loras/` | [JOKER141/MiniMax-H3-Combat-Base-V2](https://huggingface.co/JOKER141/MiniMax-H3-Combat-Base-V2) |
| 动作连贯修复 LoRA，强度 0.25 | `Motion_Repair.safetensors`（V1） | 155MB | `loras/` | [JOKER141/MiniMax-H3-General-Motion-Continuity-Repair](https://huggingface.co/JOKER141/MiniMax-H3-General-Motion-Continuity-Repair) |
| 潜空间放大器（SelfLift 用） | `minimax_h3_latent_upscaler_3d_conv_v1_fp16.safetensors` | 0.7GB | `latent_upscale_models/` | [LBH-123-AI/Minimax_h3_latent_Upscaler](https://huggingface.co/LBH-123-AI/Minimax_h3_latent_Upscaler)（在 `minimax_h3_latent_upscaler_3d_conv_v1/` 目录里） |

三个打斗 LoRA 不随本仓库分发，请到作者主页下载，遵守作者的许可。各模型也有各自的许可，用之前看清楚。

## ComfyUI 和插件

- **ComfyUI**：要带 MiniMax H3 原生支持的版本（实测 0.34.0）。`MiniMaxH3ReferenceToVideo`、`MiniMaxH3AddGuide`、`ResolutionSelector`、`LoraLoaderBypassModelOnly` 都是自带节点。
- **插件**（装进 `ComfyUI/custom_nodes/`）：

| 插件 | 用到的节点 |
|---|---|
| [slmonker/selflift-Avatar](https://github.com/slmonker/selflift-Avatar) | `SelfLiftAvatarH3TST`、`SelfLiftAvatarH3Sampler`（低分辨率出动作、再潜空间放大精修） |
| [yichengup/ComfyUI-YCNodes-MiniMax-H3](https://github.com/yichengup/ComfyUI-YCNodes-MiniMax-H3) | `H3SigmaRefiner`（低噪区间加步，去运动边缘颗粒） |
| [T8mars/comfyui-minimax-h3-audio-T8](https://github.com/T8mars/comfyui-minimax-h3-audio-T8) | `MiniMaxH3AVDecodeT8`、`MiniMaxH3AudioConditioningT8`（音画解码、无参考图时的条件） |

### 搭工作流

仓库**不带工作流文件**，跑一条命令生成：

```bash
python3 工具/建模板.py      # 生成 库/模板/三参考图.json（有参考图）和 无参考图.json（只靠提示词）
```

它照 [docs/工作流怎么搭.md](docs/工作流怎么搭.md) 那张表拼出约 20 个节点的工作流，并去问你的 ComfyUI 实际有哪些模型文件、把文件名填好（连不上就用上面模型清单里的名字）。已有的模板不动，重建加 `--覆盖`。想自己搭也可以：照那份文档在 ComfyUI 里搭好，用“导出（API）”存成同样的文件名。节点编号随意，`出片.py` 按作用找节点；参考图张数、首帧引导、种子、输出名都由它填。

搭完跑 `python3 工具/自检.py`，它会去 ComfyUI 的 `/object_info` 核对每个节点和模型文件。

## 快速上手

```bash
# 0. 先搭好工作流（见上）
# 1. 写：从库里挑块拼好 my_fight.txt（或者让 AI 助手写）
# 2. 查：有“错误”就改
python3 工具/检查.py my_fight.txt
# 3. 出片：三张参考图 = 人物、场景、对手
python3 工具/出片.py my_fight.txt --名字 fight01 --输出 out/ --参考图 hero.png arena.png rival.png
# 4. 下一段接着打：首帧钉上一段最后一帧
ffmpeg -sseof -0.05 -i out/fight01.mp4 -frames:v 1 out/fight01_last.png
python3 工具/出片.py my_fight2.txt --名字 fight02 --输出 out/ --参考图 hero.png arena.png rival.png --首帧 out/fight01_last.png
```

库里的 `k4f` 是照 5 镜头写法写的入门样例：照着 `库/来源/k4f.txt` 换人物和武器，是最快的入门。它是从上面演示 GIF 里的 `k4d`（旧的 6 镜写法，时间点按 15 秒片排）重排来的，两条对照着看，能看出 10 秒里每个镜头该写几招。`k3f` 是 `k4f` 的前一段，同样是 5 镜头写法，两条拼起来是 20 秒：要写两段连着打的片子，照这一对看每段怎么分招、前一段的结尾怎么停在后一段的开头上。

### 做一整集（多段拼成一集）

完整样例在 [样例/龙珠两集](样例/龙珠两集/说明.md)：两集《龙珠Z》同人打戏（50 秒 5 段；80 秒 8 段，加长到 150 秒 15 段）。里面有：

- 原文提示词和定妆图；
- 每段挂哪几张参考图、怎么钉首帧的出片脚本；
- 拼片表、日语台词和中文字幕、720p 成片预览。

照着能整集重出，也能照着做新的一集：

```bash
cd 样例/龙珠两集/第一集_悟空vs沙鲁
./出一段.sh 1            # 一段一段出：自动挂参考图、钉上一段末帧；看完每半秒拼图再出下一段
...
./出一段.sh 5
python3 ../../../工具/拼片.py 拼片表.txt 成片.mp4 --烧字幕 成片_中字.mp4   # 拼片 + 整片字幕
```

样例和库里的旧 6 镜来源是按 15 秒排的。原样重出时，`出片.py` / `检查.py` 要加 `--旧时间表`，样例脚本已经加好；不加会被检查拦下。一集从头到尾的流程（节拍表 → 定妆图 → 逐段出片看片 → 拼片 → 字幕 → 放大）见 [多段长片.md](多段长片.md)。

### 苹果风产品广告（含 Colab 搭建、产品工作流、去颗粒与 Lyria 4 配乐）

拍手机、无人机、耳机这类 30–60 秒快节奏硬件产品概念片，完整做法写在 [产品广告.md](产品广告.md)，对应 **4 支粉丝自制概念片 1080p 预览与 1:1 去颗粒对照图** 在 [样例/大疆无人机广告系列](样例/大疆无人机广告系列/说明.md)（非大疆官方，画面右上角全程标有 `概念片 / Fan-made`；前三支为 30 秒 v2/v3 去颗粒精修终版，第四支为 Mavic 4 Pro 56 秒 4K 超分加长版）：

- **拆片与产品工作流**：照参考片拆清暗棚/白棚切换与字卡留白；机身外观一律绑 1–2 张官网实机图；用 `工具/产品出片.py` 生成不含武打双 LoRA 的 `studio_clean` / `group_b` 工作流，棚拍单镜跳过打戏检查，航拍/穿越借用 `运动.md` 写法与 `--题材 运动` 检查；粗剪后做「左参考右我们」并排自审，不行就定向重拍。
- **空白 Colab G4 / A100 跑 H3**：教程给出从空白 Colab 装 ComfyUI、3 个公开插件和公开模型到出第一镜的完整步骤（本次用了 Google 送的套餐额度，未另付现金；受供应限制不一定随时抢得到；G4 上 720P 单采 158 帧冷启动约 5 分 12 秒，热态折算 124 帧约 3.3–3.8 分钟，峰值显存约 37.6 GB；A100 80 GB 跑原生 2K 新路线见 [快剪.md](快剪.md#进阶实测原生-2k-新路线与预告片级声音12-20-验证)）；有足够空间（约 45–55 GB）的 Google Drive 时可缓存模型实现 2–3 分钟恢复；用完记得断开并删除运行时。
- **去颗粒与逐镜 1:1 挑选**：高动态镜头用 B 组（`2549 int8 + turbo_v4 0.7 + SelfLift TST 0.2 + H3SigmaRefiner + bunny_Motion_Repair_V1 0.25`），棚拍静物用 `studio_clean`（不挂 `Motion_Repair`），新旧逐镜 1:1 对比，新的不如旧的就留旧的（实测片 01 换 6 留 7、片 02 换 11/11、片 03 换 10 留 1，均附 1:1 对照图）。
- **Google Lyria 4 连续配乐**：调用 Gemini API `lyria-4`（本次用了 Google 送的套餐额度，未另付现金；也可换自己有授权的音乐），整首曲子轻微变速（幅度不超过 2.5%）后从整小节起一刀不切连续截取，剪辑去迁就音乐；不切段重排、不中间抽空，返工改画面时保留已认可的旧配乐和剪点，母带与终片均跑 `silencedetect` 自检。

## 固定部件和参数

库里的好片大多是用这套部件出的，写法也是在它上面验证的。

| 部件 | 值 |
|---|---|
| 主模型 | hybrid fl2va/ref2va b25-49 int8（参考图和首帧引导都能用） |
| turbo LoRA | 0.7 |
| SelfLift TST | τ 0.2（先低分辨率出动作，再潜空间放大精修） |
| 打斗 LoRA | Fight_Flow 0.65 / Combat_V2 0.5 / Motion_Repair 0.25（不挂打斗 LoRA 时 H3 的武打很糟） |
| 采样 | euler 8 步 + SigmaRefiner |
| 尺寸 | 1664×928、243 帧、24fps（约 10 秒一段） |
| 种子 | 1，每个镜头只出一条 |

换写法时不要同时换部件，否则分不清是哪一项起的作用。

## 局限

- 一段最多约 10 秒（243 帧），长片要多段拼接。
- 一段最多一句短台词。
- 闪电、法术、能量类大特效：一镜只放一个、颜色分阵营就不会失控；要 0.5 秒一切的快剪，见 SKILL.md“特效大场面快剪”（多出一倍素材再用 `混剪.py` 剪）。要数清楚的东西（八道雷、几个分开的环）H3 会合并或画少。
- 写的镜头和出来的画面常有出入，一定要人工看片；看片发现的新问题请写回踩坑表。
- 24GB 显卡未验证。

## 仓库里有什么

```
SKILL.md            给 AI 助手读的写法说明（人也可以照着做）
运动.md              滑雪这类运动大动作的写法
快剪.md              照参考片做 0.4 秒一切的快剪：先做长版，再用混剪剪快版
多段长片.md          多段连着打：防单一、前后一致、一集从头到尾怎么走
喜剧.md              喜剧 / 恶搞打戏：笑点放进打斗、台词梗、后期
广告后期.md          把成片做成广告：放大、配乐、旁白、品牌结尾、响度
产品广告.md          苹果风硬件产品广告：拆片、棚拍/航拍、Colab G4 出片、B 组去颗粒、Lyria 4 连续配乐
库对照.md            库的中文对照页（自动生成，给人看）
库/                  来源提示词、镜头块、词句、招式表、踩坑表；模板/ 放你自己搭的工作流
工具/                写提示词：检查.py 查重复.py 建库.py 生成对照页.py；出片前：建模板.py 自检.py
                     出片：出片.py 连接.py 自检.py 产品出片.py（产品广告无武打 LoRA 工作流与提交回取）
                     拼片：拼片.py（多段拼成一集，算整片字幕表）
                     字幕：加字幕.py 查字幕.py 去字幕.py
                     广告后期：放大_flashvsr.py 配乐能量.py 广告合成.py
                     快剪：量速度.py 拆0.25秒.py 混剪.py
样例/                成片对照样例：一人破阵（快剪对照）、滑雪广告系列（3 支原创广告成片与卡点表）、
                     龙珠两集（完整一集：提示词、定妆图、出片脚本、拼片表、字幕、成片预览）、
                     大疆无人机广告系列（4 支粉丝自制概念片 1080p 预览与 1:1 去颗粒对照图，非官方）
测试/                回归测试（不用显卡，也不用 ComfyUI）
docs/                工作流怎么搭、参考图怎么出、放大（可选）、效果 GIF
config.example.json  出片连接配置样例
```

改了库或工具之后跑一遍测试：

```bash
python3 -m unittest discover -s 测试
```

它会核对三件事：A 级来源全部通过检查、B 级全部不通过；`镜头块.json` 和 `库对照.md` 与来源一致（改了来源要重跑 `工具/建库.py`）；`出片.py` 在连不上、被 ComfyUI 拒绝、任务丢失时都会停下来说明原因。

## 许可与致谢

- `工具/` 中的代码采用 [MIT](LICENSE)。
- 本项目的提示词库（`库/`、`库对照.md`）和演示 GIF（`docs/效果/`）采用 [CC BY-NC 4.0](库/LICENSE.md)。署名、修改标注和第三方来源见许可说明。商用见下面的“[商用](#商用)”。
- **致谢**
  - BUNNY 作者（Hugging Face [JOKER141](https://huggingface.co/JOKER141)，Civitai 上叫 FourBunny）：三个打斗 LoRA；16 个招牌写法学自作者的演示提示词（库里只收了短语，原文不随仓库发布）；我们的工作流是在作者公开的 SelfLift 工作流基础上改的（仓库不放工作流文件，只写搭法）。
  - [MiniMax H3](https://huggingface.co/MiniMaxAI/MiniMax-H3) 和 [Comfy-Org](https://huggingface.co/Comfy-Org/MiniMax-H3) 的 ComfyUI 版本；turbo LoRA 的打包者 [drbaph](https://huggingface.co/drbaph/MiniMax-H3-Turbo-Lora-ComfyUI)；混合主模型 [smhfacct](https://huggingface.co/smhfacct/Minimax-H3-fl2va-ref2va-hybrid-models)；潜空间放大器 [LBH-123-AI](https://huggingface.co/LBH-123-AI/Minimax_h3_latent_Upscaler)；以及上面三个插件的作者。
- **请勿**用来生成侵犯他人版权的角色内容并商用，或冒用真人形象。`库/` 里的日漫来源（日漫A/B/C）已经去掉了角色名、招式名和能认出角色的外形描述。
- `样例/龙珠两集/` 是非商业的同人技术测试，保留了原文提示词和 AI 生成的同人定妆图，只为说明一整集怎么做。《龙珠》及其角色版权归原作者鸟山明、集英社、东映动画所有，本仓库与版权方无关；这部分不适用 CC BY-NC 4.0 的再授权，请勿商用。
- `样例/大疆无人机广告系列/` 是非商业的粉丝自制概念片（画面右上角全程标有 `概念片 / Fan-made`），非大疆官方出品，仅作技术演示；DJI 及各机型商标归大疆创新科技有限公司所有，本仓库与品牌方无关，请勿商用。

### 商用

想把出的片拿去商用（包括照 [广告后期.md](广告后期.md) 做广告），要分别看下面几层许可：

1. **本库的提示词**：CC BY-NC 4.0，只许可非商业使用。`工具/` 里的代码是 MIT，不受这条限制。
2. **MiniMax H3 模型**：按 [ComfyUI 官方文档](https://docs.comfy.org/tutorials/video/minimax/minimax-h3)的说法，本地出的片要商用需要 MiniMax 的商用授权，通过 Comfy 获取；在 Comfy Cloud 上出的片已含商用权利。以官方最新说明为准。
3. **其他模型、LoRA 和插件**：各有各的许可（见上面的模型清单），用之前逐个看清楚。
