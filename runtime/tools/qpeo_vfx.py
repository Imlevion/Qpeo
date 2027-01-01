"""Local Blender 3.4–4.x effects. Importing the module leaves the scene alone."""
import math
import random
from pathlib import Path
import bpy
from mathutils import Vector

GOLD = (1, .38, .045, 1)
VIOLET = (.35, .025, 1, 1)

def shader(stone=False):
    """Editable fissure or plasma group. Phase animates the 4D field."""
    name = "Qpeo / " + ("Obsidian seams" if stone else "Rift plasma")
    g = bpy.data.node_groups.new(name, "ShaderNodeTree")
    def port(label, kind, side="INPUT"):
        if hasattr(g, "interface"):
            return g.interface.new_socket(name=label, in_out=side, socket_type=kind)
        return (g.inputs if side=="INPUT" else g.outputs).new(kind, label)
    port("Tint", "NodeSocketColor").default_value = GOLD if stone else VIOLET
    port("Power", "NodeSocketFloat").default_value = 6 if stone else 10
    port("Phase", "NodeSocketFloat")
    port("Scale", "NodeSocketFloat").default_value = 4 if stone else 2.8
    port("Surface", "NodeSocketShader", "OUTPUT")
    def node(kind, x, y):
        n = g.nodes.new(kind)
        n.location = (x,y)
        return n
    link = g.links.new
    src = node("NodeGroupInput", -900, 350)
    out = node("NodeGroupOutput", 750, 180)
    tex = node("ShaderNodeTexCoord", -900, -10)
    noise = node("ShaderNodeTexNoise", -640, 70)
    noise.noise_dimensions = "4D"
    noise.inputs["Detail"].default_value = 5
    link(tex.outputs["Generated"], noise.inputs["Vector"])
    for key, inp in [("Scale","Scale"), ("Phase","W")]:
        link(src.outputs[key],noise.inputs[inp])
    ramp = node("ShaderNodeValToRGB", -350, 150)
    stops = ramp.color_ramp.elements
    stops[0].position, stops[1].position = (.49,.502) if stone else (.44,.66)
    if stone:
        stops.new(.514).color = (0,0,0,1)
    link(noise.outputs["Fac"],ramp.inputs[0])
    rim = node("ShaderNodeFresnel", -340, -140)
    combine = node("ShaderNodeMath", -20, 60)
    combine.operation = "MULTIPLY" if stone else "ADD"
    link(ramp.outputs[0], combine.inputs[0])
    link(rim.outputs[0], combine.inputs[1])
    power = node("ShaderNodeMath", 160, 80)
    power.operation = "MULTIPLY"
    link(combine.outputs[0], power.inputs[0])
    link(src.outputs["Power"],power.inputs[1])
    emission = node("ShaderNodeEmission", 340, 290)
    link(src.outputs["Tint"],emission.inputs[0])
    link(power.outputs[0],emission.inputs[1])
    bsdf = node("ShaderNodeBsdfPrincipled", 160, -150)
    bsdf.inputs["Base Color"].default_value = (.045,.022,.065,1)
    bsdf.inputs["Metallic"].default_value = .68
    bsdf.inputs["Roughness"].default_value = .27
    bump = node("ShaderNodeBump", -75, -330)
    bump.inputs["Distance"].default_value = .022
    link(noise.outputs["Fac"],bump.inputs["Height"])
    link(bump.outputs[0],bsdf.inputs["Normal"])
    add = node("ShaderNodeAddShader", 555, 200)
    link(bsdf.outputs[0],add.inputs[0])
    link(emission.outputs[0],add.inputs[1])
    link(add.outputs[0],out.inputs[0])
    return g

def material(group, tint, power, impact=61, fps=30):
    m = bpy.data.materials.new(group.name)
    m.use_nodes = True
    tree = m.node_tree
    n = tree.nodes.new("ShaderNodeGroup")
    n.node_tree = group
    n.inputs["Tint"].default_value = tint
    tree.links.new(n.outputs[0], next(x for x in tree.nodes if x.type=="OUTPUT_MATERIAL").inputs[0])
    for t, energy in [(-2,.08),(-.25,.58),(-.1,.2),(0,1.85),(.18,.75),(1,.52),(2.8,0)]:
        for label, value in [("Phase",t*.73),("Power",power*energy)]:
            plug = n.inputs[label]
            plug.default_value = value
            plug.keyframe_insert("default_value", frame=impact+t*fps)
    return m

