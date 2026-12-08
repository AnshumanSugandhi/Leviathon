"""
blender_directed_scene.py - a small scene DIRECTED with six cues, built from code only.

Run (plain -b -P; never add --factory-startup):
  blender -b -P blender_directed_scene.py -- --out <dir> [--stills 1,60,120] [--anim]
      [--res 1080x1920] [--scale 50] [--frames 120] [--fps 30] [--engine eevee|cycles] [--samples N]
With neither --stills nor --anim it renders three stills (first, middle, last frame).

WHAT TO EDIT
  build_set() / build_subject()  geometry only. Replace the little robot and its desk with your subject.
                                 Keep the object names, or update the names the cues look up.
  cue_light()    key / fill / rim / world.          cue_texture()  procedural materials by name prefix.
  cue_depth()    camera, foreground, focus, haze.   cue_motion()   camera move + subject animation.
  cue_effects()  dust motes, bloom, vignette, look. cue_sound()    markers + hits.json for the sound pass.
Each cue is one function that only touches its own things, so one cue can be rewritten alone.
Timing is written as a fraction of the shot (0..1) and mapped to frames by fr(), so --frames rescales it.
Units are metres: the robot is 0.4 m tall, the desk top is z = 0, the camera looks along +Y.
Works on Blender 4.2+ and 5.x (API differences are guarded and commented). Deterministic: fixed SEED.
"""
import argparse, glob, json, math, os, random, sys, time
import bpy, bmesh
from mathutils import Vector

SEED = 7
N_FRAMES = 120            # overwritten by --frames

def fr(t):
    """Fraction of the shot (0..1) -> frame number."""
    return round(1 + t * (N_FRAMES - 1))

# ---------------------------------------------------------------- helpers
def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(prog="blender -b -P blender_directed_scene.py --")
    p.add_argument("--out", required=True)
    p.add_argument("--stills", default="", help="comma separated frames, e.g. 1,60,120")
    p.add_argument("--anim", action="store_true", help="render the whole shot to anim.mp4")
    p.add_argument("--res", default="1080x1920")
    p.add_argument("--engine", default="eevee", choices=["eevee", "cycles"])
    for flag, default in (("--scale", 50), ("--frames", 120), ("--fps", 30), ("--samples", 0)):
        p.add_argument(flag, type=int, default=default)    # scale = resolution %, samples 0 = draft default
    return p.parse_args(argv)

def new_scene(a):
    """A fresh scene made here, so the user's startup file (cube, lamp, settings) cannot leak in."""
    scene = bpy.data.scenes.new("Directed")
    for other in list(bpy.data.scenes):
        if other != scene:
            bpy.data.scenes.remove(other)
    for block in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.lights,
                  bpy.data.cameras, bpy.data.worlds):
        bpy.data.batch_remove(list(block))
    r = scene.render
    r.resolution_x, r.resolution_y = (int(v) for v in a.res.lower().split("x"))
    r.resolution_percentage = a.scale
    scene.frame_start, scene.frame_end, r.fps = 1, a.frames, a.fps
    if a.engine == "cycles":
        r.engine = "CYCLES"
        scene.cycles.samples, scene.cycles.use_denoising, scene.cycles.seed = a.samples or 48, True, SEED
    else:
        try:
            r.engine = "BLENDER_EEVEE_NEXT"      # Blender 4.2 - 4.5
        except TypeError:
            r.engine = "BLENDER_EEVEE"           # Blender 5.x renamed it back
        scene.eevee.taa_render_samples = a.samples or 64
    return scene

def add_mesh(scene, name, kind, size, loc=(0, 0, 0), rot=(0, 0, 0), parent=None, bevel=0.0, scale=(1, 1, 1)):
    """kind 'box': size=(x, y, z) | 'cyl': size=(radius, depth) | 'ball': size=(radius,). No bpy.ops."""
    bm = bmesh.new()
    if kind == "box":
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    elif kind == "cyl":
        bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=size[0], radius2=size[0], depth=size[1])
    else:
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=size[0])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    ob.location, ob.rotation_euler, ob.scale, ob.parent = loc, rot, scale, parent
    if bevel:                                     # rounded edges catch the light; razor-sharp edges look fake
        mod = ob.modifiers.new("Bevel", "BEVEL")
        mod.width, mod.segments, mod.limit_method = bevel, 4, "ANGLE"
        ob.modifiers.new("Normals", "WEIGHTED_NORMAL")
    return ob

