#!/bin/zsh
# 用法：./出一段.sh 段号 [名字后缀]   第 2 段起自动钉上一段末帧（读 当前末帧_<段-1>.png，出完自动更新）
# 默认用本仓库的 工具/出片.py；把这个文件夹拷到别处时，先 export H3F=<h3-fight 目录>。
# --旧时间表：这批提示词是旧的 6 镜写法，现在的检查默认要 5 镜，不加会被拦下不提交。
cd ${0:A:h}
N=$1; SUF=${2:-}; R=参考图; T=${H3F:-${0:A:h}/../../..}/工具/出片.py
# d5.txt、d8.txt 就是重出过的 b 版写法，输出名带 b，和拼片脚本里的 db_d5b、db_d8b 对上
[[ -z $SUF && ( $N == 5 || $N == 8 ) ]] && SUF=b
GK3=$R/人物_悟空_超三_侧身.png; GKB=$R/人物_悟空_黑发_侧身.png; GH1=$R/人物_悟饭_超一_侧身.png; GH2=$R/人物_悟饭_超二_侧身.png
PC=$R/人物_短笛_侧身.png; CELL=$R/人物_沙鲁_侧身.png; SC=$R/场景_擂台_战后.png
case $N in
 1) A=(--参考图 $GK3 $SC $CELL);;
 2) A=(--参考图 $GK3 $SC $CELL --加参考图 $GKB);;
 3) A=(--参考图 $GH1 $SC $CELL --加参考图 $PC);;
 4) A=(--参考图 $GH1 $SC $CELL --加参考图 $GH2 --非打斗 "悟饭变超二的变身段");;
 5|7) A=(--参考图 $GH2 $SC $CELL);;
 6) A=(--参考图 $GH2 $SC $CELL --加参考图 $PC);;
 8) A=(--参考图 $GH2 $SC $CELL --加参考图 $GKB);;
esac
if (( N >= 2 )); then A+=(--首帧 $PWD/当前末帧_$((N-1)).png); fi
python3 $T d$N.txt --名字 db_d$N$SUF --输出 . --旧时间表 $A > 出片_d$N$SUF.log 2>&1
ffmpeg -v error -y -sseof -0.1 -i db_d$N$SUF.mp4 -update 1 -frames:v 1 db_d${N}${SUF}_末帧.png
cp db_d${N}${SUF}_末帧.png 当前末帧_$N.png   # 看片满意了再出下一段；不满意重出时带后缀，这里会被新的一版覆盖
tail -3 出片_d$N$SUF.log
