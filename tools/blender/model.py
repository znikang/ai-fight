# Original storybook-style child adventurer, built with Blender's Python API around the game's skeleton joints.
import bpy, bmesh, json, math, sys, os
CHAR = os.environ.get('CHAR', 'tabi')            # which character to build: tabi (the traveller) or rival
RIVAL = CHAR == 'rival'
from mathutils import Vector, Matrix
J = {k: Vector(v) for k, v in json.load(open('./joints.json')).items()}
bpy.ops.wm.read_factory_settings(use_empty=True)
COL = bpy.data.collections.new('Character'); bpy.context.scene.collection.children.link(COL)

PAL = dict(skin=(0.93, 0.79, 0.66), blush=(0.88, 0.62, 0.55), hair=(0.25, 0.30, 0.33), hair2=(0.31, 0.37, 0.39),
           white=(0.95, 0.93, 0.88), iris=(0.45, 0.60, 0.52), iris2=(0.22, 0.34, 0.31), dark=(0.16, 0.12, 0.12), mouth=(0.50, 0.24, 0.22),
           coat=(0.47, 0.50, 0.36), coat2=(0.36, 0.39, 0.29), trim=(0.82, 0.76, 0.62), scarf=(0.63, 0.32, 0.26), legs=(0.36, 0.33, 0.37),
           boot=(0.38, 0.27, 0.20), boot2=(0.26, 0.19, 0.15), pack=(0.52, 0.40, 0.28), metal=(0.62, 0.57, 0.42), patch=(0.60, 0.52, 0.40))
PAL['shirt'] = (0.82, 0.77, 0.66)
if RIVAL:                                       # the rival: ash-blond, tanned, dark blue tunic over a pale shirt, long trousers, black boots
    PAL.update(skin=(0.86, 0.70, 0.56), blush=(0.80, 0.55, 0.47), hair=(0.74, 0.70, 0.62), hair2=(0.84, 0.80, 0.72), iris=(0.64, 0.34, 0.24), iris2=(0.36, 0.17, 0.13),
               coat=(0.28, 0.33, 0.43), coat2=(0.21, 0.25, 0.33), scarf=(0.62, 0.27, 0.21), legs=(0.34, 0.28, 0.23), boot=(0.23, 0.21, 0.21), boot2=(0.14, 0.13, 0.13),
               pack=(0.45, 0.33, 0.24), metal=(0.56, 0.57, 0.60), patch=(0.42, 0.40, 0.46), mouth=(0.42, 0.20, 0.18))
MATS = {}
def mat(name):
    if name in MATS: return MATS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    c = PAL[name]; b.inputs['Base Color'].default_value = (c[0] ** 2.2, c[1] ** 2.2, c[2] ** 2.2, 1); b.inputs['Roughness'].default_value = 0.9
    for k in ('Specular IOR Level',):
        if k in b.inputs: b.inputs[k].default_value = 0.15
    nt = m.node_tree; at = nt.nodes.new('ShaderNodeAttribute'); at.attribute_name = 'Col'; mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'
    mx.inputs[0].default_value = 1; mx.inputs[6].default_value = b.inputs['Base Color'].default_value; nt.links.new(at.outputs['Color'], mx.inputs[7]); nt.links.new(mx.outputs[2], b.inputs['Base Color'])
    m.diffuse_color = (c[0] ** 2.2, c[1] ** 2.2, c[2] ** 2.2, 1); MATS[name] = m; return m

def finish(bm, name, material, subsurf=0, smooth=True, ref=None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if ref is not None:                      # open surfaces: make sure the faces point away from ref (a point, or a function of the face centre)
        tot = sum(f.normal.dot(f.calc_center_median() - (ref(f.calc_center_median()) if callable(ref) else ref)) * f.calc_area() for f in bm.faces)
        if tot < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); COL.objects.link(ob); me.materials.append(mat(material))
    for p in me.polygons: p.use_smooth = smooth
    if subsurf: m = ob.modifiers.new('sub', 'SUBSURF'); m.levels = subsurf; m.render_levels = subsurf
    return ob

def ball(name, c, r, material, seg=32, rings=16, rot=None, subsurf=0):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=1)
    r = Vector(r) if hasattr(r, '__len__') else Vector((r, r, r))
    M = Matrix.Translation(Vector(c)) @ (rot or Matrix.Identity(4)) @ Matrix.Diagonal((r.x, r.y, r.z, 1))
    bmesh.ops.transform(bm, matrix=M, verts=bm.verts); return finish(bm, name, material, subsurf)

def frame(t, up):
    t = t.normalized(); s = t.cross(up)
    if s.length < 1e-4: s = t.cross(Vector((1, 0, 0)))
    s.normalize(); n = s.cross(t).normalized(); return s, n

FS = 1.0
def tube(name, pts, radii, material, seg=20, up=Vector((0, -1, 0)), flat=1.0, caps=(True, True), subsurf=0, outward=None):
    """Rings along a polyline. radii: per point radius (side axis); flat: thickness ratio along the other axis."""
    pts = [Vector(p) for p in pts]; bm = bmesh.new(); rings = []
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)])
        u = outward(p) if outward else up
        s, n = frame(t, u); r = radii[i]; fl = flat[i] if hasattr(flat, '__len__') else flat
        rings.append([bm.verts.new(p + s * math.cos(a) * r + n * math.sin(a) * r * fl) for a in [2 * math.pi * k / seg for k in range(seg)]])
    for a, b in zip(rings, rings[1:]):
        for k in range(seg): bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))
    for end, ring, sign in ((0, rings[0], -1), (1, rings[-1], 1)):
        if not caps[end]: continue
        i = 0 if end == 0 else len(pts) - 1
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized() * sign
        c = bm.verts.new(pts[i] + t * radii[i] * 0.35)
        for k in range(seg):
            f = (ring[k], ring[(k + 1) % seg], c); bm.faces.new(f if sign > 0 else f[::-1])
    return finish(bm, name, material, subsurf)