def add_empty(scene, name, loc=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, None)
    scene.collection.objects.link(ob)
    ob.location, ob.parent = loc, parent
    return ob

def aim(ob, target):
    """Point the object's -Z (lights and cameras look down -Z) at a world position."""
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()

def fcurves_of(ob):
    ad = ob.animation_data
    try:                                          # Blender 4.4+/5.x: layered actions, curves live in a channelbag
        from bpy_extras import anim_utils
        return list(anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot).fcurves)
    except Exception:
        return list(ad.action.fcurves)            # Blender 4.2 - 4.3

def key(ob, path, t, value, index=-1, interp="BEZIER", ease="AUTO"):
    """Set + keyframe a value at shot fraction t. interp/ease shape the segment AFTER this key.
    BEZIER with auto-clamped handles = slow out / slow in. LINEAR, QUAD, BACK ... are also valid."""
    if index < 0:
        setattr(ob, path, value)
    else:
        getattr(ob, path)[index] = value
    ob.keyframe_insert(path, index=index, frame=fr(t))
    for fc in fcurves_of(ob):
        if fc.data_path == path and index in (-1, fc.array_index):
            for kp in fc.keyframe_points:
                if abs(kp.co.x - fr(t)) < 0.5:
                    kp.interpolation, kp.easing = interp, ease
                    kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"
            fc.update()

def node_tree_of(block):
    """Material / world with an empty node tree (4.x needs use_nodes; 5.x always has a tree)."""
    if not block.node_tree:
        block.use_nodes = True
    block.node_tree.nodes.clear()
    return block.node_tree, block.node_tree.nodes.new, block.node_tree.links.new

def proc_mat(name, color, rough=0.5, bump=0.3, scale=30.0, stretch=(1, 1, 1), metallic=0.0, emit=0.0, hue_var=0.0):
    """Procedural surface: one noise drives a little colour change, roughness change and a fine bump."""
    m = bpy.data.materials.new(name)
    nt, N, L = node_tree_of(m)
    out, bsdf, coord, mapp, noise, mix, rng, bmp = (N("ShaderNode" + n) for n in (
        "OutputMaterial", "BsdfPrincipled", "TexCoord", "Mapping", "TexNoise", "Mix", "MapRange", "Bump"))
    mapp.inputs["Scale"].default_value = stretch                           # e.g. (1, 16, 1) = wood grain
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = scale, 3.0
    mix.data_type = "RGBA"                                                 # sockets: 0 factor, 6 colour A, 7 colour B
    mix.inputs[6].default_value = (*color, 1.0)
    mix.inputs[7].default_value = (*(c * 0.55 for c in color), 1.0)
    rng.inputs[3].default_value, rng.inputs[4].default_value = max(rough - 0.15, 0.03), min(rough + 0.2, 1.0)
    bmp.inputs["Strength"].default_value, bmp.inputs["Distance"].default_value = bump, 0.004
    L(coord.outputs["Object"], mapp.inputs["Vector"])
    L(mapp.outputs["Vector"], noise.inputs["Vector"])
    for sock in (mix.inputs[0], rng.inputs[0], bmp.inputs["Height"]):
        L(noise.outputs[0], sock)
    col = mix.outputs[2]
    if hue_var:                                                            # every object gets its own hue
        info, mad, hsv = N("ShaderNodeObjectInfo"), N("ShaderNodeMath"), N("ShaderNodeHueSaturation")
        mad.operation = "MULTIPLY_ADD"
        mad.inputs[1].default_value, mad.inputs[2].default_value = hue_var, 0.5 - hue_var / 2
        L(info.outputs["Random"], mad.inputs[0])
        L(mad.outputs[0], hsv.inputs["Hue"])
        L(col, hsv.inputs["Color"])
        col = hsv.outputs[0]
    L(col, bsdf.inputs["Base Color"])
    L(rng.outputs[0], bsdf.inputs["Roughness"])
    L(bmp.outputs[0], bsdf.inputs["Normal"])
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Emission Color"].default_value, bsdf.inputs["Emission Strength"].default_value = (*color, 1.0), emit
    L(bsdf.outputs[0], out.inputs["Surface"])
    return m

