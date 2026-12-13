import bpy, math, sys
from mathutils import Vector
import os
bpy.ops.wm.open_mainfile(filepath=os.environ.get('BLEND', './character.blend'))
sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.samples = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 24; sc.cycles.use_denoising = True
sc.render.film_transparent = False; sc.view_settings.view_transform = 'Standard'
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (0.93, 0.84, 0.70, 1); w.node_tree.nodes['Background'].inputs[1].default_value = 0.9
sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); sc.collection.objects.link(sun); sun.data.energy = 2.6; sun.data.angle = 0.3; sun.rotation_euler = (math.radians(55), 0, math.radians(-35))
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.lens = 85
def shot(name, pos, look, rx=600, ry=800):
    cam.location = pos; d = Vector(look) - Vector(pos); cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    sc.render.resolution_x = rx; sc.render.resolution_y = ry; sc.render.filepath = f'./r_{name}.png'; bpy.ops.render.render(write_still=True)
views = sys.argv[sys.argv.index('--') + 1].split(',')
if 'front' in views: shot('front', (0.9, -4.6, 1.0), (0, 0, 0.68))
if 'face' in views: shot('face', (0.3, -1.7, 1.12), (0, 0, 1.06), 700, 700)
if 'prof' in views: shot('prof', (2.2, -0.0, 1.10), (0, 0.0, 1.07), 700, 700)
if 'q' in views: shot('q', (1.25, -1.35, 1.12), (0, 0, 1.06), 700, 700)
if 'arm' in views: shot('arm', (0.75, -1.9, 1.05), (0.22, 0.05, 0.84), 800, 500)
if 'neck' in views: shot('neck', (0.0, -2.6, 0.95), (0, 0, 0.98), 700, 700)
if 'turn' in views:
    for i, deg in enumerate((0, 22, 45, 67, 90)):
        a = math.radians(deg); shot(f'turn{i}', (2.4 * math.sin(a), -2.4 * math.cos(a), 1.10), (0, 0, 1.06), 500, 500)
if 'side' in views: shot('side', (4.6, -0.6, 0.95), (0, 0.03, 0.68))
if 'back' in views: shot('back', (-1.7, 4.3, 1.05), (0, 0.03, 0.68))