def lathe(name, profile, material, center=(0, 0), seg=40, sy=1.0, subsurf=0, cap_top=False, cap_bottom=False, sy_fn=None, off_fn=None, mod=None):
    """profile: [(radius, z)] bottom to top, revolved around Z at center; sy squashes front-back."""
    bm = bmesh.new(); rings = []
    for r, z in profile:
        k = sy_fn(z) if sy_fn else sy; oy = off_fn(z) if off_fn else 0
        ring = []
        for a in [2 * math.pi * i / seg for i in range(seg)]:
            rr, zz = mod(a, z, r, len(rings)) if mod else (r, z)
            ring.append(bm.verts.new((center[0] + math.cos(a) * rr, center[1] + oy + math.sin(a) * rr * k, zz)))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for k in range(seg): bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))
    if cap_top: bm.faces.new(rings[-1])
    if cap_bottom: bm.faces.new(rings[0][::-1])
    return finish(bm, name, material, subsurf, ref=lambda c: Vector((center[0], center[1], c.z)))

# ---------------------------------------------------------------- head
HR = Vector((0.190, 0.178, 0.180)); HC = Vector((0, J['head'].y - 0.012, J['head'].z + 0.172)); HS = HR.x / 0.212
def ss(a, b, x): t = max(0.0, min(1.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)
# Head profile, by height h (-1 chin .. +1 crown): half-width, and depth to the front and to the back.
# Round skull, full cheeks that stay wide down to the mouth, then a quick taper to a small chin; flat face, skull reaching back.
def prof(h):                                  # simple round head: a ball, a touch fuller at the cheeks, a touch shallower at the face
    c = math.sqrt(max(0.0, 1 - h * h))
    if h >= 0: return c, c * 0.95, c * 1.05
    u = -h
    return c * (1 + 0.05 * math.sin(math.pi * u)), c * 0.95, c * (1.05 - 0.10 * ss(0.3, 1.0, u))
LOW = 0.92
def face_n(h): return 2.0                     # round cross-section all the way down
def head_pt(h, a):                            # a: 0 = front, +pi/2 = character's left
    side, front, back = prof(h); c, s_ = math.cos(a), math.sin(a)
    if c > 0:
        e = 2 / face_n(h)
        return Vector((side * HR.x * math.copysign(abs(s_) ** e, s_), -front * HR.y * c ** e, h * HR.z * (LOW if h < 0 else 1)))
    return Vector((side * HR.x * s_, -back * HR.y * c, h * HR.z * (LOW if h < 0 else 1)))
def on_head(d, k=1.0):                        # surface point along direction d from the head centre, scaled by k
    d = Vector(d).normalized(); dh = math.hypot(d.x, d.y); yaw = math.atan2(d.x, -d.y)
    def at(h):                                # point on the ring at height h whose bearing matches yaw
        lo, hi = (0.0, math.pi) if yaw >= 0 else (-math.pi, 0.0)
        for _ in range(26):
            a = (lo + hi) / 2; p = head_pt(h, a)
            if math.atan2(p.x, -p.y) < yaw: lo = a
            else: hi = a
        return head_pt(h, (lo + hi) / 2)
    lo, hi = -0.9995, 0.9995
    for _ in range(30):
        h = (lo + hi) / 2; p = at(h)
        if p.z * dh > d.z * math.hypot(p.x, p.y): hi = h
        else: lo = h
    return HC + p * k
def head_dir(yaw, pitch): return Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)))
bm = bmesh.new(); rows = []; NA = 56
hs = [math.sin(math.pi * (i / 40 - 0.5)) for i in range(1, 40)]
for h in hs: rows.append([bm.verts.new(HC + head_pt(h, 2 * math.pi * k / NA)) for k in range(NA)])
for r0, r1 in zip(rows, rows[1:]):
    for k in range(NA): bm.faces.new((r0[k], r0[(k + 1) % NA], r1[(k + 1) % NA], r1[k]))
bot = bm.verts.new(HC + Vector((0, -0.012, -HR.z * 0.985 * LOW))); topv = bm.verts.new(HC + Vector((0, 0, HR.z)))
for k in range(NA): bm.faces.new((bot, rows[0][(k + 1) % NA], rows[0][k])); bm.faces.new((topv, rows[-1][k], rows[-1][(k + 1) % NA]))
head = finish(bm, 'head', 'skin', subsurf=1)
for sx in (-1, 1): ball(f'ear_{sx}', on_head(head_dir(sx * 1.50, -0.16), 0.985), (0.018, 0.026, 0.038), 'skin', seg=16, rings=10)
tube('neck', [(0, J['neck_01'].y - 0.004, J['neck_01'].z - 0.03), (0, J['neck_01'].y - 0.006, J['neck_01'].z + 0.03), (0, J['head'].y + 0.004, J['head'].z + 0.04)], [0.044, 0.040, 0.042], 'skin', seg=16, up=Vector((0, -1, 0)), subsurf=1)

