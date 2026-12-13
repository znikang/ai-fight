# 小旅人（原創角色）

用 Blender 的 Python 模組（`pip install bpy`）產生，在這個資料夾裡執行：

1. `python3 rig.py`：讀遊戲的人形骨架，算出小孩比例的關節位置（`joints.json`）
2. `python3 model.py`：建模，存成 `character.blend`（可以直接用 Blender 打開修改）
3. `python3 export.py ../../web/assets/real/tabi.glb`：算蒙皮權重，輸出遊戲用的 GLB
4. `python3 render.py -- front,face,side,back 48`：算預覽圖

在 Blender 裡手動改過 `character.blend` 之後，只要重跑第 3 步。物件名稱的開頭決定它跟著哪根骨頭動（見 `export.py` 的 `rule`）。
