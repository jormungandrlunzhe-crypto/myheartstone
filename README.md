# 地下城冒险 · 狗头人与地下世界 · 自由选择版

基于本机《炉石传说》资源制作的独立离线试制版。可进行八关冒险，
战后自由选择全部本机版本的可收集卡牌，允许跨职业、重复选择，
并可从地下城宝藏目录自由选择宝藏。当前尚未完整复刻原版规则与动画。

## 运行

Windows 上安装 Python 3、Tkinter 和 Pillow（`py -m pip install -r requirements.txt`），
然后双击 `启动地下城冒险.bat`，或运行 `pyw dungeon_start.pyw`。
无需安装原游戏、战网或联网。个人进度保存在 `data/dungeon-autosave.json`，
该文件已被 Git 排除。

## 操作

拖动或点击手牌出牌；将我方角色拖向目标攻击；悬停卡牌可看效果，
右键打开完整说明。战后用“挑选全部宝藏”和“从全部卡牌中选”决定奖励。

## 现状与验证

卡牌目录含 7,406 条定义，宝藏目录含 44 项；其中 319 条可收集卡牌
和 37 项宝藏已接入对战。未接入效果的卡牌可以收藏，但开始下一场战斗前
会提示替换。关卡、首领牌组与卡牌数值尚不能视为原版的精确复原。

运行 `py -m unittest discover -s tests -p test_dungeon.py` 和
`py tests/dungeon_ui_smoke.py` 可检查规则与界面流程。

## 素材

仅包含运行所需的精选客户端贴图、插画和界面音效，未包含完整游戏本体。
`assets/dungeon/card-art.json` 与 `assets/dungeon/ui/manifest.json`
记录对应资源包和哈希。游戏素材归其原权利人所有；本仓库作为个人私有备份保存。