def decal(name, yaw, pitch, w, h, material, lift, n=28, rings=6, tilt=0.0, shape=None):
    w *= FS; h *= FS
    c = head_dir(yaw, pitch); right = Vector((0, 0, 1)).cross(c).normalized(); upv = c.cross(right).normalized()
    R = HR.x; bm = bmesh.new(); prev = None; center = bm.verts.new(on_head(c, 1 + lift))
    for j in range(1, rings + 1):
        ring = []
        for i in range(n):
            a = 2 * math.pi * i / n; ca, sa = math.cos(a), math.sin(a)
            if shape: ca, sa = shape(ca, sa)
            x, y = ca * w * j / rings, sa * h * j / rings
            x, y = x * math.cos(tilt) - y * math.sin(tilt), x * math.sin(tilt) + y * math.cos(tilt)
            ring.append(bm.verts.new(on_head(c + right * (x / R) + upv * (y / R), 1 + lift)))
        for i in range(n):
            if prev is None: bm.faces.new((center, ring[i], ring[(i + 1) % n]))
            else: bm.faces.new((prev[i], ring[i], ring[(i + 1) % n], prev[(i + 1) % n]))
        prev = ring
    return finish(bm, name, material, ref=HC)

FS = HR.x / 0.168                               # face features were sized for a smaller head
# eyes: smaller, with a flat heavy upper lid and a tall iris, set a little apart
EY, EP = 0.42, -0.25                          # eyes set wide and low on a broad face
PAL['brow'] = PAL['hair']; PAL['hl'] = PAL['white']; PAL['skin2'] = (0.84, 0.68, 0.56); PAL['teeth'] = (0.97, 0.95, 0.90); PAL['iris3'] = (0.66, 0.78, 0.66)
if RIVAL: PAL['iris3'] = (0.82, 0.54, 0.40); PAL['brow'] = (0.46, 0.40, 0.33)
LIDK = 0.58 if RIVAL else 0.94                 # how much of the eye the upper lid cuts off
for sx in (-1, 1):
    decal(f'eye_white_{sx}', sx * EY, EP, 0.0345, 0.0365, 'white', 0.0050, shape=lambda ca, sa: (ca, sa * LIDK if sa > 0 else sa), tilt=(-sx * 0.16 if RIVAL else 0.0))
    cx, cp = sx * (EY - 0.012), EP - 0.006
    decal(f'eye_iris_{sx}', cx, cp, 0.0235, 0.0265, 'iris', 0.0062, shape=lambda ca, sa: (ca, sa * (LIDK + 0.06) if sa > 0 else sa))
    decal(f'eye_iris3_{sx}', cx, cp - 0.030, 0.0165, 0.0150, 'iris3', 0.0074)                 # lighter lower half
    decal(f'eye_iris2_{sx}', cx, cp + 0.050, 0.0225, 0.0130, 'iris2', 0.0086, shape=lambda ca, sa: (ca * (1 - 0.25 * max(0, sa)), (sa if sa > 0 else sa * 0.25) * (0.5 if RIVAL else 1)))   # lid shadow on the iris
    decal(f'eye_pupil_{sx}', cx, cp - 0.004, 0.0080, 0.0125, 'dark', 0.0098)
    decal(f'eye_hl_{sx}', cx + 0.060, cp + (0.030 if RIVAL else 0.060), 0.0062 * (0.7 if RIVAL else 1), 0.0068 * (0.7 if RIVAL else 1), 'hl', 0.0110)
    # thick arched upper lid, heaviest in the middle, with a small flick at the outer corner
    lash = [on_head(head_dir(sx * (EY + a * 0.215), EP + (0.150 - 0.040 * a * a + 0.05 * a if RIVAL else 0.215 - 0.105 * a * a) - (0.10 * (a - 0.8) if a > 0.8 else 0)), 1.012) for a in [x / 7 - 1 for x in range(15)]]
    tube(f'lash_{sx}', lash, [(0.0016 + 0.0052 * math.sin(math.pi * i / 14) ** 0.6) * FS for i in range(15)], 'dark', seg=8, outward=lambda p: (p - HC), flat=0.5)
    low = [on_head(head_dir(sx * (EY + a * 0.15), EP - 0.225 + 0.035 * a * a), 1.010) for a in [x / 3 - 1 for x in range(7)]]
    tube(f'lash_low_{sx}', low, [0.0005, 0.0011, 0.0014, 0.0014, 0.0014, 0.0011, 0.0005], 'dark', seg=6, outward=lambda p: (p - HC), flat=0.5)
    brow = [on_head(head_dir(sx * (EY - 0.17 + a * 0.34), EP + ((0.235 + 0.11 * a) if RIVAL else (0.36 + 0.035 * math.sin(math.pi * a) + 0.02 * a))), 1.008) for a in [x / 5 for x in range(6)]]
    tube(f'brow_{sx}', brow, [r * (1.9 if RIVAL else 1) for r in (0.0016, 0.0028, 0.0030, 0.0028, 0.0022, 0.0010)], 'brow', seg=8, outward=lambda p: (p - HC), flat=0.5)
    for i in range(0 if RIVAL else 3):
        st = [on_head(head_dir(sx * (0.76 + 0.07 * i) + 0.02 * k, -0.52 - 0.06 * k), 1.006) for k in (0, 1)]
        tube(f'blush_{sx}_{i}', st, [0.0014, 0.0014], 'blush', seg=6, outward=lambda p: (p - HC), flat=0.4)