# ---------------------------------------------------------------- geometry (no look yet)
def build_set(scene):
    """Background layer: a desk, a wall, a shelf of books, and a stack of books with a mug in the mid-ground."""
    rnd = random.Random(SEED)
    add_mesh(scene, "Desk", "box", (3.4, 4.2, 0.1), (0, -0.7, -0.05), bevel=0.01)
    add_mesh(scene, "Wall", "box", (5.0, 0.1, 3.2), (0, 1.3, 1.3))
    add_mesh(scene, "Shelf", "box", (1.5, 0.24, 0.035), (0.1, 1.13, 0.80), bevel=0.006)
    x = -0.5
    while x < 0.62:                               # a row of books, uneven on purpose
        w, h = rnd.uniform(0.03, 0.06), rnd.uniform(0.19, 0.29)
        add_mesh(scene, "Book", "box", (w, 0.17, h), (x + w / 2, 1.13, 0.82 + h / 2),
                 rot=(0, rnd.choice((0, 0, 0, 0.12)), 0), bevel=0.004)
        x += w + rnd.uniform(0.004, 0.03)
    for i in range(3):
        add_mesh(scene, "Book", "box", (0.3 - i * 0.03, 0.22, 0.045), (0.36, 0.62, 0.0225 + i * 0.045),
                 rot=(0, 0, rnd.uniform(-0.3, 0.3)), bevel=0.005)
    add_mesh(scene, "Mug", "cyl", (0.045, 0.1), (0.36, 0.62, 0.185), bevel=0.008)

def build_subject(scene):
    """The subject: a small robot. 'Bot' (an empty on the ground) is what moves, squashes and stretches."""
    bot = add_empty(scene, "Bot", (-0.2, 0, 0))
    for sx in (-1, 1):
        add_mesh(scene, "Bot.Foot", "box", (0.075, 0.115, 0.056), (sx * 0.055, -0.012, 0.028), parent=bot, bevel=0.014)
        add_mesh(scene, "Bot.Arm", "box", (0.036, 0.055, 0.1), (sx * 0.124, 0, 0.115), parent=bot, bevel=0.014)
    add_mesh(scene, "Bot.Body", "box", (0.2, 0.15, 0.15), (0, 0, 0.115), parent=bot, bevel=0.035)
    head = add_empty(scene, "Bot.HeadPivot", (0, 0, 0.19), parent=bot)        # neck: the head nods from here
    add_mesh(scene, "Bot.Head", "box", (0.27, 0.2, 0.185), (0, 0, 0.1), parent=head, bevel=0.05)
    add_mesh(scene, "Bot.Screen", "box", (0.215, 0.02, 0.115), (0, -0.095, 0.1), parent=head, bevel=0.008)
    for sx in (-1, 1):
        add_mesh(scene, "Bot.Eye", "ball", (0.024,), (sx * 0.052, -0.103, 0.105), parent=head, scale=(1, 0.3, 1.25))
    ant = add_empty(scene, "Bot.AntennaPivot", (0, 0, 0.19), parent=head)     # secondary part: follow-through
    add_mesh(scene, "Bot.Stick", "cyl", (0.005, 0.1), (0, 0, 0.05), parent=ant)
    add_mesh(scene, "Bot.Bulb", "ball", (0.022,), (0, 0, 0.115), parent=ant)