def mesh(collection, name, vertices, faces, mat):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    data.materials.append(mat)
    obj = bpy.data.objects.new(name,data)
    collection.objects.link(obj)
    return obj

def pillar(collection, mat, seed=0):
    rng = random.Random(seed)
    verts, faces = [], []
    for k,(z,r) in enumerate([(0,.34),(.18,.42),(.34,.32),(2.9,.26),(3.15,.235),(3.8,.024)]):
        for i in range(7):
            a = i*math.tau/7 + .08*k
            radius = r*rng.uniform(.84,1.14)
            verts.append((radius*math.cos(a)+.013*k*k,radius*math.sin(a),z+rng.uniform(-.12,.12) if k>2 else z))
            if k:
                p,q = 7*(k-1)+i, 7*(k-1)+(i+1)%7
                faces.extend([(p,q,q+7),(q+7,p+7,p)])
    faces.extend([tuple(reversed(range(7))),tuple(range(35,42))])
    obj = mesh(collection,"Spire",verts,faces,mat)
    bevel = obj.modifiers.new("Catchlight","BEVEL")
    bevel.width,bevel.segments = .012,2
    return obj

def rift(collection, mat, seed=0):
    rng = random.Random(seed)
    verts, faces = [], []
    for i in range(81):
        u = i/80
        r = .018 + math.sin(math.pi*u)**.7 * (.38+.09*math.sin(13*u)+.045*math.sin(32*u)+rng.uniform(-.04,.04))
        for j in range(12):
            a = math.tau*j/12 + u*5
            verts.append((1.18*(u-.5)+.13*math.sin(21*u)+r*math.cos(a),
                          .14*math.sin(11*u)+.78*r*math.sin(a),5*(u-.5)+.24*math.sin(a+10*u)*math.sin(math.pi*u)))
            if i:
                p,q = (i-1)*12+j,(i-1)*12+(j+1)%12
                faces.append((p,q,q+12,p+12))
    faces.extend([tuple(reversed(range(12))),tuple(range(960,972))])
    return mesh(collection,"Rift",verts,faces,mat)

def arc(collection, mat, angle=0, radius=1.5):
    data = bpy.data.curves.new("Helix","CURVE")
    data.dimensions = "3D"
    data.bevel_depth = .019
    data.bevel_resolution = 2
    spline = data.splines.new("POLY")
    spline.points.add(95)
    for i,p in enumerate(spline.points):
        u = i/95
        a = angle+u*math.tau*1.2
        r = radius*(.65+.35*math.sin(math.pi*u))+.04*math.sin(25*u)
        p.co = (r*math.cos(a),r*math.sin(a),4*u-2+.21*math.sin(3*a),1)
        p.radius = .01+math.sin(math.pi*u)**1.5
    data.materials.append(mat)
    obj = bpy.data.objects.new("Filament",data)
    collection.objects.link(obj)
    return obj

def pulse(obj, impact=61, fps=30, charge=.28):
    base = obj.scale.copy()
    for t,v in [(-2,.001),(-.27,charge),(-.11,charge*.62),(.06,1.14),(.23,.93),(.48,1),(1.45,.91),(2.84,.001)]:
        obj.scale = base*v
        obj.keyframe_insert("scale",frame=impact+t*fps)

def glow(scene):
    """Connect fog glow to a fresh compositor only."""
    if scene.use_nodes or scene.node_tree:
        raise ValueError("Existing compositor. Insert Fog Glow manually.")
    scene.use_nodes = True
    tree = scene.node_tree
    n = tree.nodes.new("CompositorNodeGlare")
    n.glare_type = "FOG_GLOW"
    n.quality, n.threshold, n.size, n.mix = "HIGH", 1.1, 7, -.38
    next(x for x in tree.nodes if x.type=="R_LAYERS").scene = scene
    tree.links.new(next(x for x in tree.nodes if x.type=="R_LAYERS").outputs[0],n.inputs[0])
    tree.links.new(n.outputs[0],next(x for x in tree.nodes if x.type=="COMPOSITE").inputs[0])

def export(path):
    groups = {shader(),shader(True)}
    for g in groups:
        g.asset_mark()
    bpy.data.libraries.write(str(Path(path).resolve()),groups,fake_user=True,compress=True)