# open, cheerful mouth: dark inside, a strip of upper teeth
mshape = lambda ca, sa: (ca * (1.0 if sa > 0 else 0.80 + 0.2 * (1 + sa)), sa * 0.55 if sa > 0 else sa)
if RIVAL:                                       # a closed, lopsided smirk
    sm = [on_head(head_dir(a * 0.20, -0.66 + 0.035 * a + 0.02 * a * a), 1.008) for a in [x / 5 - 1 for x in range(11)]]
    tube('mouth', sm, [0.0010 + 0.0022 * math.sin(math.pi * i / 10) for i in range(11)], 'mouth', seg=6, outward=lambda p: (p - HC), flat=0.5)
else:
    decal('mouth', 0.0, -0.68, 0.0560, 0.0340, 'mouth', 0.0050, shape=mshape, n=40, rings=8)
    decal('mouth_teeth', 0.0, -0.615, 0.0450, 0.0090, 'teeth', 0.0064, shape=lambda ca, sa: (ca, sa * 0.5 if sa > 0 else sa), n=40)
decal('nose', 0.0, -0.50, 0.0030, 0.0022, 'blush', 0.0050)

# ---------------------------------------------------------------- hair
def strand(name, dirs, lifts, widths, material='hair', thick=0.42, seg=12):
    extra = 0.016 if material == 'hair2' else 0.0
    pts = [on_head(d, 1 + l + extra * min(1, i / 2)) for i, (d, l) in enumerate(zip(dirs, lifts))]
    return tube(name, pts, [w * HS for w in widths], material, seg=seg, outward=lambda p: (p - HC), flat=thick, subsurf=1)
def arc(a, b, n): return [a.lerp(b, i / (n - 1)).normalized() for i in range(n)]
CROWN = head_dir(0.0, 1.22); CROWN.y += 0.25; CROWN.normalize()
bm = bmesh.new(); grid = {}
NY, NP = 48, 22
for jy in range(NY):
    yaw = -math.pi + 2 * math.pi * jy / NY
    for jp in range(NP + 1):
        pitch = -0.50 + (1.52 + 0.50) * jp / NP
        if abs(yaw) < 1.22 and pitch < 0.58 - 0.12 * (abs(yaw) / 1.22) ** 2: continue      # leave the face open
        grid[(jy, jp)] = bm.verts.new(on_head(head_dir(yaw, pitch), 1.045))
for jy in range(NY):
    for jp in range(NP):
        q = [grid.get((jy, jp)), grid.get(((jy + 1) % NY, jp)), grid.get(((jy + 1) % NY, jp + 1)), grid.get((jy, jp + 1))]
        if all(q): bm.faces.new(q)
finish(bm, 'hair_cap', 'hair', ref=HC)
# Hair: layered spikes. A side-swept fringe from a parting, a crown of spikes that lift off the head and flick up,
# a shorter layer underneath at the nape, sideburns, and one cowlick.
def lock(name, dirs, lifts, widths, material='hair', thick=0.50, flick=None, seg=12):
    extra = 0.016 if material == 'hair2' else 0.0
    n = len(dirs); pts = []
    for i, (d, l) in enumerate(zip(dirs, lifts)):
        p = on_head(d, 1 + l + extra * min(1, i / 2))
        if flick: p = p + Vector(flick) * (i / (n - 1)) ** 2.2
        pts.append(p)
    return tube(name, pts, [w * HS for w in widths], material, seg=seg, outward=lambda p: (p - HC), flat=thick, subsurf=1)
def taper(w, n, peak=0.45):                    # width along a lock: swells to a peak, then a long sharp point
    out = []
    for t in range(n):
        x = t / (n - 1); out.append(w * (math.sin(math.pi * min(1, x / (2 * peak))) if x < peak else (1 - ((x - peak) / (1 - peak)) ** 1.6)) + 0.0015)
    return out
PART = head_dir(0.55, 1.02)                    # parting, off to the character's left
def tabi_fringe():
    fringe = [(-1.08, 0.16, 0.074, 'hair', 0.0), (-0.74, 0.02, 0.080, 'hair2', 0.0), (-0.40, 0.10, 0.074, 'hair', 0.0), (-0.10, -0.12, 0.066, 'hair2', 0.0),
              (0.20, 0.14, 0.070, 'hair', 0.0), (0.52, 0.26, 0.064, 'hair2', 0.0), (0.86, 0.30, 0.066, 'hair', 0.0)]
    for i, (yaw, pitch, w, m, _) in enumerate(fringe):
        ds = arc(PART, head_dir(yaw, pitch), 10); n = len(ds)
        lock(f'hair_bang_{i}', ds, [0.055 + 0.075 * math.sin(math.pi * t / (n - 1)) + 0.045 * (t / (n - 1)) ** 2 for t in range(n)], taper(w, n, 0.5), m,
             flick=(-0.012, -0.010, -0.004))
    # sides and back are swept UP: two rows of locks rooted low on the head, running up it and flicking out and up at the tips
