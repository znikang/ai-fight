# Original storybook-style child adventurer, built with Blender's Python API around the game's skeleton joints.
import bpy, bmesh, json, math, sys
from mathutils import Vector, Matrix
J = {k: Vector(v) for k, v in json.load(open('./joints.json')).items()}
bpy.ops.wm.read_factory_settings(use_empty=True)
COL = bpy.data.collections.new('Character'); bpy.context.scene.collection.children.link(COL)

PAL = dict(skin=(0.96, 0.80, 0.68), blush=(0.95, 0.56, 0.52), hair=(0.20, 0.29, 0.36), hair2=(0.27, 0.38, 0.45),
           white=(0.98, 0.97, 0.94), iris=(0.86, 0.55, 0.16), iris2=(0.55, 0.28, 0.08), dark=(0.13, 0.09, 0.09), mouth=(0.62, 0.22, 0.20),
           coat=(0.38, 0.55, 0.42), coat2=(0.29, 0.44, 0.34), trim=(0.94, 0.88, 0.74), scarf=(0.80, 0.27, 0.22), legs=(0.30, 0.25, 0.33),
           boot=(0.48, 0.30, 0.19), boot2=(0.33, 0.20, 0.13), pack=(0.62, 0.42, 0.25), metal=(0.80, 0.68, 0.36))
MATS = {}
def mat(name):
    if name in MATS: return MATS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    c = PAL[name]; b.inputs['Base Color'].default_value = (c[0] ** 2.2, c[1] ** 2.2, c[2] ** 2.2, 1); b.inputs['Roughness'].default_value = 0.9
    for k in ('Specular IOR Level',):
        if k in b.inputs: b.inputs[k].default_value = 0.15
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

def lathe(name, profile, material, center=(0, 0), seg=40, sy=1.0, subsurf=0, cap_top=False, cap_bottom=False, sy_fn=None, off_fn=None):
    """profile: [(radius, z)] bottom to top, revolved around Z at center; sy squashes front-back."""
    bm = bmesh.new(); rings = []
    for r, z in profile:
        k = sy_fn(z) if sy_fn else sy; oy = off_fn(z) if off_fn else 0
        rings.append([bm.verts.new((center[0] + math.cos(a) * r, center[1] + oy + math.sin(a) * r * k, z)) for a in [2 * math.pi * i / seg for i in range(seg)]])
    for a, b in zip(rings, rings[1:]):
        for k in range(seg): bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))
    if cap_top: bm.faces.new(rings[-1])
    if cap_bottom: bm.faces.new(rings[0][::-1])
    return finish(bm, name, material, subsurf, ref=lambda c: Vector((center[0], center[1], c.z)))

# ---------------------------------------------------------------- head
HC = Vector((0, J['head'].y - 0.012, J['head'].z + 0.185)); HR = Vector((0.212, 0.200, 0.195))
def on_head(d, k=1.0):                       # point on the head ellipsoid along direction d, scaled by k
    d = Vector(d).normalized(); s = 1 / math.sqrt((d.x / HR.x) ** 2 + (d.y / HR.y) ** 2 + (d.z / HR.z) ** 2)
    return HC + d * s * k
def head_dir(yaw, pitch):                    # yaw: 0 = front (-Y), + = character's left (+X); pitch: up
    return Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)))
head = ball('head', HC, HR, 'skin', seg=48, rings=32)
# softer jaw: pull the lower front in a little and round the cheeks
for v in head.data.vertices:
    p = v.co - HC; h = p.z / HR.z
    if h < -0.15:
        k = (-h - 0.15) / 0.85; v.co.x = HC.x + p.x * (1 - 0.16 * k * k); v.co.y = HC.y + p.y * (1 - 0.10 * k * k) + 0.012 * k
for sx in (-1, 1): ball(f'ear_{sx}', on_head(head_dir(sx * 1.52, -0.08), 0.99), (0.022, 0.03, 0.042), 'skin', seg=16, rings=10)
ball('neck', (0, J['neck_01'].y - 0.01, J['neck_01'].z + 0.02), (0.045, 0.045, 0.06), 'skin', seg=16, rings=10)

def decal(name, yaw, pitch, w, h, material, lift, n=28, rings=6, tilt=0.0, shape=None):
    """A thin patch that hugs the head surface. w/h are half-sizes in metres measured on the surface."""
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