# ---------------------------------------------------------------- CUE 1: LIGHT
def cue_light(scene):
    """One motivated key (low sun through a window on the left), a soft cool fill, a rim, a matching world."""
    def light(name, kind, loc, target, color, energy, **props):
        data = bpy.data.lights.new(name, kind)
        data.color, data.energy = color, energy
        for k, v in props.items():
            setattr(data, k, v)
        if hasattr(data, "use_shadow_jitter"):
            data.use_shadow_jitter = True         # EEVEE 4.2+: a real soft penumbra instead of a hard edge
        ob = bpy.data.objects.new(name, data)
        scene.collection.objects.link(ob)
        ob.location = loc
        aim(ob, target)
    # KEY: low, warm, from the left. 'angle' is the sun's size in the sky: bigger = softer shadow edge.
    light("Key.Sun", "SUN", (-3.0, -0.9, 1.5), (0, 0, 0.25), (1.0, 0.72, 0.46), 9.0, angle=math.radians(3))
    # The window the sun comes through (off screen, x = -1.6). It gives the light a shape and a reason:
    # a lit patch with dark around it, and the bars draw diagonal shadows on the wall.
    for nm, size, loc in (("Window.Low", (0.1, 5.0, 0.45), (-1.6, 0, 0.225)), ("Window.Top", (0.1, 5.0, 1.25), (-1.6, 0, 2.375)),
                          ("Window.Front", (0.1, 1.2, 1.3), (-1.6, -1.9, 1.1)), ("Window.Back", (0.1, 1.2, 1.3), (-1.6, 1.8, 1.1)),
                          ("Window.BarV", (0.05, 0.05, 1.3), (-1.6, 0.2, 1.1)), ("Window.BarH", (0.05, 2.5, 0.05), (-1.6, -0.05, 1.2))):
        add_mesh(scene, nm, "box", size, loc)
    # FILL: big, cool, weak, from the camera's right. It lifts the shadow side without killing the contrast.
    # volume_factor 0 keeps it from lighting the haze (a fill that glows in the air gives itself away).
    light("Fill.Area", "AREA", (1.6, -1.7, 1.0), (0, 0, 0.25), (0.55, 0.7, 1.0), 9.0, size=1.8, volume_factor=0.0)
    # RIM: from behind, opposite the key. It draws a bright edge that cuts the subject off the background.
    light("Rim.Area", "AREA", (0.85, 0.95, 0.95), (-0.05, 0, 0.3), (1.0, 0.86, 0.7), 45.0, size=0.5, volume_factor=0.2)
    # WORLD: a dusk gradient that agrees with the sun - warm at the horizon, blue above. Here it is ambient only.
    world = bpy.data.worlds.new("Dusk")
    nt, N, L = node_tree_of(world)
    coord, sep, ramp, bg, out = (N("ShaderNode" + n) for n in ("TexCoord", "SeparateXYZ", "ValToRGB", "Background", "OutputWorld"))
    stops = ramp.color_ramp.elements
    stops[0].position, stops[0].color = 0.5, (0.95, 0.55, 0.32, 1)        # horizon glow
    stops[1].position, stops[1].color = 0.9, (0.10, 0.20, 0.45, 1)        # zenith
    bg.inputs["Strength"].default_value = 0.2                             # low: the key must stay the boss
    L(coord.outputs["Generated"], sep.inputs[0])
    L(sep.outputs["Z"], ramp.inputs[0])
    L(ramp.outputs[0], bg.inputs[0])
    L(bg.outputs[0], out.inputs["Surface"])
    scene.world = world
    if scene.render.engine != "CYCLES":
        scene.eevee.use_shadows, scene.eevee.use_raytracing = True, True

