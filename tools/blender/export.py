# Bakes the Blender character, computes skin weights against the game's skeleton and writes a GLB.
import bpy, numpy as np, pygltflib, json, sys, re
sys.path.insert(0, '/home/claude/bl'); import rig
import os
bpy.ops.wm.open_mainfile(filepath=os.environ.get('BLEND', './character.blend'))
g, joints, T, W = rig.chibi()
names = [g.nodes[j].name for j in joints]; JI = {n: i for i, n in enumerate(names)}
JP = {n: rig.to_bl(W[n][:3, 3]) for n in names}          # joint positions, Blender coords
def sstep(x): x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)
def chain(P, pts, bones, half):
    """Weights along a chain of joints: bones[i] owns the stretch after pts[i]; blend across each inner joint."""
    w = np.zeros((len(P), len(names)), np.float32); axis = pts[-1] - pts[0]; L = np.linalg.norm(axis); axis = axis / L
    t = (P - pts[0]) @ axis; cuts = [float((p - pts[0]) @ axis) for p in pts[1:len(bones)]]
    own = np.zeros((len(P), len(bones)), np.float32); own[:, 0] = 1
    for i, c in enumerate(cuts):
        k = sstep((t - (c - half)) / (2 * half)); own[:, i + 1] = k
    for i in range(len(bones)):
        nxt = own[:, i + 1] if i + 1 < len(bones) else 0
        w[:, JI[bones[i]]] = own[:, i] - nxt if i else 1 - nxt
    return w
def rule(name, P):
    w = np.zeros((len(P), len(names)), np.float32); m = re.search(r'_(l|r)$', name); s = m.group(1) if m else None
    one = lambda b: w.__setitem__((slice(None), JI[b]), 1) or w
    if name.startswith(('head', 'ear', 'eye', 'blush', 'lash', 'brow', 'mouth', 'nose', 'hair')): return one('head')
    if name.startswith('neck'):
        pts = [np.array([0, 0, JP['spine_03'][2]]), np.array([0, 0, JP['neck_01'][2]]), np.array([0, 0, JP['head'][2]]), np.array([0, 0, 2.0])]
        return chain(P * np.array([0, 0, 1]), pts, ['spine_03', 'neck_01', 'head'], 0.015)
    if name.startswith(('scarf', 'pack')): return one('spine_03')
    if name.startswith(('coat', 'toggle')):
        pts = [np.array([0, 0, JP[b][2]]) for b in ('pelvis', 'spine_01', 'spine_02', 'spine_03')] + [np.array([0, 0, 0.9])]
        return chain(P * np.array([0, 0, 1]), pts, ['pelvis', 'spine_01', 'spine_02', 'spine_03'], 0.035)
    if name.startswith('sleeve'): return chain(P, [JP[f'upperarm_{s}'], JP[f'lowerarm_{s}'], JP[f'hand_{s}'], JP[f'middle_01_{s}']], [f'upperarm_{s}', f'lowerarm_{s}', f'hand_{s}'], 0.03)
    if name.startswith('finger_'):
        f = name.split('_')[1]; b = [f'{f}_0{k}_{s}' for k in (1, 2, 3)]
        return chain(P, [JP[b[0]], JP[b[1]], JP[b[2]], JP[f'{f}_04_leaf_{s}']], b, 0.006)
    if name.startswith(('cuff', 'hand', 'thumb')): return one(f'hand_{s}')
    if name.startswith(('leg', 'boot', 'shorts')):
        pts = [JP[f'thigh_{s}'], JP[f'calf_{s}'], JP[f'foot_{s}'], JP[f'foot_{s}'] - np.array([0, 0, 0.2])]
        return chain(P * np.array([0, 0, 1]), [p * np.array([0, 0, 1]) for p in pts], [f'thigh_{s}', f'calf_{s}', f'foot_{s}'], 0.03)
    if name.startswith(('foot', 'toe', 'sole')): return one(f'foot_{s}')
    raise SystemExit('no skin rule for ' + name)

