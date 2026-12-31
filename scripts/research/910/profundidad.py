"""Spec-910 P2: la guía de profundidad de una toma ya armada (cerca = claro, lejos = oscuro).

blender -b tmp/910/<toma>/calabaza.blend --python profundidad.py -- <carpeta de salida> [cuadros]
"""
import sys

import bpy

args = sys.argv[sys.argv.index("--") + 1 :]
CERCA, LEJOS = 9.6, 13.6  # distancia a la cámara
esc = bpy.context.scene
m = bpy.data.materials.new("profundidad")
m.use_nodes = True
n, k = m.node_tree.nodes, m.node_tree.links
n.clear()
cam, mapa = n.new("ShaderNodeCameraData"), n.new("ShaderNodeMapRange")
luz, fin = n.new("ShaderNodeEmission"), n.new("ShaderNodeOutputMaterial")
for i, v in zip(range(1, 5), (CERCA, LEJOS, 1.0, 0.08)):
    mapa.inputs[i].default_value = v
k.new(cam.outputs["View Z Depth"], mapa.inputs[0])
k.new(mapa.outputs[0], luz.inputs["Color"])
k.new(luz.outputs[0], fin.inputs["Surface"])
bpy.context.view_layer.material_override = m
for o in bpy.data.objects:
    if o.name.startswith("ojo"):
        o.hide_render = True  # la pupila es luz, no un bulto
esc.view_settings.view_transform = "Raw"
esc.eevee.taa_render_samples = 16
if len(args) > 1:
    for f in map(int, args[1].split(",")):
        esc.frame_set(f)
        esc.render.filepath = f"{args[0]}/prueba_{f:04d}.png"
        bpy.ops.render.render(write_still=True)
else:
    esc.render.filepath = f"{args[0]}/d_"
    bpy.ops.render.render(animation=True)