# ---------------------------------------------------------------- CUE 2: TEXTURE
def cue_texture(scene):
    """Every surface gets a procedural material, chosen by object-name prefix (the longest prefix wins)."""
    looks = {
        "Desk": proc_mat("Wood", (0.2, 0.105, 0.055), rough=0.42, bump=0.25, scale=9, stretch=(1, 16, 1)),
        "Wall": proc_mat("Plaster", (0.06, 0.24, 0.30), rough=0.85, bump=0.35, scale=28),
        "Window": proc_mat("Plaster.Dark", (0.08, 0.08, 0.08), rough=0.9, bump=0.3, scale=45),
        "Shelf": proc_mat("Wood.Dark", (0.16, 0.08, 0.04), rough=0.5, bump=0.25, scale=12, stretch=(1, 14, 1)),
        "Book": proc_mat("Cloth", (0.5, 0.14, 0.1), rough=0.8, bump=0.4, scale=90, hue_var=0.6),
        "Mug": proc_mat("Ceramic", (0.85, 0.80, 0.70), rough=0.22, bump=0.08, scale=25),
        "Pot": proc_mat("Terracotta", (0.55, 0.22, 0.12), rough=0.8, bump=0.6, scale=60),
        "Leaf": proc_mat("Leaf", (0.10, 0.33, 0.10), rough=0.4, bump=0.3, scale=6, hue_var=0.08),
        "Bot": proc_mat("Paint.Yellow", (1.0, 0.58, 0.04), rough=0.38, bump=0.05, scale=45),
        "Bot.Head": proc_mat("Paint.Cream", (0.88, 0.80, 0.66), rough=0.36, bump=0.05, scale=45),
        "Bot.Foot": proc_mat("Rubber", (0.05, 0.05, 0.06), rough=0.7, bump=0.5, scale=120),
        "Bot.Stick": proc_mat("Metal", (0.6, 0.6, 0.62), rough=0.3, bump=0.1, scale=90, metallic=1.0),
        "Bot.Screen": proc_mat("Glass.Dark", (0.015, 0.02, 0.03), rough=0.12, bump=0.03, scale=40),
        "Bot.Eye": proc_mat("Glow.Eye", (0.35, 0.95, 1.0), bump=0.0, emit=7.0),
        "Bot.Bulb": proc_mat("Glow.Bulb", (1.0, 0.25, 0.08), bump=0.0, emit=9.0),
    }
    for ob in scene.objects:
        if ob.type == "MESH" and not ob.data.materials:
            hits = [p for p in looks if ob.name.startswith(p)]
            if hits:
                ob.data.materials.append(looks[max(hits, key=len)])
            else:
                print("WARNING: no material for", ob.name, "- it would render default grey")

# ---------------------------------------------------------------- CUE 3: DEPTH
def cue_depth(scene):
    """Three layers (a soft plant in front / the robot / shelf and wall), focus on the subject, haze in the air."""
    rnd = random.Random(SEED + 1)
    cam_data = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam_data.lens = 50
    cam.location = (0.0, -1.95, 0.4)                                       # low, near the subject's eye level
    target = add_empty(scene, "Camera.Aim", (-0.09, 0, 0.3))               # what the frame is centred on
    track = cam.constraints.new("TRACK_TO")
    track.target, track.track_axis, track.up_axis = target, "TRACK_NEGATIVE_Z", "UP_Y"
    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = bpy.data.objects["Bot.HeadPivot"]          # focus follows the subject
    cam_data.dof.aperture_fstop = 1.6                                      # lower = blurrier front and back
    # FOREGROUND: a plant between the lens and the subject, at the frame edge. It is meant to be soft.
    # Keep it off the subject for the WHOLE move: things near the lens slide outward fast as the camera pushes in.
    add_mesh(scene, "Pot", "cyl", (0.065, 0.11), (0.25, -0.75, 0.055), bevel=0.01)
    for _ in range(9):
        ang, reach = rnd.uniform(1.2, 3.9), rnd.uniform(0.04, 0.11)
        add_mesh(scene, "Leaf", "ball", (1.0,), (0.25 + math.cos(ang) * reach, -0.75 + math.sin(ang) * reach * 0.6,
                 rnd.uniform(0.14, 0.33)), rot=(rnd.uniform(0.5, 1.2), 0, ang - math.pi / 2), scale=(0.035, 0.11, 0.006))
    # ATMOSPHERE: a thin scattering volume. Far things fade toward the light colour; the sun gets a visible beam.
    haze = add_mesh(scene, "Haze", "box", (3.1, 4.4, 2.4), (0, -0.75, 1.2))
    m = bpy.data.materials.new("Haze")
    nt, N, L = node_tree_of(m)
    vol, out = N("ShaderNodeVolumeScatter"), N("ShaderNodeOutputMaterial")
    vol.inputs["Density"].default_value = 0.05                             # 0.02 clear room ... 0.3 fog
    vol.inputs["Anisotropy"].default_value = 0.35
    L(vol.outputs[0], out.inputs["Volume"])
    haze.data.materials.append(m)
    haze.display_type = "WIRE"
    if scene.render.engine != "CYCLES":
        scene.eevee.volumetric_tile_size, scene.eevee.volumetric_samples = "4", 96
        scene.eevee.use_volumetric_shadows = True

