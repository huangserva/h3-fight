#!/bin/zsh
# 悟空 vs 沙鲁 50 秒（日语台词 + 变超三 + 一招决胜）。用法：./出一段.sh 段号(1–5) [名字后缀]
# 第 2 段起自动钉上一段末帧（读 当前末帧_<段-1>.png，出完自动更新）。每段出完先看片，满意再出下一段。
# 默认用本仓库的 工具/出片.py；把这个文件夹拷到别处时，先 export H3F=<h3-fight 目录>。
# --旧时间表：这批提示词是旧的 6 镜写法，现在的检查默认要 5 镜，不加会被拦下不提交。
cd ${0:A:h}
N=$1; SUF=${2:-}; R=参考图; T=${H3F:-${0:A:h}/../../..}/工具/出片.py
GK=$R/人物_悟空.png; GK3=$R/人物_悟空_超三.png; CELL=$R/人物_沙鲁_绿气.png; SC=$R/场景_沙鲁游戏擂台.png
case $N in
 1|2|3) A=(--参考图 $GK $SC $CELL);;
 4) A=(--参考图 $GK $SC $CELL --加参考图 $GK3 --非打斗 "变超三的变身段，不是打斗");;
 5) A=(--参考图 $GK3 $SC $CELL);;
 *) echo "段号只能是 1–5"; exit 1;;
esac
if (( N >= 2 )); then A+=(--首帧 $PWD/当前末帧_$((N-1)).png); fi
python3 $T j$N.txt --名字 gc_j$N$SUF --输出 . --旧时间表 $A > 出片_j$N$SUF.log 2>&1
ffmpeg -v error -y -sseof -0.1 -i gc_j$N$SUF.mp4 -update 1 -frames:v 1 gc_j${N}${SUF}_末帧.png
cp gc_j${N}${SUF}_末帧.png 当前末帧_$N.png
tail -3 出片_j$N$SUF.log