dg = bpy.context.evaluated_depsgraph_get(); groups = {}
for ob in bpy.data.collections['Character'].objects:
    me = ob.evaluated_get(dg).to_mesh(); me.calc_loop_triangles()
    P = np.array([ob.matrix_world @ v.co for v in me.vertices], np.float32)
    tri = np.array([t.vertices[:] for t in me.loop_triangles], np.uint32)
    # smooth vertex normals (area weighted)
    fn = np.cross(P[tri[:, 1]] - P[tri[:, 0]], P[tri[:, 2]] - P[tri[:, 0]]); N = np.zeros_like(P)
    for k in range(3): np.add.at(N, tri[:, k], fn)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    Wt = rule(re.sub(r'_-?\d+(\.\d+)?$', lambda m: '_l' if not m.group(0).startswith('_-') else '_r', ob.name) if ob.name.startswith(('ear', 'eye', 'blush', 'lash', 'brow')) else ob.name, P)
    mat = ob.data.materials[0].name; G = groups.setdefault(mat, dict(P=[], N=[], W=[], I=[], n=0))
    col = me.color_attributes.get('Col'); C = np.array([col.data[i].color[:3] for i in range(len(me.vertices))], np.float32) if col else np.ones((len(P), 3), np.float32)
    G.setdefault('C', []).append(C)
    G['P'].append(P); G['N'].append(N); G['W'].append(Wt); G['I'].append(tri + G['n']); G['n'] += len(P)
    ob.evaluated_get(dg).to_mesh_clear()

blob = bytearray(); views = []; accs = []
def add(arr, ctype, atype, target=None, minmax=False):
    while len(blob) % 4: blob.append(0)
    b = arr.tobytes(); views.append(pygltflib.BufferView(buffer=0, byteOffset=len(blob), byteLength=len(b), target=target)); blob.extend(b)
    a = pygltflib.Accessor(bufferView=len(views) - 1, componentType=ctype, count=len(arr), type=atype)
    if minmax: a.min = arr.min(0).tolist(); a.max = arr.max(0).tolist()
    accs.append(a); return len(accs) - 1
conv = lambda A: np.stack([A[:, 0], A[:, 2], -A[:, 1]], 1).astype(np.float32)
prims = []; mats = []
PAL = {m.name: tuple(m.diffuse_color) for m in bpy.data.materials}
for mat, G in groups.items():
    P = np.concatenate(G['P']); N = np.concatenate(G['N']); Wt = np.concatenate(G['W']); I = np.concatenate(G['I']).reshape(-1)
    order = np.argsort(-Wt, 1)[:, :4]; w4 = np.take_along_axis(Wt, order, 1); w4 /= w4.sum(1, keepdims=True); j4 = np.where(w4 > 0, order, 0).astype(np.uint8)
    attrs = pygltflib.Attributes(POSITION=add(conv(P), 5126, 'VEC3', 34962, True), NORMAL=add(conv(N), 5126, 'VEC3', 34962),
                                 COLOR_0=add(np.concatenate(G['C']), 5126, 'VEC3', 34962), JOINTS_0=add(j4, 5121, 'VEC4', 34962), WEIGHTS_0=add(w4.astype(np.float32), 5126, 'VEC4', 34962))
    prims.append(pygltflib.Primitive(attributes=attrs, indices=add(I.astype(np.uint32).reshape(-1, 1), 5125, 'SCALAR', 34963), material=len(mats)))
    mats.append(pygltflib.Material(name=mat, pbrMetallicRoughness=pygltflib.PbrMetallicRoughness(baseColorFactor=list(PAL[mat]), metallicFactor=0, roughnessFactor=0.9)))
ibm = np.stack([np.linalg.inv(W[n]).T for n in names]).astype(np.float32).reshape(-1, 16)
ibm_acc = add(ibm, 5126, 'MAT4')
for j in joints: g.nodes[j].translation = [float(x) for x in T[j]]
mesh_node = None
for i, n in enumerate(g.nodes):
    if n.mesh is not None:
        if n.skin is not None and mesh_node is None: mesh_node = i; n.mesh = 0; n.name = 'Character'
        else: n.mesh = None
g.meshes = [pygltflib.Mesh(name='Tabi', primitives=prims)]; g.materials = mats; g.textures = []; g.images = []; g.samplers = []; g.animations = []
g.skins = [pygltflib.Skin(joints=joints, inverseBindMatrices=ibm_acc, skeleton=g.skins[0].skeleton)]
g.accessors = accs; g.bufferViews = views; g.buffers = [pygltflib.Buffer(byteLength=len(blob))]; g.set_binary_blob(bytes(blob))
g.extensionsUsed = []; g.extensionsRequired = []
out = sys.argv[-1]; g.save_binary(out); print('wrote', out, len(blob) // 1024, 'KB', 'verts', sum(G['n'] for G in groups.values()), 'prims', len(prims))