# ---------------------------------------------------------------- CUE 4: MOTION
def cue_motion(scene):
    """Eased camera push-in + a hop that shows the animation principles. Returns the hits for cue_sound()."""
    D = bpy.data.objects
    cam, aim_at, bot, head, ant = scene.camera, D["Camera.Aim"], D["Bot"], D["Bot.HeadPivot"], D["Bot.AntennaPivot"]
    # CAMERA: one push-in with a slow pan that follows the hop. Two keys each (slow out / slow in),
    # so the move can only go one way - it never pulls back.
    key(cam, "location", 0.0, (0.0, -1.95, 0.4))
    key(cam, "location", 1.0, (0.0, -1.5, 0.34))
    key(aim_at, "location", 0.0, (-0.09, 0, 0.3))
    key(aim_at, "location", 1.0, (0.05, 0, 0.3))
    x0, x1, jump = -0.2, 0.02, 0.2
    T_ANT, T_CROUCH, T_OFF, T_APEX, T_LAND, T_SETTLE, T_TILT = 0.14, 0.27, 0.33, 0.43, 0.53, 0.72, 0.9
    # SQUASH & STRETCH (volume kept: when Z shrinks, X and Y grow), with ANTICIPATION before and OVERSHOOT after.
    for t, z in ((0.0, 1.0), (T_ANT, 1.0), (T_CROUCH, 0.7), (T_OFF, 1.22), (T_APEX, 1.03), (T_LAND, 1.15),
                 (T_LAND + 0.035, 0.66), (T_LAND + 0.1, 1.1), (T_LAND + 0.15, 0.97), (T_SETTLE, 1.0)):
        key(bot, "scale", t, (1 / math.sqrt(z), 1 / math.sqrt(z), z))
    # ARC: constant sideways speed (LINEAR) + QUAD ease out / in on the height = a true parabola.
    key(bot, "location", T_OFF, x0, index=0, interp="LINEAR")
    key(bot, "location", T_LAND, x1, index=0)
    key(bot, "location", T_OFF, 0.0, index=2, interp="QUAD", ease="EASE_OUT")
    key(bot, "location", T_APEX, jump, index=2, interp="QUAD", ease="EASE_IN")
    key(bot, "location", T_LAND, 0.0, index=2)
    # LEAN (Y): back in the anticipation, into the jump, then past upright and back.
    for t, deg in ((T_ANT, 0), (T_CROUCH, -10), (T_OFF, 12), (T_APEX, 4), (T_LAND, -6), (T_LAND + 0.08, 5), (T_SETTLE, 0)):
        key(bot, "rotation_euler", t, math.radians(deg), index=1)
    # TURN (Z): faces where it is going, then turns to the camera - past the pose and back (overshoot, settle).
    for t, deg in ((0.0, 24), (T_LAND, 24), (T_LAND + 0.13, -9), (T_LAND + 0.2, 3), (T_SETTLE + 0.04, 0)):
        key(bot, "rotation_euler", t, math.radians(deg), index=2)
    # FOLLOW-THROUGH: head and antenna start late, go further, and keep swinging after the body has stopped.
    for t, deg in ((T_ANT, 0), (T_CROUCH + 0.02, 9), (T_OFF + 0.03, -8), (T_LAND + 0.05, 13), (T_LAND + 0.13, -4), (T_SETTLE + 0.05, 0)):
        key(head, "rotation_euler", t, math.radians(deg), index=0)
    for t, deg in ((T_ANT, 0), (T_CROUCH + 0.03, 22), (T_OFF + 0.05, -42), (T_APEX + 0.04, -18), (T_LAND + 0.05, 48),
                   (T_LAND + 0.11, -30), (T_LAND + 0.17, 17), (T_LAND + 0.23, -8), (T_LAND + 0.3, 0)):
        key(ant, "rotation_euler", t, math.radians(deg), index=1)
    # LAST BEAT: a small curious head tilt, so the end of the shot is not a frozen pose.
    for t, deg in ((T_TILT - 0.07, 0), (T_TILT, 12), (T_TILT + 0.06, 9)):
        key(head, "rotation_euler", t, math.radians(deg), index=1)
    scene.render.use_motion_blur, scene.render.motion_blur_shutter = True, 0.5       # 180 degree shutter
    return [("anticipation", fr(T_CROUCH)), ("takeoff", fr(T_OFF)), ("land", fr(T_LAND)),
            ("turn_to_camera", fr(T_LAND + 0.13)), ("settle", fr(T_SETTLE)), ("head_tilt", fr(T_TILT))]