EY, EP = 0.40, -0.10                         # eye direction (yaw, pitch)
almond = lambda ca, sa: (ca, sa * (1.0 if sa < 0 else 0.92))
for sx in (-1, 1):
    decal(f'eye_white_{sx}', sx * EY, EP, 0.047, 0.060, 'white', 0.014, shape=almond)
    decal(f'eye_iris_{sx}', sx * (EY - 0.012), EP - 0.012, 0.037, 0.050, 'iris', 0.022)
    decal(f'eye_iris2_{sx}', sx * (EY - 0.012), EP + 0.030, 0.036, 0.030, 'iris2', 0.027, shape=lambda ca, sa: (ca, sa if sa > 0 else sa * 0.35))
    decal(f'eye_pupil_{sx}', sx * (EY - 0.012), EP - 0.006, 0.016, 0.026, 'dark', 0.032)
    decal(f'eye_hl_{sx}', sx * (EY - 0.012) + 0.075, EP + 0.085, 0.013, 0.016, 'white', 0.038)
    decal(f'eye_hl2_{sx}', sx * (EY - 0.012) - 0.06, EP - 0.105, 0.007, 0.008, 'white', 0.038)
    decal(f'blush_{sx}', sx * 0.66, -0.50, 0.034, 0.018, 'blush', 0.012)
    # upper lash and brow: tubes that follow the surface
    lash = [on_head(head_dir(sx * (EY + a * 0.27), EP + 0.305 - 0.085 * a * a - (0.05 if a > 0.7 else 0) * (a - 0.7) * 3), 1.034) for a in [x / 6 - 1 + 0.0 for x in range(0, 13)]]
    tube(f'lash_{sx}', lash, [0.003 + 0.0055 * math.sin(math.pi * i / 12) for i in range(13)], 'dark', seg=8, outward=lambda p: (p - HC), flat=0.5)
    brow = [on_head(head_dir(sx * (EY - 0.20 + a * 0.36), EP + 0.50 + 0.035 * math.sin(math.pi * a) + 0.03 * (1 - a)), 1.022) for a in [x / 5 for x in range(6)]]
    tube(f'brow_{sx}', brow, [0.0035, 0.005, 0.0055, 0.005, 0.004, 0.0025], 'hair', seg=8, outward=lambda p: (p - HC), flat=0.5)
decal('mouth', 0.0, -0.60, 0.022, 0.013, 'mouth', 0.014, shape=lambda ca, sa: (ca, sa if sa < 0 else sa * 0.25))
decal('nose', 0.0, -0.36, 0.005, 0.004, 'blush', 0.014)

# ---------------------------------------------------------------- hair
def strand(name, dirs, lifts, widths, material='hair', thick=0.42, seg=12):
    extra = 0.014 if material == 'hair2' else 0.0          # alternate layers so neighbouring locks never share a surface
    pts = [on_head(d, 1 + l + extra * min(1, i / 2)) for i, (d, l) in enumerate(zip(dirs, lifts))]
    return tube(name, pts, widths, material, seg=seg, outward=lambda p: (p - HC), flat=thick, subsurf=1)
def arc(a, b, n, bulge=0.0):                 # directions from a to b along the head, n points
    out = []
    for i in range(n):
        t = i / (n - 1); d = a.lerp(b, t).normalized(); out.append(d)
    return out
CROWN = head_dir(0.0, 1.22); CROWN.y += 0.25; CROWN.normalize()
# base cap so no scalp shows between strands
bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=24, radius=1)
bmesh.ops.transform(bm, matrix=Matrix.Translation(HC) @ Matrix.Diagonal((HR.x * 1.045, HR.y * 1.045, HR.z * 1.045, 1)), verts=bm.verts)
kill = []
for v in bm.verts:
    p = v.co - HC; yaw = math.atan2(p.x, -p.y); z = p.z / HR.z
    face = abs(yaw) < 1.25 and z < 0.52 - 0.10 * (abs(yaw) / 1.25) ** 2
    if face or z < -0.62: kill.append(v)
bmesh.ops.delete(bm, geom=kill, context='VERTS'); finish(bm, 'hair_cap', 'hair', ref=HC)
# bangs: chunky pointed locks over the forehead
bang = [(-0.92, 0.20, 0.060, 'hair'), (-0.62, 0.08, 0.070, 'hair2'), (-0.30, 0.14, 0.066, 'hair'), (0.02, 0.05, 0.072, 'hair2'), (0.34, 0.15, 0.064, 'hair'), (0.64, 0.07, 0.070, 'hair2'), (0.94, 0.20, 0.060, 'hair')]
for i, (yaw, pitch, w, m) in enumerate(bang):
    ds = arc(CROWN, head_dir(yaw, pitch), 9); n = len(ds)
    strand(f'hair_bang_{i}', ds, [0.05 + 0.035 * math.sin(math.pi * t / (n - 1)) + 0.02 * t / (n - 1) for t in range(n)],
           [w * (0.55 + 0.45 * math.sin(math.pi * min(1, t / (n - 1) * 1.25))) * (1 - (t / (n - 1)) ** 3) + 0.002 for t in range(n)], m)