def demo(impact=61, fps=30, seed=12):
    """Create an isolated scene, with no changes to the active scene or user objects."""
    s = bpy.data.scenes.new("Qpeo / Fracture")
    s.render.engine = "CYCLES"
    s.render.fps, s.frame_end = fps, 5*fps
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = 1080,1920,100
    s.world = bpy.data.worlds.new("Twilight")
    s.world.color = (.009,.004,.025)
    c = s.collection
    plasma = shader()
    core = material(plasma,VIOLET,9,impact,fps)
    gold = material(plasma,GOLD,18,impact,fps)
    rock = material(shader(True),GOLD,90,impact,fps)
    floor = bpy.data.materials.new("Basalt")
    floor.diffuse_color = (.025,.015,.052,1)
    floor.metallic, floor.roughness = .58,.31
    mesh(c,"Floor",[(-50,-50,0),(50,-50,0),(50,50,0),(-50,50,0)],[(0,1,2,3)],floor)
    obj = rift(c,core,seed)
    obj.location.z = 2.58
    pulse(obj,impact,fps)
    rng = random.Random(seed)
    for i in range(9):
        a = math.radians(-24+28*i)
        obj = pillar(c,rock,seed+i)
        obj.location = (1.89*math.cos(a),2.22*math.sin(a),0)
        obj.rotation_euler.z = a
        obj.scale.z = rng.uniform(.71,1.24)
        pulse(obj,impact+abs(i-4)*fps*.04,fps,.001)
    for i in range(6):
        obj = arc(c,gold if i%3==0 else core, i*2.4,.63+i*.165)
        obj.location.z = 2.5
        pulse(obj,impact,fps,.45)
        for t,v in [(-2,-2),(-.12,0),(.35,3.2),(2.85,5)]:
            obj.rotation_euler.z = v*(1+i*.08)
            obj.keyframe_insert("rotation_euler",frame=impact+t*fps)
    for i in range(82):
        obj = mesh(c,"Shard",[(0,0,1),(.12,0,0),(0,.11,0),(-.08,-.12,0)],
                   [(0,1,2),(0,2,3),(0,3,1),(1,3,2)],gold if i%2 else core)
        a = rng.uniform(0,math.tau)
        direction = Vector((math.cos(a),math.sin(a),rng.uniform(-.62,1.25)))
        obj.rotation_euler = direction.to_track_quat("Z","Y").to_euler()
        size = rng.uniform(.055,.22)
        speed = rng.uniform(1.2,3.7)
        for t,r,scale in [(-.12,0,0),(.09,.38,1),(.55,.89,.53),(1.7,1.2,0)]:
            obj.location = Vector((0,0,2.25))+direction*r*speed
            obj.location.z -= .8*t*t
            obj.scale = (size*scale,)*3
            for key in ["location","scale"]:
                obj.keyframe_insert(key,frame=impact+t*fps)
    for pos,col,energy in [((0,-.9,2),VIOLET,320),((0,2,4),GOLD,820),((-3,-3,5),(.33,.48,1),470)]:
        light = bpy.data.lights.new("Burst","POINT")
        light.color, light.shadow_soft_size = col[:3], .65
        obj = bpy.data.objects.new("Burst",light)
        c.objects.link(obj)
        obj.location = pos
        for t,v in [(-2,.06),(-.16,.6),(-.05,.15),(0,3),(.15,1),(.85,.72),(2.8,.015)]:
            light.energy = energy*v
            light.keyframe_insert("energy",frame=impact+fps*t)
    camera = bpy.data.objects.new("Dolly",bpy.data.cameras.new("Dolly"))
    c.objects.link(camera)
    s.camera = camera
    camera.data.lens = 38
    for t,x,y,z,roll in [(-2,-2,-10,3,0),(-.15,-.5,-7.9,1.6,-.05),(0,0,-7,1.45,.06),
                         (.075,.28,-8.1,1.85,-.04),(.14,.09,-7.8,1.61,.018),(.24,.31,-8,1.74,-.01),
                         (.42,.48,-8.2,1.8,0),(3,3,-9,3.8,0)]:
        camera.location = (x,y,z)
        camera.rotation_euler = (Vector((0,0,2.32))-camera.location).to_track_quat("-Z","Y").to_euler()
        camera.rotation_euler.rotate_axis("Z",roll)
        for key in ["location","rotation_euler"]:
            camera.keyframe_insert(key,frame=impact+t*fps)
    glow(s)
    s.frame_set(1)
    return s