def upswept(tag, n, root, tip, w, lift_tip, up, y0=1.12, face=True):
    for i in range(n):
        yaw = y0 + (2 * math.pi - 2 * y0) * i / (n - 1); m = 'hair2' if i % 2 else 'hair'
        back = 1 if yaw < math.pi else -1                                  # every lock is combed up AND towards the back of the head
        lean = back * 0.34 * min(1.0, abs(yaw - math.pi) / 1.2) + 0.08 * math.sin(i * 2.1)
        fr = ss(1.25, 2.0, abs(yaw - math.pi)) if face else 0.0                              # locks nearest the face are smaller and start higher
        r0 = root + 0.07 * math.sin(i * 1.9) + 0.22 * fr; t1 = tip + 0.10 * math.cos(i * 1.7)
        ds = [head_dir(yaw + lean * (k / 7) ** 1.5, r0 + (t1 - r0) * k / 7) for k in range(8)]
        out = head_dir(yaw + lean, 0.0)
        ws = [w * (1 - 0.35 * fr) * (0.55 + 0.45 * math.sin(math.pi * min(1, k / 7 / 0.5) / 2)) * (1 - max(0, (k / 7 - 0.3) / 0.7) ** 1.5) + 0.0015 for k in range(8)]
        lock(f'hair_{tag}_{i}', ds, [0.040 + 0.035 * (1 - 0.5 * fr) * (k / 7) + lift_tip * (1 - 0.4 * fr) * (k / 7) ** 2.2 for k in range(8)], ws, m, thick=0.44,
             flick=(out.x * 0.028, out.y * 0.028, up + 0.015 * math.sin(i * 3.1)))
def tabi_hair():
    tabi_fringe()
    upswept('low', 14, -0.46, 0.24, 0.090, 0.13, 0.040)
    upswept('mid', 12, -0.08, 0.68, 0.088, 0.18, 0.055, y0=1.20)
    # crown: a few spikes combed straight back and up
    for i in range(5):
        yaw = math.pi + (i - 2) * 0.42; out = head_dir(yaw, 0.0)
        ds = arc(PART, head_dir(yaw, 0.80 + 0.08 * math.sin(i * 2.0)), 8); n = len(ds)
        lock(f'hair_spike_{i}', ds, [0.06 + 0.06 * (t / (n - 1)) + 0.20 * (t / (n - 1)) ** 3 for t in range(n)], taper(0.086, n, 0.4), 'hair' if i % 2 else 'hair2',
             flick=(out.x * 0.035, out.y * 0.035, 0.045))
    # short sideburns
    for sx in (-1, 1):
        ds = [head_dir(sx * 1.30, 0.30), head_dir(sx * 1.27, 0.10), head_dir(sx * 1.22, -0.10), head_dir(sx * 1.14, -0.30), head_dir(sx * 1.04, -0.44)]
        lock(f'hair_side_{sx}', ds, [0.05, 0.065, 0.07, 0.075, 0.09], taper(0.050, 5, 0.5), 'hair2', flick=(0, -0.008, -0.004))
    # one cowlick
    top = on_head(CROWN, 1.10)
    tube('hair_tuft', subsurf=1, pts=[top, top + Vector((0.004, 0.012, 0.040)), top + Vector((0.016, 0.004, 0.074)), top + Vector((0.040, -0.030, 0.088)), top + Vector((0.066, -0.060, 0.070))],
         radii=[0.013, 0.012, 0.010, 0.006, 0.001], material='hair2', seg=8, flat=0.6)

def rival_hair():
    # a cloth headband round the brow, knotted at the back with two tails
    ring = [on_head(head_dir(2 * math.pi * k / 40, 0.50 - 0.05 * math.cos(2 * math.pi * k / 40)), 1.055) for k in range(41)]
    tube('headband', ring, [0.021] * 41, 'scarf', seg=10, outward=lambda p: (p - HC), flat=0.30, caps=(False, False))
    kb = on_head(head_dir(math.pi, 0.47), 1.09)
    ball('headband_knot', kb, (0.024, 0.018, 0.022), 'scarf', seg=14, rings=8)
    for k, (dx, ln) in enumerate(((0.035, 0.17), (-0.030, 0.13))):
        tube(f'headband_tail_{k}', [kb, kb + Vector((dx, 0.035, -0.05)), kb + Vector((dx * 1.8, 0.060, -ln))], [0.012, 0.019, 0.022], 'scarf', seg=8, flat=0.28, up=Vector((0, 1, 0.3)))
    # short hair standing straight up out of the band all the way round, taller at the front
    upswept('low', 18, 0.50, 1.00, 0.082, 0.16, 0.050, y0=0.17, face=False)
    upswept('mid', 12, 0.78, 1.22, 0.080, 0.20, 0.060, y0=0.26, face=False)
    for i in range(5):                          # front spikes leaning forward over the band
        yaw = (i - 2) * 0.30; out = head_dir(yaw, 0.0)
        ds = [head_dir(yaw, 0.95 - 0.40 * k / 6) for k in range(7)]
        lock(f'hair_front_{i}', ds, [0.06 + 0.07 * (k / 6) + 0.16 * (k / 6) ** 2.5 for k in range(7)], taper(0.078, 7, 0.4), 'hair2' if i % 2 else 'hair',
             flick=(out.x * 0.035, out.y * 0.035, 0.070))
    # cropped hair below the band at the sides and nape
    upswept('nape', 9, -0.44, 0.30, 0.070, 0.0, 0.0, y0=1.9, face=False)
(rival_hair if RIVAL else tabi_hair)()