# side locks in front of the ears, a little longer
for sx in (-1, 1):
    ds = arc(CROWN, head_dir(sx * 1.22, -0.05), 7) + [head_dir(sx * 1.20, -0.35), head_dir(sx * 1.14, -0.62), head_dir(sx * 1.05, -0.80)]
    strand(f'hair_side_{sx}', ds, [0.05, 0.07, 0.08, 0.085, 0.085, 0.085, 0.085, 0.10, 0.14, 0.20], [0.03, 0.05, 0.062, 0.066, 0.066, 0.064, 0.060, 0.050, 0.034, 0.004], 'hair2')
# bob: locks round the sides and back, flicking out at the tips
N = 13
for i in range(N):
    yaw = 1.50 + (2 * math.pi - 3.0) * i / (N - 1); m = 'hair' if i % 2 else 'hair2'
    end = -0.72 - 0.06 * math.sin(i * 1.7)
    ds = arc(CROWN, head_dir(yaw, 0.0), 6) + [head_dir(yaw + 0.03, -0.30), head_dir(yaw + 0.05, -0.55), head_dir(yaw + 0.06, end)]
    strand(f'hair_back_{i}', ds, [0.05, 0.07, 0.08, 0.085, 0.09, 0.09, 0.10, 0.15, 0.27], [0.03, 0.055, 0.075, 0.085, 0.088, 0.086, 0.078, 0.058, 0.004], m, thick=0.38)
# a little tuft on top
top = on_head(CROWN, 1.08)
tube('hair_tuft', subsurf=2, pts=[top, top + Vector((0.012, -0.02, 0.05)), top + Vector((0.045, -0.035, 0.085)), top + Vector((0.085, -0.03, 0.085))], radii=[0.014, 0.013, 0.009, 0.001], material='hair2', seg=8, flat=0.6)

# ---------------------------------------------------------------- body
SY = J['spine_02'].y
coat_y = lambda z: 0.86 if z > 0.6 else 0.86 + 0.08 * (0.6 - z) / 0.2
coat = lathe('coat', [(0.196, 0.385), (0.200, 0.40), (0.188, 0.46), (0.165, 0.54), (0.140, 0.62), (0.124, 0.69), (0.112, 0.735), (0.086, 0.765), (0.050, 0.785)], 'coat',
             center=(0, SY), sy_fn=coat_y, seg=44, subsurf=1)
lathe('coat_hem', [(0.186, 0.372), (0.204, 0.378), (0.207, 0.395), (0.201, 0.412)], 'trim', center=(0, SY), sy_fn=coat_y, seg=44, subsurf=1)
lathe('coat_inner', [(0.02, 0.43), (0.19, 0.40)], 'coat2', center=(0, SY), sy_fn=coat_y, seg=44)
# front placket and toggles
tube('coat_front', [(0, SY - 0.176, 0.41), (0, SY - 0.150, 0.52), (0, SY - 0.123, 0.63), (0, SY - 0.100, 0.72)], [0.016, 0.015, 0.014, 0.012], 'coat2', seg=10, up=Vector((1, 0, 0)), flat=0.35)
for z, y in ((0.47, -0.168), (0.57, -0.143), (0.66, -0.120)): ball(f'toggle_{z}', (0, SY + y, z), (0.017, 0.010, 0.017), 'metal', seg=14, rings=8)
# scarf: a soft ring with a knot and two tails at the side
NZ = J['neck_01'].z + 0.022
lathe('scarf', [(0.075, NZ - 0.040), (0.108, NZ - 0.030), (0.118, NZ - 0.005), (0.110, NZ + 0.022), (0.078, NZ + 0.034), (0.060, NZ + 0.020)], 'scarf', center=(0, SY + 0.004), sy=0.92, seg=36, subsurf=1)
ball('scarf_knot', (0.085, SY - 0.075, NZ - 0.015), (0.034, 0.030, 0.032), 'scarf', seg=16, rings=10)
tube('scarf_tail_a', [(0.088, SY - 0.085, NZ - 0.03), (0.105, SY - 0.115, NZ - 0.10), (0.112, SY - 0.130, NZ - 0.19)], [0.022, 0.030, 0.034], 'scarf', seg=10, flat=0.3, up=Vector((0, -1, 0.2)))
tube('scarf_tail_b', [(0.092, SY - 0.070, NZ - 0.03), (0.135, SY - 0.085, NZ - 0.085), (0.158, SY - 0.090, NZ - 0.15)], [0.020, 0.027, 0.030], 'scarf', seg=10, flat=0.3, up=Vector((0.3, -1, 0)))
# backpack with a bedroll
def rbox(name, c, half, material, power=0.35, seg=32, rings=20):       # rounded box: a sphere pushed towards a cube
    ob = ball(name, (0, 0, 0), 1, material, seg=seg, rings=rings)
    for v in ob.data.vertices:
        v.co = Vector([math.copysign(abs(a) ** power, a) * h for a, h in zip(v.co, half)]) + Vector(c)
    return ob