# ---------------------------------------------------------------- CUE 5: EFFECTS
def cue_effects(scene):
    """Something alive in the air (dust motes in the sun) + a light grade: bloom, soft vignette, filmic look."""
    rnd = random.Random(SEED + 2)
    bm = bmesh.new()
    for _ in range(45):                                                    # few and tiny: dust, not snow
        made = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=rnd.uniform(0.0008, 0.002))
        spot = Vector((rnd.uniform(-0.55, 0.5), rnd.uniform(-1.3, 0.7), rnd.uniform(0.05, 0.95)))
        bmesh.ops.translate(bm, vec=spot, verts=made["verts"])
    me = bpy.data.meshes.new("Motes")
    bm.to_mesh(me)
    bm.free()
    motes = bpy.data.objects.new("Motes", me)
    scene.collection.objects.link(motes)
    me.materials.append(proc_mat("Glow.Mote", (1.0, 0.8, 0.55), bump=0.0, emit=2.5))
    key(motes, "location", 0.0, (0, 0, 0), interp="LINEAR")                # a slow drift up and across
    key(motes, "location", 1.0, (0.05, 0.02, 0.07))
    for transform, look in (("AgX", "AgX - Medium High Contrast"), ("Filmic", "Medium High Contrast")):
        try:                                                               # the filmic look lives in colour management
            scene.view_settings.view_transform, scene.view_settings.look = transform, look
            break
        except TypeError:
            continue
    try:                                                                   # compositor: bloom, then a vignette
        r = scene.render
        width, aspect = r.resolution_x * r.resolution_percentage / 100, r.resolution_y / r.resolution_x
        if hasattr(scene, "compositing_node_group"):                       # Blender 5.x: a node group, values on sockets
            nt = bpy.data.node_groups.new("Directed Grade", "CompositorNodeTree")
            nt.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            scene.compositing_node_group = nt
            N, L = nt.nodes.new, nt.links.new
            rl, glare, mask, blur, mix, out = (N(n) for n in ("CompositorNodeRLayers", "CompositorNodeGlare",
                                               "CompositorNodeEllipseMask", "CompositorNodeBlur", "ShaderNodeMix", "NodeGroupOutput"))
            glare.inputs["Type"].default_value = "Bloom"
            glare.inputs["Threshold"].default_value, glare.inputs["Strength"].default_value = 1.0, 0.35
            mask.inputs["Size"].default_value = (1.15, 1.15 * aspect)      # both in units of the image WIDTH
            blur.inputs["Size"].default_value = (width * 0.22, width * 0.22)
            mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
            fac, a, b, res = mix.inputs[0], mix.inputs[6], mix.inputs[7], mix.outputs[2]
        else:                                                              # Blender 4.2 - 4.5: scene.node_tree, values on nodes
            scene.use_nodes = True
            nt = scene.node_tree
            nt.nodes.clear()
            N, L = nt.nodes.new, nt.links.new
            rl, glare, mask, blur, mix, out = (N("CompositorNode" + n) for n in ("RLayers", "Glare", "EllipseMask", "Blur", "MixRGB", "Composite"))
            glare.glare_type, glare.threshold, glare.mix = "FOG_GLOW", 1.0, -0.6
            mask.width, mask.height = 1.15, 1.15 * aspect
            blur.size_x = blur.size_y = int(width * 0.22)
            mix.blend_type = "MULTIPLY"
            fac, a, b, res = mix.inputs[0], mix.inputs[1], mix.inputs[2], mix.outputs[0]
        rl.scene = scene
        fac.default_value = 0.4                                            # vignette strength: keep it under 0.5
        L(rl.outputs["Image"], glare.inputs["Image"])
        L(mask.outputs[0], blur.inputs["Image"])
        L(glare.outputs["Image"], a)
        L(blur.outputs[0], b)
        L(res, out.inputs[0])
    except Exception as err:
        print("WARNING: compositor grade skipped on this Blender version:", err)