# ---------------------------------------------------------------- body
SY = J['spine_02'].y; PZ = J['pelvis'].z; NK = J['neck_01'].z; SH = J['upperarm_l']
HEM = PZ - 0.075
cy = lambda z: 0.80 + 0.06 * max(0, (PZ + 0.1 - z) / 0.2)
def coat_mod(a, z, r, ring):
    t = max(0.0, min(1.0, (PZ + 0.05 - z) / 0.13))
    r *= 1 + 0.055 * t * math.sin(7 * a + 1.3) + 0.025 * t * math.sin(13 * a)
    if ring == 0: z += 0.016 * math.sin(11 * a + 0.5) + 0.012 * math.sin(29 * a) - (0.022 if int(a * 66 / (2 * math.pi)) % 9 == 4 else 0)
    return r, z
lathe('coat', [(0.142, HEM - 0.004), (0.146, HEM + 0.012), (0.132, PZ + 0.02), (0.112, PZ + 0.085), (0.112, PZ + 0.16), (0.116, NK - 0.07), (0.108, NK - 0.025), (0.078, NK + 0.004), (0.046, NK + 0.022)], 'coat',
      center=(0, SY), sy_fn=cy, seg=66, subsurf=1, mod=coat_mod)
lathe('coat_inner', [(0.02, HEM + 0.05), (0.14, HEM + 0.01)], 'coat2', center=(0, SY), sy_fn=cy, seg=44)
lathe('coat_belt', [(0.112, PZ + 0.070), (0.121, PZ + 0.074), (0.121, PZ + 0.100), (0.112, PZ + 0.104)], 'boot', center=(0, SY), sy_fn=cy, seg=44)
def fy(z, r): return SY - r * cy(z)                       # front surface of the coat at height z for radius r
ball('coat_buckle', (0.012, fy(PZ + 0.087, 0.123), PZ + 0.087), (0.020, 0.006, 0.017), 'metal', seg=14, rings=8)
tube('coat_front', [(0.012, fy(HEM + 0.02, 0.146) + 0.002, HEM + 0.02), (0.012, fy(PZ + 0.05, 0.122), PZ + 0.05), (0.012, fy(PZ + 0.16, 0.113), PZ + 0.16), (0.012, fy(NK - 0.03, 0.110), NK - 0.03)],
     [0.009, 0.008, 0.008, 0.007], 'coat2', seg=10, up=Vector((1, 0, 0)), flat=0.35)
for z in (PZ + 0.145, PZ + 0.215): ball(f'toggle_{z:.2f}', (0.012, fy(z, 0.116), z), (0.011, 0.007, 0.011), 'metal', seg=12, rings=8)
def rbox(name, c, half, material, power=0.35, seg=28, rings=18, rot=None):
    ob = ball(name, (0, 0, 0), 1, material, seg=seg, rings=rings)
    for v in ob.data.vertices:
        p = Vector([math.copysign(abs(a) ** power, a) * h for a, h in zip(v.co, half)])
        v.co = (rot @ p if rot else p) + Vector(c)
    return ob
# a sewn-on patch and a belt pouch: things that look used and mended
rbox('coat_patch', (-0.062, fy(HEM + 0.055, 0.136) + 0.012, HEM + 0.058), (0.026, 0.004, 0.024), 'patch', power=0.5, rot=Matrix.Rotation(0.18, 3, 'Y') @ Matrix.Rotation(-0.30, 3, 'Z'))
rbox('coat_pouch', (0.098, SY - 0.060, PZ + 0.052), (0.030, 0.020, 0.034), 'pack', power=0.45, rot=Matrix.Rotation(0.9, 3, 'Z'))
rbox('coat_pouch_flap', (0.103, SY - 0.066, PZ + 0.072), (0.032, 0.022, 0.014), 'boot', power=0.45, rot=Matrix.Rotation(0.9, 3, 'Z'))
# scarf, worn loose
if not RIVAL:
    SZ = NK + 0.000
    lathe('scarf', [(0.060, SZ - 0.034), (0.086, SZ - 0.028), (0.094, SZ - 0.010), (0.088, SZ + 0.008), (0.066, SZ + 0.016), (0.050, SZ + 0.006)], 'scarf', center=(0, SY + 0.004), sy=0.92, seg=36, subsurf=1)
    ball('scarf_knot', (0.066, SY - 0.060, SZ - 0.014), (0.026, 0.023, 0.025), 'scarf', seg=16, rings=10)
    tube('scarf_tail_a', [(0.068, SY - 0.068, SZ - 0.025), (0.082, SY - 0.092, SZ - 0.085), (0.088, SY - 0.104, SZ - 0.165)], [0.017, 0.024, 0.027], 'scarf', seg=10, flat=0.28, up=Vector((0, -1, 0.2)))
    tube('scarf_tail_b', [(0.072, SY - 0.056, SZ - 0.025), (0.106, SY - 0.068, SZ - 0.070), (0.124, SY - 0.072, SZ - 0.120)], [0.015, 0.021, 0.023], 'scarf', seg=10, flat=0.28, up=Vector((0.3, -1, 0)))
    # backpack with a bedroll
    BY = SY + 0.150; BZ = PZ + 0.165
    rbox('pack', (0, BY, BZ), (0.086, 0.050, 0.092), 'pack')
    rbox('pack_flap', (0, BY + 0.046, BZ + 0.035), (0.088, 0.010, 0.042), 'boot', power=0.4)
    rbox('pack_pocket', (0, BY + 0.050, BZ - 0.048), (0.050, 0.012, 0.030), 'pack', power=0.45)
    tube('pack_roll', [(-0.105, BY, BZ + 0.118), (0.105, BY, BZ + 0.118)], [0.036, 0.036], 'trim', seg=20)
    for sx in (-1, 1):
        tube(f'pack_band_{sx}', [(sx * 0.060, BY, BZ + 0.118), (sx * 0.074, BY, BZ + 0.118)], [0.039, 0.039], 'boot', seg=20, caps=(False, False))
        ball(f'pack_buckle_{sx}', (sx * 0.040, BY + 0.056, BZ + 0.006), (0.010, 0.006, 0.014), 'metal', seg=12, rings=8)
