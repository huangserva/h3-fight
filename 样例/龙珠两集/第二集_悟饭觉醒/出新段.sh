#!/bin/zsh
# 150 秒版加的段。用法：./出新段.sh 段名 上一段末帧.png [名字后缀]   段名：3b 3s 3d 3e 3f 3c 4n 4b；换地点不钉首帧时第 2 个参数写 无
# 默认用本仓库的 工具/出片.py；拷到别处时先 export H3F=<h3-fight 目录>。--旧时间表 理由同 出一段.sh。
cd ${0:A:h}
K=$1; PREV=$2; SUF=${3:-}; R=参考图; T=${H3F:-${0:A:h}/../../..}/工具/出片.py
GH1=$R/人物_悟饭_超一_侧身.png; GH2=$R/人物_悟饭_超二_侧身.png; GK1=$R/人物_悟空_超一_侧身.png; GKB=$R/人物_悟空_黑发_侧身.png
PC=$R/人物_短笛_侧身.png; CELL=$R/人物_沙鲁_侧身.png; SC=$R/场景_擂台_战后.png; CJ=$R/人物_小沙鲁_侧身.png
VG=$R/人物_贝吉塔_侧身.png; TR=$R/人物_特兰克斯_侧身.png; KR=$R/人物_小林_侧身.png
case $K in
 3s) A=(--参考图 $CELL $SC $GH1 --加参考图 $VG $TR $KR $PC --非打斗 "沙鲁宣言：放小沙鲁前的过渡文戏");;
 3b) A=(--参考图 $GH1 $SC $CELL --加参考图 $PC);;
 3d) A=(--参考图 $CJ $SC $CELL --加参考图 $VG $TR $KR);;
 3e) A=(--参考图 $GK1 $SC $CJ --加参考图 $PC $GKB);;
 3f) A=(--参考图 $GH1 $SC $CJ --加参考图 $VG $TR $KR);;
 3c) A=(--参考图 $GH1 $SC $CJ --加参考图 $GK1 $GKB --非打斗 "最后一根稻草：悟饭喊、静默一拍的情绪段");;
 4n) A=(--参考图 $GH1 $SC $CELL --加参考图 $GH2 $CJ --非打斗 "悟饭变超二的变身段");;
 4b) A=(--参考图 $GH2 $SC $CJ --加参考图 $CELL);;
esac
F=(); [[ $PREV != 无 ]] && F=(--首帧 $PWD/$PREV)
python3 $T d$K.txt --名字 db_d$K$SUF --输出 . --旧时间表 $A $F > 出片_d$K$SUF.log 2>&1
ffmpeg -v error -y -sseof -0.1 -i db_d$K$SUF.mp4 -update 1 -frames:v 1 db_d${K}${SUF}_末帧.png
tail -3 出片_d$K$SUF.log
