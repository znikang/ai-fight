# Reads the game's human skeleton, rescales bone offsets to child-like proportions, returns joints in Blender coords.
import numpy as np, pygltflib, json, sys
SRC = '../../web/assets/real/mannequin-female.glb'
def factor(name):
    n = name
    if n == 'pelvis': return None            # set from leg length
    if n.startswith('thigh'): return (0.72, 1.0, 1.0)   # hip width only (x), keep tiny offsets
    if n.startswith('calf'): return 0.60
    if n.startswith('foot'): return 0.60
    if n.startswith('ball'): return 0.62
    if n.startswith('spine_01'): return 0.62
    if n.startswith('spine'): return 0.64
    if n.startswith('neck'): return 0.60
    if n == 'head': return 0.37
    if n == 'head_leaf': return 1.0
    if n.startswith('clavicle'): return 0.62
    if n.startswith('upperarm'): return 0.80
    if n.startswith('lowerarm'): return 0.70
    if n.startswith('hand'): return 0.60
    return 0.46                               # fingers
def quat_mat(q):
    x, y, z, w = q
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)], [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)], [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])
def load():
    g = pygltflib.GLTF2().load(SRC)
    skin = g.skins[0]; joints = skin.joints
    parent = {}
    for i, n in enumerate(g.nodes):
        for c in (n.children or []): parent[c] = i
    return g, joints, parent
def chibi():
    g, joints, parent = load()
    name = {j: g.nodes[j].name for j in joints}
    T = {}
    for j in joints:
        n = g.nodes[j]; t = np.array(n.translation or [0, 0, 0], float); f = factor(n.name)
        if f is not None: t = t * np.array(f if isinstance(f, tuple) else (f, f, f))
        T[j] = t
    def world(j, cache={}):
        if j in cache: return cache[j]
        n = g.nodes[j]; M = np.eye(4); M[:3, :3] = quat_mat(n.rotation or [0, 0, 0, 1]) * np.array(n.scale or [1, 1, 1]); M[:3, 3] = T[j]
        p = parent.get(j)
        W = (world(p) if p in T else node_world(g, parent, p)) @ M if p is not None else M
        cache[j] = W; return W
    def node_world(g, parent, i):
        if i is None: return np.eye(4)
        n = g.nodes[i]; M = np.eye(4); M[:3, :3] = quat_mat(n.rotation or [0, 0, 0, 1]) * np.array(n.scale or [1, 1, 1]); M[:3, 3] = n.translation or [0, 0, 0]
        return node_world(g, parent, parent.get(i)) @ M
    # pelvis height: put the foot joint where a short leg wants it
    pel = [j for j in joints if name[j] == 'pelvis'][0]; foot = [j for j in joints if name[j] == 'foot_l'][0]; ball = [j for j in joints if name[j] == 'ball_l'][0]
    # the pelvis translation is in its parent's frame; solve by shifting along world Y through the parent
    Wp = node_world(g, parent, parent.get(pel)) if parent.get(pel) not in T else world(parent[pel])
    world.__defaults__[0].clear()
    cur = world(ball)[1, 3]
    T[pel] = T[pel] + np.linalg.inv(Wp[:3, :3]) @ np.array([0, 0.012 - cur, 0]); world.__defaults__[0].clear()
    W = {name[j]: world(j) for j in joints}
    return g, joints, T, W
def to_bl(p): return np.array([p[0], -p[2], p[1]])
if __name__ == '__main__':
    g, joints, T, W = chibi()
    out = {k: to_bl(v[:3, 3]).round(4).tolist() for k, v in W.items()}
    json.dump(out, open('./joints.json', 'w'))
    for k in ['pelvis','spine_01','spine_02','spine_03','neck_01','head','head_leaf','clavicle_l','upperarm_l','lowerarm_l','hand_l','middle_01_l','middle_04_leaf_l','thumb_02_l','thigh_l','calf_l','foot_l','ball_l','ball_leaf_l']: print(k, out[k])