else:
    lathe('coat_collar', [(0.060, NK - 0.012), (0.078, NK - 0.006), (0.080, NK + 0.022), (0.070, NK + 0.034), (0.060, NK + 0.026)], 'coat2', center=(0, SY + 0.004), sy=0.92, seg=32, subsurf=1)
    # a strap across the chest and a short sheath on the back
    tube('coat_strap', [(-0.100, SY - 0.045, PZ + 0.10), (-0.050, SY - 0.098, PZ + 0.19), (0.030, SY - 0.094, NK - 0.07), (0.085, SY - 0.030, NK - 0.012), (0.070, SY + 0.060, NK - 0.02), (0.0, SY + 0.105, PZ + 0.20), (-0.085, SY + 0.060, PZ + 0.11)],
         [0.013] * 7, 'pack', seg=8, flat=0.32, outward=lambda p: Vector((p.x, (p.y - SY) * 1.3, 0.15)))
    tube('pack_sheath', [(0.075, SY + 0.118, NK - 0.03), (-0.070, SY + 0.128, PZ + 0.06)], [0.022, 0.016], 'boot', seg=10, flat=0.55, up=Vector((0, 1, 0)))
    ball('pack_sheath_cap', (0.082, SY + 0.117, NK - 0.022), (0.026, 0.018, 0.016), 'metal', seg=12, rings=8)

for side, sx in (('l', 1), ('r', -1)):
    S, E, H = J[f'upperarm_{side}'], J[f'lowerarm_{side}'], J[f'hand_{side}']; ax = (H - S).normalized()
    # arm in two parts: a fuller upper arm, a pinched elbow with folds either side, then a forearm that widens to the cuff
    tube(f'sleeve_{side}', [S - ax * 0.030, S + ax * 0.018, S.lerp(E, 0.45), S.lerp(E, 0.80), E - ax * 0.012, E + ax * 0.004, E + ax * 0.020, E.lerp(H, 0.40), E.lerp(H, 0.70), H - ax * 0.050, H - ax * 0.022],
         [0.044, 0.056, 0.055, 0.050, 0.054, 0.034, 0.054, 0.052, 0.055, 0.059, 0.061], 'shirt' if RIVAL else 'coat', seg=18, up=Vector((0, 0, 1)))
    tube(f'sleeve_seam_{side}', [S - ax * 0.004, S + ax * 0.012, S + ax * 0.030], [0.052, 0.060, 0.053] if RIVAL else [0.050, 0.0555, 0.051], 'coat' if RIVAL else 'coat2', seg=18, up=Vector((0, 0, 1)), subsurf=1)
    tube(f'sleeve_elbow_{side}', [E - ax * 0.006, E + ax * 0.004, E + ax * 0.014], [0.034, 0.040, 0.034], 'trim' if RIVAL else 'coat2', seg=18, up=Vector((0, 0, 1)), subsurf=1)
    tube(f'sleeve_roll_{side}', [H - ax * 0.046, H - ax * 0.028, H - ax * 0.010], [0.059, 0.067, 0.061], 'pack' if RIVAL else 'coat2', seg=18, up=Vector((0, 0, 1)), subsurf=1)
    tube(f'sleeve_arm_{side}', [H - ax * 0.05, H + ax * 0.004], [0.027, 0.024], 'skin', seg=14, up=Vector((0, 0, 1)))
    M1 = J[f'middle_01_{side}']
    ball(f'hand_{side}', H.lerp(M1, 0.55), (0.036, 0.030, 0.0135), 'skin', seg=20, rings=12)
    for fn, r0 in (('index', 0.0105), ('middle', 0.0110), ('ring', 0.0102), ('pinky', 0.0088), ('thumb', 0.0118)):
        fp = [J[f'{fn}_0{k}_{side}'] for k in (1, 2, 3)] + [J[f'{fn}_04_leaf_{side}']]
        tube(f'finger_{fn}_{side}', [fp[0] - (fp[1] - fp[0]) * 0.5] + fp, [r0, r0, r0 * 0.95, r0 * 0.88, r0 * 0.6], 'skin', seg=10, up=Vector((0, 0, 1)), subsurf=1)
    if RIVAL:
        for k in (0.50, 0.62, 0.74): tube(f'sleeve_wrap{int(k * 100)}_{side}', [E.lerp(H, k - 0.03), E.lerp(H, k), E.lerp(H, k + 0.03)], [0.053, 0.058, 0.054], 'pack', seg=16, up=Vector((0, 0, 1)), subsurf=1)
        if side == 'l': ball('sleeve_guard_l', S + ax * 0.012 + Vector((0, 0, 0.022)), (0.066, 0.062, 0.050), 'metal', seg=20, rings=12); ball('sleeve_guard_rim_l', S + ax * 0.012 + Vector((0, 0, 0.004)), (0.071, 0.067, 0.022), 'boot', seg=20, rings=8)
    if side == 'l' and not RIVAL: rbox('sleeve_patch_l', E + Vector((-0.01, 0.040, 0.0)), (0.026, 0.006, 0.022), 'patch', power=0.5)
    Hp, K, A = J[f'thigh_{side}'], J[f'calf_{side}'], J[f'foot_{side}']
    def puff(a, z, r, ring): return r * (1 + 0.05 * math.sin(5 * a + sx) * (1 if 0 < ring < 5 else 0.3)), z + (0.010 * math.sin(9 * a) if ring == 0 else 0)
    zk = Hp.lerp(K, 0.86).z
    lathe(f'shorts_{side}', [(0.060, zk - 0.004), (0.074, zk + 0.004), (0.083, zk + 0.045), (0.084, Hp.lerp(K, 0.45).z), (0.078, Hp.z - 0.02), (0.066, Hp.z + 0.035)], 'legs', center=(Hp.x * 1.05, Hp.lerp(K, 0.5).y), seg=22, subsurf=1, mod=puff)
    tube(f'leg_{side}', [Hp.lerp(K, 0.70), K + Vector((0, 0, 0.03)), K, K - Vector((0, 0, 0.03)), A.lerp(K, 0.72), A.lerp(K, 0.50)], [0.050, 0.048, 0.050, 0.046, 0.050, 0.046] if RIVAL else [0.043, 0.041, 0.043, 0.037, 0.042, 0.038], 'legs' if RIVAL else 'skin', seg=16, subsurf=1)
    ball(f'leg_knee_{side}', K + Vector((0, -0.030, 0.004)), (0.030, 0.020, 0.032) if RIVAL else (0.026, 0.018, 0.028), 'patch' if RIVAL else 'skin', seg=14, rings=8)
    tube(f'boot_{side}', [A.lerp(K, 0.62), A.lerp(K, 0.30), A + Vector((0, -0.004, -0.012))], [0.060, 0.058, 0.060], 'boot', seg=18, subsurf=1)
    zc = A.lerp(K, 0.62).z
    lathe(f'bootcuff_{side}', [(0.058, zc - 0.030), (0.069, zc - 0.022), (0.071, zc + 0.010), (0.060, zc + 0.020)], 'trim', center=(A.x, A.lerp(K, 0.6).y), seg=20, subsurf=1)
    tube(f'bootstrap_{side}', [(A.x - 0.062, A.y + 0.0, A.z + 0.035), (A.x, A.y - 0.066, A.z + 0.040), (A.x + 0.062, A.y, A.z + 0.035)], [0.009, 0.009, 0.009], 'boot2', seg=8, flat=0.4, outward=lambda p: Vector((p.x - A.x, p.y - A.y, 0)))
    ball(f'bootbuckle_{side}', (A.x + sx * 0.050, A.y - 0.040, A.z + 0.038), (0.010, 0.010, 0.012), 'metal', seg=10, rings=6)
    ball(f'foot_{side}', (A.x, A.y - 0.046, 0.052), (0.066, 0.110, 0.052), 'boot', seg=24, rings=14)
    ball(f'toe_{side}', (A.x, A.y - 0.108, 0.048), (0.061, 0.056, 0.047), 'boot2', seg=20, rings=12)
    ball(f'sole_{side}', (A.x, A.y - 0.052, 0.016), (0.070, 0.122, 0.018), 'boot2', seg=24, rings=8)