# ---------------------------------------------------------------- CUE 6: SOUND
def cue_sound(scene, hits, out_dir):
    """No audio is made here. Mark the frames where actions land and write them out for the sound pass."""
    for name, frame in hits:
        scene.timeline_markers.new(name, frame=frame)
    fps = scene.render.fps
    data = {"fps": fps, "frame_start": scene.frame_start, "frame_end": scene.frame_end,
            "hits": [{"name": n, "frame": f, "time_s": round((f - 1) / fps, 3)} for n, f in hits]}
    path = os.path.join(out_dir, "hits.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    print("WROTE", path)

# ---------------------------------------------------------------- render
def render(scene, a, out_dir):
    r = scene.render
    stills = [int(s) for s in a.stills.split(",") if s.strip()]
    if not stills and not a.anim:
        stills = [1, fr(0.5), a.frames]
    for f in stills:
        scene.frame_set(f)
        r.image_settings.file_format = "PNG"
        r.filepath = os.path.join(out_dir, "still_%04d.png" % f)
        t0 = time.time()
        bpy.ops.render.render(write_still=True, scene=scene.name)
        print("WROTE %s (%.1f s)" % (r.filepath, time.time() - t0))
    if a.anim:
        if hasattr(r.image_settings, "media_type"):
            r.image_settings.media_type = "VIDEO"                          # Blender 5.x: choose the media type first
        r.image_settings.file_format = "FFMPEG"
        r.ffmpeg.format, r.ffmpeg.codec, r.ffmpeg.constant_rate_factor = "MPEG4", "H264", "HIGH"
        r.filepath = os.path.join(out_dir, "anim.mp4")
        t0 = time.time()
        bpy.ops.render.render(animation=True, scene=scene.name)
        took = time.time() - t0
        for path in sorted(glob.glob(os.path.join(out_dir, "anim*.mp4"))):
            print("WROTE %s (%d frames, %.1f s, %.2f s/frame)" % (path, a.frames, took, took / a.frames))

def main():
    global N_FRAMES
    a = parse_args()
    N_FRAMES = a.frames
    out_dir = os.path.abspath(a.out)
    os.makedirs(out_dir, exist_ok=True)
    scene = new_scene(a)
    build_set(scene)
    build_subject(scene)
    cue_depth(scene)          # makes the camera, the foreground and the haze, so it runs before cue_texture
    cue_light(scene)
    cue_texture(scene)        # after everything that adds meshes
    hits = cue_motion(scene)
    cue_effects(scene)
    cue_sound(scene, hits, out_dir)
    render(scene, a, out_dir)

if __name__ == "__main__":
    main()
