# 繪本風格的原創角色

`model.py` 用 Blender 的 Python 模組（`pip install bpy`）建出兩個原創角色，共用同一份腳本：

| 角色 | 建模 | 匯出 |
| --- | --- | --- |
| 小旅人 | `python3 model.py` → `character.blend` | `python3 export.py ../../web/assets/real/tabi.glb` |
| 阿烈 | `CHAR=rival python3 model.py` → `rival.blend` | `BLEND=./rival.blend python3 export.py ../../web/assets/real/rival.glb` |

步驟：

1. `python3 rig.py`：讀遊戲的人形骨架，算出小孩比例的關節位置（`joints.json`）
2. 建模（見上表）；`.blend` 可以直接用 Blender 打開修改
3. 匯出（見上表）：算蒙皮權重，寫出遊戲用的 GLB
4. `python3 render.py -- turn,front,back 32`：算預覽圖（加 `BLEND=./rival.blend` 看阿烈）

在 Blender 裡手動改過 `.blend` 之後，只要重跑匯出。物件名稱的開頭決定它跟著哪根骨頭動（見 `export.py` 的 `rule`）。