# ---------------------------------------------------------------- painted layer
# Hand-painted feel: uneven tone across every surface, and grime towards the bottom edge of cloth and leather.
from mathutils import noise
for ob in COL.objects:
    me = ob.data; ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT'); matn = me.materials[0].name
    flat = matn in ('white', 'iris', 'iris2', 'iris3', 'dark', 'blush', 'mouth', 'teeth', 'skin2', 'brow', 'hl'); zs = [v.co.z for v in me.vertices]; z0, z1 = min(zs), max(zs)
    worn = matn in ('coat', 'coat2', 'legs', 'boot', 'boot2', 'pack', 'scarf', 'trim', 'patch', 'shirt')
    hard = matn in ('boot', 'boot2', 'pack', 'metal')
    for i, v in enumerate(me.vertices):
        p = v.co; k = 1.0; warm = 1.0
        if not flat:
            amp = 0.05 if matn == 'skin' else 0.15
            k += amp * noise.noise(p * 6.0) + amp * 0.7 * noise.noise(p * 19.0 + Vector((3, 1, 7)))
            if worn and z1 - z0 > 0.03: k -= 0.26 * max(0.0, 1 - (p.z - z0) / ((z1 - z0) * 0.40)) ** 1.4      # dirt creeping up from the hem
            if matn.startswith('hair'): k += 0.14 * (p.z - HC.z) / HR.z
            if hard and noise.noise(p * 70.0) > 0.42: k += 0.22                                                 # scuffs on leather and metal
            if matn == 'skin' and ob.name.startswith(('leg', 'hand', 'finger')): k -= 0.05 + 0.06 * max(0, noise.noise(p * 30.0))   # grubby knees and hands
            warm = 0.95 if worn else 1.0
        k = max(0.50, min(1.22, k)); ca.data[i].color = (k, k * (0.99 if worn else 1), k * warm, 1)

bpy.ops.wm.save_as_mainfile(filepath=f'./{"character" if CHAR == "tabi" else CHAR}.blend')
print('objects', len(COL.objects), 'verts', sum(len(o.data.vertices) for o in COL.objects))