rbox('pack', (0, SY + 0.185, 0.60), (0.105, 0.058, 0.105), 'pack')
tube('pack_roll', [(-0.125, SY + 0.185, 0.725), (0.125, SY + 0.185, 0.725)], [0.045, 0.045], 'trim', seg=20)
for sx in (-1, 1):
    tube(f'pack_band_{sx}', [(sx * 0.07, SY + 0.185, 0.725 + 0.0)] * 1 + [(sx * 0.07 + 0.0001, SY + 0.185, 0.7251)], [0.049, 0.049], 'boot', seg=20, caps=(False, False))
    ball(f'pack_buckle_{sx}', (sx * 0.05, SY + 0.250, 0.60), (0.014, 0.008, 0.018), 'metal', seg=12, rings=8)
rbox('pack_flap', (0, SY + 0.240, 0.640), (0.108, 0.012, 0.050), 'boot', power=0.4)

for side, sx in (('l', 1), ('r', -1)):
    S, E, H = J[f'upperarm_{side}'], J[f'lowerarm_{side}'], J[f'hand_{side}']; ax = (H - S).normalized()
    tube(f'sleeve_{side}', [S - ax * 0.035, S + ax * 0.02, E, H - ax * 0.045, H - ax * 0.005], [0.050, 0.056, 0.058, 0.066, 0.070], 'coat', seg=18, up=Vector((0, 0, 1)), subsurf=1)
    tube(f'cuff_{side}', [H - ax * 0.022, H - ax * 0.002, H + ax * 0.012], [0.068, 0.076, 0.070], 'trim', seg=18, up=Vector((0, 0, 1)), subsurf=1)
    # mitten: the palm faces down in this pose, thumb forward
    ball(f'hand_{side}', H + ax * 0.058, (0.058, 0.043, 0.036), 'skin', seg=20, rings=12)
    ball(f'thumb_{side}', H + ax * 0.040 + Vector((0, -0.042, -0.008)), (0.020, 0.026, 0.017), 'skin', seg=12, rings=8)
    Hp, K, A, B = J[f'thigh_{side}'], J[f'calf_{side}'], J[f'foot_{side}'], J[f'ball_{side}']
    tube(f'leg_{side}', [Hp + Vector((0, 0, 0.03)), Hp + Vector((0, 0, -0.03)), K, A.lerp(K, 0.45)], [0.066, 0.068, 0.056, 0.050], 'legs', seg=16, subsurf=1)
    tube(f'boot_{side}', [A.lerp(K, 0.62), A.lerp(K, 0.25), A + Vector((0, -0.004, -0.01))], [0.066, 0.064, 0.062], 'boot', seg=18, subsurf=1)
    lathe(f'bootcuff_{side}', [(0.066, A.lerp(K, 0.58).z), (0.078, A.lerp(K, 0.62).z), (0.078, A.lerp(K, 0.72).z), (0.066, A.lerp(K, 0.76).z)], 'trim', center=(A.x, A.lerp(K, 0.66).y), seg=20, subsurf=1)
    ball(f'foot_{side}', (A.x, A.y - 0.052, 0.050), (0.068, 0.116, 0.050), 'boot', seg=24, rings=14)
    ball(f'toe_{side}', (A.x, A.y - 0.115, 0.046), (0.062, 0.058, 0.046), 'boot2', seg=20, rings=12)
    ball(f'sole_{side}', (A.x, A.y - 0.060, 0.014), (0.072, 0.128, 0.016), 'boot2', seg=24, rings=8)

bpy.ops.wm.save_as_mainfile(filepath='./character.blend')
print('objects', len(COL.objects), 'verts', sum(len(o.data.vertices) for o in COL.objects))
