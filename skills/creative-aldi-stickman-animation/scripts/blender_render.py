"""Renderer Blender Eevee (semi-realistis) untuk adegan 3D Creative Aldi Stickman Animation.

Dijalankan OLEH Blender (bukan Python biasa), dipanggil otomatis oleh scripts/blender_bridge.py:

  blender -b --factory-startup -P blender_render.py -- <dump.json>

dump.json dibuat dari adegan yang sama di Chromium (engine/3d/blender_export.js):
  static  : mesh (verts/faces/uv/warna), hint material, tekstur kanvas (PNG), langit, cahaya, partikel, karakter
  frames  : per frame global → matriks objek yang berubah, kamera, gambar papan karakter/sprite, posisi partikel
Hasil: <outDir>/f<frame 6 digit>.jpg (lapisan 3D saja; caption/transisi/grading digambar runtime Chromium).

Gaya: lingkungan semi-realistis (PBR, bayangan lembut, GI cepat, AO, bloom, depth of field, kabut mist) dengan
karakter stickman 2D bergaris tegas sebagai papan menghadap kamera — seperti referensi user.
Mendukung Blender 4.2+ (Eevee Next). Teruji di Blender 5.3.
"""
import json
import math
import os
import sys
import time

import bpy
from mathutils import Matrix, Vector

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DUMP = json.load(open(ARGV[0], encoding="utf-8"))
BASE = os.path.dirname(os.path.abspath(ARGV[0]))
IMG_DIR = os.path.join(BASE, DUMP.get("imgDir", "img"))
OUT_DIR = DUMP["outDir"]
ST = DUMP["static"]
OPTS = {**(DUMP.get("globalOpts") or {}), **(ST.get("opts") or {})}  # storyboard.blender ← meta.blender adegan
if os.environ.get("SA_BLENDER_OPTS"):  # debug/eksperimen: JSON yang menimpa opsi
    OPTS.update(json.loads(os.environ["SA_BLENDER_OPTS"]))
ENV = ST["env"]
Q = DUMP.get("quality", "normal")  # draft | normal | high
ROOT = Matrix.Rotation(math.radians(90), 4, "X")  # engine Y-atas → Blender Z-atas
V5 = bpy.app.version >= (5, 0, 0)


def log(*a):
    print("[blender]", *a, flush=True)


def srgb_to_lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_rgb(h, lin=True):
    h = (h or "#cccccc").strip()
    if h.startswith("rgb"):
        nums = [float(x) for x in h[h.index("(") + 1:h.index(")")].split(",")[:3]]
        r, g, b = [n / 255 for n in nums]
    else:
        h = h.lstrip("#")
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return tuple(srgb_to_lin(x) for x in (r, g, b)) if lin else (r, g, b)


def M(rows):
    return Matrix([rows[0:4], rows[4:8], rows[8:12], rows[12:16]])


# ---------------------------------------------------------------- scene & render settings
def setup_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    sc = bpy.context.scene
    engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y = DUMP["width"], DUMP["height"]
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 95
    sc.render.film_transparent = False
    sc.render.use_lock_interface = True
    # Khronos PBR Neutral: warna tetap cerah & saturasi terjaga (cocok gaya referensi); fallback Standard (Blender lama)
    for view in [OPTS.get("view", "Khronos PBR Neutral"), "Standard"]:
        try:
            sc.view_settings.view_transform = view
            break
        except Exception:
            continue
    for look in ([OPTS["look"]] if OPTS.get("look") else []) + ["None"]:
        try:
            sc.view_settings.look = look
            break
        except Exception:
            continue
    sc.view_settings.exposure = float(OPTS.get("exposure", 0.0))
    ee = sc.eevee
    samples = {"draft": 12, "normal": 32, "high": 64}.get(Q, 32)
    ee.taa_render_samples = int(OPTS.get("samples", samples))
    for k, v in (("use_shadows", True), ("use_raytracing", Q != "draft"), ("use_fast_gi", True),
                 ("shadow_ray_count", 2 if Q != "draft" else 1), ("shadow_step_count", 8 if Q == "high" else 6),
                 ("use_volumetric_shadows", False)):
        if hasattr(ee, k):
            try:
                setattr(ee, k, v)
            except Exception:
                pass
    if hasattr(ee, "fast_gi_method"):
        try:
            ee.fast_gi_method = "GLOBAL_ILLUMINATION"
        except Exception:
            pass
    if hasattr(ee, "fast_gi_distance"):
        ee.fast_gi_distance = 2.5
    try:
        ee.ray_tracing_options.resolution_scale = "2"
    except Exception:
        pass
    return sc


# ---------------------------------------------------------------- node helpers
def nodes_of(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    return nt, nt.nodes, nt.links


def sock(node, name, idx=0):
    """Socket input/output berdasarkan nama (aman lintas versi)."""
    for s in node.inputs:
        if s.name == name:
            return s
    return node.inputs[idx]


def principled(nodes):
    p = nodes.new("ShaderNodeBsdfPrincipled")
    return p


def set_in(node, name, value):
    for s in node.inputs:
        if s.name == name:
            try:
                s.default_value = value
            except Exception:
                pass
            return s
    return None


def mat_common(mat, two_sided=True, blend=False):
    mat.use_backface_culling = not two_sided
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED" if blend else "DITHERED"
    if hasattr(mat, "use_transparent_shadow"):
        mat.use_transparent_shadow = True


# hint material → (roughness, metallic, bump, variasi warna, pola)
HINTS = {
    None: (0.5, 0.0, 0.12, 0.08, "noise"),
    "paint": (0.5, 0.0, 0.1, 0.06, "noise"),
    "wood": (0.55, 0.0, 0.3, 0.3, "wood"),
    "foliage": (0.8, 0.0, 0.7, 0.3, "foliage"),
    "metal": (0.28, 1.0, 0.03, 0.04, "noise"),
    "glass": (0.03, 0.0, 0.0, 0.0, "glass"),
    "water": (0.04, 0.0, 0.35, 0.08, "water"),
    "grass": (0.9, 0.0, 0.5, 0.28, "grass"),
    "stone": (0.85, 0.0, 0.45, 0.16, "stone"),
    "fabric": (0.95, 0.0, 0.12, 0.08, "fabric"),
    "plastic": (0.3, 0.0, 0.02, 0.02, "noise"),
    "rubber": (0.9, 0.0, 0.04, 0.03, "noise"),
    "dirt": (0.95, 0.0, 0.4, 0.22, "stone"),
    "brick": (0.85, 0.0, 0.35, 0.15, "stone"),
}
_mat_cache = {}


def detail(nodes, links, color_out, kind, var, bump):
    """Tambahkan variasi warna & bump prosedural (inti kesan semi-realistis). Return (color_socket, normal_socket)."""
    tc = nodes.new("ShaderNodeTexCoord")
    if kind == "wood":
        tex = nodes.new("ShaderNodeTexWave")
        set_in(tex, "Scale", 3.5); set_in(tex, "Distortion", 6.0); set_in(tex, "Detail", 4.0)
        tex.wave_type = "RINGS"
        links.new(tc.outputs["Object"], tex.inputs["Vector"])
        fac = tex.outputs["Fac"]
    elif kind == "stone":
        tex = nodes.new("ShaderNodeTexVoronoi")
        set_in(tex, "Scale", 9.0)
        links.new(tc.outputs["Object"], tex.inputs["Vector"])
        fac = tex.outputs["Distance"]
    elif kind == "grass":
        tex = nodes.new("ShaderNodeTexNoise")
        set_in(tex, "Scale", 60.0); set_in(tex, "Detail", 8.0); set_in(tex, "Roughness", 0.7)
        links.new(tc.outputs["Object"], tex.inputs["Vector"])
        fac = tex.outputs["Fac"]
    elif kind == "water":
        tex = nodes.new("ShaderNodeTexNoise")
        set_in(tex, "Scale", 3.0); set_in(tex, "Detail", 6.0)
        links.new(tc.outputs["Object"], tex.inputs["Vector"])
        fac = tex.outputs["Fac"]
    elif kind == "foliage":
        tex = nodes.new("ShaderNodeTexVoronoi")
        set_in(tex, "Scale", 14.0)
        links.new(tc.outputs["Object"], tex.inputs["Vector"])
        fac = tex.outputs["Distance"]
    elif kind == "fabric":
        tex = nodes.new("ShaderNodeTexNoise")
        set_in(tex, "Scale", 220.0); set_in(tex, "Detail", 2.0)
        links.new(tc.outputs["Object"], tex.inputs["Vector"])
        fac = tex.outputs["Fac"]
    else:
        tex = nodes.new("ShaderNodeTexNoise")
        set_in(tex, "Scale", 14.0); set_in(tex, "Detail", 6.0); set_in(tex, "Roughness", 0.6)
        links.new(tc.outputs["Object"], tex.inputs["Vector"])
        fac = tex.outputs["Fac"]
    col = color_out
    if var > 0 and color_out is not None:
        mix = nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"
        rng = nodes.new("ShaderNodeMapRange")
        set_in(rng, "To Min", 1.0 - var); set_in(rng, "To Max", 1.0 + var * 0.4)
        links.new(fac, rng.inputs["Value"])
        mix.inputs[0].default_value = 1.0
        links.new(color_out, mix.inputs[6])
        comb = nodes.new("ShaderNodeCombineColor")
        for k in ("Red", "Green", "Blue"):
            links.new(rng.outputs["Result"], comb.inputs[k])
        links.new(comb.outputs[0], mix.inputs[7])
        col = mix.outputs[2]
    nrm = None
    if bump > 0:
        b = nodes.new("ShaderNodeBump")
        set_in(b, "Strength", bump); set_in(b, "Distance", 0.02)
        links.new(fac, b.inputs["Height"])
        nrm = b.outputs["Normal"]
    return col, nrm


def with_ao(nodes, links, color_sock, amount=None):
    """Bayangan kontak di sudut & celah (ambient occlusion) → benda terasa menyatu dengan ruang."""
    amount = float(OPTS.get("ao", 0.75)) if amount is None else amount
    if amount <= 0:
        return color_sock
    ao = nodes.new("ShaderNodeAmbientOcclusion")
    ao.inputs["Distance"].default_value = float(OPTS.get("aoDistance", 0.5))
    if hasattr(ao, "samples"):
        ao.samples = 8
    mixf = nodes.new("ShaderNodeMapRange")
    set_in(mixf, "To Min", 1.0 - amount); set_in(mixf, "To Max", 1.0)
    links.new(ao.outputs["AO"], mixf.inputs["Value"])
    mul = nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs[0].default_value = 1.0
    links.new(color_sock, mul.inputs[6])
    comb = nodes.new("ShaderNodeCombineColor")
    for k in ("Red", "Green", "Blue"):
        links.new(mixf.outputs["Result"], comb.inputs[k])
    links.new(comb.outputs[0], mul.inputs[7])
    return mul.outputs[2]


def make_surface_mat(o):
    """Material mesh: vertex color (warna face dari engine) + detail prosedural sesuai hint."""
    hint = o.get("mat")
    if hint not in HINTS:
        hint = None
    em = o.get("emissive") or o.get("mat") == "emissive"
    glow = o.get("glow")
    op = float(o.get("opacity", 1))
    key = ("surf", hint, em, glow, round(op, 3), bool(o.get("doubleSided")), o.get("rough"), o.get("metal"))
    if key in _mat_cache:
        return _mat_cache[key]
    mat = bpy.data.materials.new(f"surf_{hint or 'std'}_{len(_mat_cache)}")
    nt, nodes, links = nodes_of(mat)
    out = nodes.new("ShaderNodeOutputMaterial")
    attr = nodes.new("ShaderNodeAttribute"); attr.attribute_name = "Col"
    if em:
        e = nodes.new("ShaderNodeEmission")
        links.new(attr.outputs["Color"], e.inputs["Color"])
        e.inputs["Strength"].default_value = float(glow or 1.6)
        shader = e.outputs[0]
    else:
        rough, metal, bump, var, kind = HINTS[hint]
        p = principled(nodes)
        col, nrm = detail(nodes, links, attr.outputs["Color"], kind, var, bump * float(OPTS.get("detail", 1.0)))
        links.new(with_ao(nodes, links, col), p.inputs["Base Color"])
        if nrm is not None:
            links.new(nrm, p.inputs["Normal"])
        set_in(p, "Roughness", float(o.get("rough") if o.get("rough") is not None else rough))
        set_in(p, "Metallic", float(o.get("metal") if o.get("metal") is not None else metal))
        if kind == "glass":
            set_in(p, "Transmission Weight", 1.0); set_in(p, "IOR", 1.45)
            op = min(op, 0.35)
        if kind == "fabric":
            set_in(p, "Sheen Weight", 0.5)
        if glow:
            links.new(attr.outputs["Color"], sock(p, "Emission Color"))
            set_in(p, "Emission Strength", float(glow))
        shader = p.outputs[0]
    if op < 1:
        tr = nodes.new("ShaderNodeBsdfTransparent")
        mx = nodes.new("ShaderNodeMixShader"); mx.inputs[0].default_value = op
        links.new(tr.outputs[0], mx.inputs[1]); links.new(shader, mx.inputs[2])
        shader = mx.outputs[0]
    links.new(shader, out.inputs["Surface"])
    mat_common(mat, o.get("doubleSided", False) or op < 1, blend=op < 1)
    _mat_cache[key] = mat
    return mat


IMAGES = {}


def load_img(key):
    im = IMAGES.get(key)
    if im is None:
        im = bpy.data.images.load(os.path.join(IMG_DIR, key + ".png"), check_existing=False)
        im.alpha_mode = "STRAIGHT"
        IMAGES[key] = im
    return im


def make_textured_mat(o, key):
    """Permukaan bertekstur kanvas (dinding, lantai, poster): warna dari gambar + relief dari kecerahan gambar."""
    hint = o.get("mat")
    mat = bpy.data.materials.new(f"tex_{o['id']}")
    nt, nodes, links = nodes_of(mat)
    out = nodes.new("ShaderNodeOutputMaterial")
    it = nodes.new("ShaderNodeTexImage"); it.image = load_img(key); it.interpolation = "Cubic"
    it.extension = "EXTEND"
    uvn = nodes.new("ShaderNodeUVMap"); uvn.uv_map = "UV"
    links.new(uvn.outputs[0], it.inputs[0])
    if o.get("emissive"):
        e = nodes.new("ShaderNodeEmission"); links.new(it.outputs["Color"], e.inputs["Color"])
        shader = e.outputs[0]
    else:
        p = principled(nodes)
        rough, metal, bump, var, kind = HINTS.get(hint if hint in HINTS else None)
        # variasi halus (plester/cat tidak rata) + AO → tidak terlihat seperti cetakan datar
        col, _ = detail(nodes, links, it.outputs["Color"], "noise", 0.07, 0)
        links.new(with_ao(nodes, links, col), p.inputs["Base Color"])
        set_in(p, "Roughness", float(o.get("rough") or (0.7 if hint is None else rough)))
        set_in(p, "Metallic", float(o.get("metal") or metal))
        # relief: kecerahan tekstur → bump (serat kayu, nat ubin, bata tampil timbul)
        bw = nodes.new("ShaderNodeRGBToBW"); links.new(it.outputs["Color"], bw.inputs[0])
        b = nodes.new("ShaderNodeBump")
        set_in(b, "Strength", (0.35 if o.get("layer") == 0 else 0.15) * float(OPTS.get("detail", 1.0)))
        set_in(b, "Distance", 0.01)
        links.new(bw.outputs[0], b.inputs["Height"])
        # sedikit noise halus agar tidak terlihat seperti cetakan datar
        _, nrm = detail(nodes, links, None, "noise", 0, 0.12)
        if nrm is not None:
            links.new(nrm, b.inputs["Normal"])
        links.new(b.outputs["Normal"], p.inputs["Normal"])
        shader = p.outputs[0]
    op = float(o.get("opacity", 1))
    tr = nodes.new("ShaderNodeBsdfTransparent")
    mx = nodes.new("ShaderNodeMixShader")
    if op < 1:
        mm = nodes.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; mm.inputs[1].default_value = op
        links.new(it.outputs["Alpha"], mm.inputs[0]); links.new(mm.outputs[0], mx.inputs[0])
    else:
        links.new(it.outputs["Alpha"], mx.inputs[0])
    links.new(tr.outputs[0], mx.inputs[1]); links.new(shader, mx.inputs[2])
    links.new(mx.outputs[0], out.inputs["Surface"])
    mat_common(mat, o.get("doubleSided", True), blend=False)
    return mat, it


def make_board_mat(name, emission, lit=0.4):
    """Papan 2D (karakter/sprite): gambar kanvas, sedikit terkena cahaya agar menyatu dengan lingkungan."""
    mat = bpy.data.materials.new(name)
    nt, nodes, links = nodes_of(mat)
    out = nodes.new("ShaderNodeOutputMaterial")
    it = nodes.new("ShaderNodeTexImage"); it.interpolation = "Linear"; it.extension = "CLIP"
    p = principled(nodes)
    dim = nodes.new("ShaderNodeMix"); dim.data_type = "RGBA"; dim.blend_type = "MULTIPLY"
    dim.inputs[0].default_value = 1.0
    links.new(it.outputs["Color"], dim.inputs[6]); dim.inputs[7].default_value = (lit, lit, lit, 1)
    links.new(dim.outputs[2], p.inputs["Base Color"])
    set_in(p, "Roughness", 0.9); set_in(p, "Specular IOR Level", 0.1)
    links.new(it.outputs["Color"], sock(p, "Emission Color"))
    set_in(p, "Emission Strength", emission)
    lit_sh = p.outputs[0]
    tr = nodes.new("ShaderNodeBsdfTransparent")
    mx = nodes.new("ShaderNodeMixShader")
    links.new(it.outputs["Alpha"], mx.inputs[0])
    links.new(tr.outputs[0], mx.inputs[1]); links.new(lit_sh, mx.inputs[2])
    links.new(mx.outputs[0], out.inputs["Surface"])
    mat_common(mat, True, blend=False)
    return mat, it


# ---------------------------------------------------------------- objects
def new_obj(name, data):
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _hsv(hexc):
    import colorsys
    return colorsys.rgb_to_hsv(*hex_rgb(hexc, lin=False))


def auto_hint(o):
    """Tebak jenis material dari bentuk & warna bila adegan tidak memberi `mat` (bisa dimatikan: blender.autoMaterial=false)."""
    if o.get("mat") or o.get("emissive") or OPTS.get("autoMaterial", True) is False:
        return o.get("mat")
    cols = {f["c"] for f in o["mesh"]["faces"]}
    if len(cols) != 1 or o.get("tex"):
        return None
    h, sat, v = _hsv(next(iter(cols)))
    h *= 360
    green = 70 <= h <= 170 and sat > 0.25
    if o.get("shape") == "plane" and o.get("layer") == 0 and not o.get("decal") and green:
        return "grass"
    if o.get("shape") == "sphere" and green:
        return "foliage"
    if 15 <= h <= 45 and sat > 0.3 and v < 0.8 and o.get("shape") in ("box", "cylinder", "extrude", "plane", "custom"):
        return "wood"
    return None


def add_bevel(ob, o):
    """Tepi dibulatkan sedikit → menangkap cahaya seperti benda nyata (kesan semi-realistis paling besar)."""
    if OPTS.get("bevel", True) is False or o.get("shape") not in ("box", "extrude", "custom") or o.get("decal") or o.get("layer") == 0:
        return
    vs = o["mesh"]["verts"]
    if len(vs) > 4000:
        return
    ext = [max(v[i] for v in vs) - min(v[i] for v in vs) for i in range(3)]
    w = min(0.025, max(0.003, min(e for e in ext if e > 1e-4) * 0.06)) * float(OPTS.get("bevel", 1) if OPTS.get("bevel") not in (True, None) else 1)
    md = ob.modifiers.new("bevel", "BEVEL")
    md.width = w; md.segments = 2; md.limit_method = "ANGLE"; md.angle_limit = math.radians(40)
    md.harden_normals = False


GRASS_BLADE = None


def grass_blade(color):
    """Satu helai rumput (model sumbu Y-atas ruang engine)."""
    global GRASS_BLADE
    me = bpy.data.meshes.new("blade")
    v = [(-0.012, 0, 0), (0.012, 0, 0), (-0.008, 0.5, 0.01), (0.008, 0.5, 0.01), (0.0, 1.0, 0.04)]
    me.from_pydata(v, [], [(0, 1, 3, 2), (2, 3, 4)])
    me.update()
    mat = bpy.data.materials.new("grass_blade")
    nt, nodes, links = nodes_of(mat)
    out = nodes.new("ShaderNodeOutputMaterial")
    p = principled(nodes)
    base = hex_rgb(color)
    oi = nodes.new("ShaderNodeObjectInfo")
    tc = nodes.new("ShaderNodeTexCoord")
    sep = nodes.new("ShaderNodeSeparateXYZ"); links.new(tc.outputs["Object"], sep.inputs[0])
    ramp = nodes.new("ShaderNodeMix"); ramp.data_type = "RGBA"
    links.new(sep.outputs["Y"], ramp.inputs[0])
    ramp.inputs[6].default_value = (base[0] * 0.35, base[1] * 0.4, base[2] * 0.3, 1)
    ramp.inputs[7].default_value = (min(1, base[0] * 1.25), min(1, base[1] * 1.2), base[2] * 0.9, 1)
    var = nodes.new("ShaderNodeMix"); var.data_type = "RGBA"; var.blend_type = "MULTIPLY"
    links.new(oi.outputs["Random"], var.inputs[0])
    links.new(ramp.outputs[2], var.inputs[6]); var.inputs[7].default_value = (0.75, 0.85, 0.55, 1)
    links.new(var.outputs[2], p.inputs["Base Color"])
    set_in(p, "Roughness", 0.75)
    set_in(p, "Subsurface Weight", 0.15)
    links.new(p.outputs[0], out.inputs["Surface"])
    mat_common(mat, True)
    me.materials.append(mat)
    ob = new_obj("grass_blade", me)
    ob.hide_render = True
    ob.matrix_world = Matrix.Translation((0, 0, -1000))
    return ob


def add_grass(ob, o):
    """Rumput 3D (Geometry Nodes) di sekitar pusat lantai rumput: helai acak dengan variasi tinggi & warna."""
    g = OPTS.get("grass", True)
    if g is False:
        return
    g = g if isinstance(g, dict) else {}
    vs = o["mesh"]["verts"]
    ex = max(v[0] for v in vs) - min(v[0] for v in vs)
    ez = max(v[2] for v in vs) - min(v[2] for v in vs)
    R = float(g.get("radius", 12))
    sx, sz = min(ex, 2 * R), min(ez, 2 * R)
    dens = float(g.get("density", {"draft": 120, "normal": 260, "high": 450}.get(Q, 260)))
    dens = min(dens, 250000 / max(1, sx * sz))
    blade = grass_blade(o.get("color") or "#5fa040")
    ng = bpy.data.node_groups.new("grass", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi = N.new("NodeGroupInput"); go = N.new("NodeGroupOutput")
    grid = N.new("GeometryNodeMeshGrid")
    grid.inputs["Size X"].default_value = sx; grid.inputs["Size Y"].default_value = sz
    grid.inputs["Vertices X"].default_value = 24; grid.inputs["Vertices Y"].default_value = 24
    tr = N.new("GeometryNodeTransform")
    tr.inputs["Rotation"].default_value = (math.radians(-90), 0, 0)
    L.new(grid.outputs["Mesh"], tr.inputs["Geometry"])
    dist = N.new("GeometryNodeDistributePointsOnFaces")
    dist.inputs["Density"].default_value = dens
    L.new(tr.outputs["Geometry"], dist.inputs["Mesh"])
    oi = N.new("GeometryNodeObjectInfo"); oi.inputs["Object"].default_value = blade
    rr = N.new("FunctionNodeRandomValue"); rr.data_type = "FLOAT_VECTOR"
    rr.inputs["Min"].default_value = (-0.25, 0, -0.25); rr.inputs["Max"].default_value = (0.25, 6.283, 0.25)
    rs = N.new("FunctionNodeRandomValue"); rs.data_type = "FLOAT_VECTOR"
    hgt = float(g.get("height", 0.22))
    rs.inputs["Min"].default_value = (0.7, hgt * 0.45, 0.7); rs.inputs["Max"].default_value = (1.4, hgt * 1.25, 1.4)
    # kumpulan input "Min"/"Max" bertipe vektor bisa bukan yang pertama — set yang bertipe VECTOR
    for node, lo, hi in ((rr, (-0.25, 0, -0.25), (0.25, 6.283, 0.25)), (rs, (0.7, hgt * 0.45, 0.7), (1.4, hgt * 1.25, 1.4))):
        for sck in node.inputs:
            if sck.name == "Min" and sck.type == "VECTOR": sck.default_value = lo
            if sck.name == "Max" and sck.type == "VECTOR": sck.default_value = hi
    iop = N.new("GeometryNodeInstanceOnPoints")
    L.new(dist.outputs["Points"], iop.inputs["Points"])
    L.new(oi.outputs["Geometry"], iop.inputs["Instance"])
    vec_out = lambda n: next(o_ for o_ in n.outputs if o_.type == "VECTOR" and o_.enabled)
    L.new(vec_out(rr), iop.inputs["Rotation"])
    L.new(vec_out(rs), iop.inputs["Scale"])
    jn = N.new("GeometryNodeJoinGeometry")
    L.new(gi.outputs[0], jn.inputs[0]); L.new(iop.outputs[0], jn.inputs[0])
    L.new(jn.outputs[0], go.inputs[0])
    md = ob.modifiers.new("grass", "NODES"); md.node_group = ng
    log(f"rumput 3D: {sx:.0f}×{sz:.0f} m, ±{int(dens * sx * sz)} helai")


def build_mesh(o):
    o["mat"] = auto_hint(o)
    m = o["mesh"]
    me = bpy.data.meshes.new(o["id"])
    faces = [f["i"] for f in m["faces"]]
    me.from_pydata([tuple(v) for v in m["verts"]], [], faces)
    me.validate(clean_customdata=False)
    if len(me.polygons) != len(faces):  # validate membuang face rusak → warna per face tidak sejajar lagi
        log(f"peringatan: mesh {o['name']} punya face tidak valid")
    ca = me.color_attributes.new("Col", "BYTE_COLOR", "CORNER")
    cols = [hex_rgb(f["c"], lin=False) for f in m["faces"]]
    for pi, poly in enumerate(me.polygons):
        c = cols[pi] if pi < len(cols) else (0.8, 0.8, 0.8)
        for li in poly.loop_indices:
            ca.data[li].color_srgb = (c[0], c[1], c[2], 1.0)
        poly.use_smooth = bool(o.get("smooth")) and (m["faces"][pi]["s"] if pi < len(m["faces"]) else 0) == 1
    if m.get("uv"):
        uvl = me.uv_layers.new(name="UV")
        for poly in me.polygons:
            for li in poly.loop_indices:
                vi = me.loops[li].vertex_index
                u, v = m["uv"][vi]
                uvl.data[li].uv = (u, 1 - v)
    me.update()
    ob = new_obj(o["name"] or o["id"], me)
    if o.get("tex"):
        mat, node = make_textured_mat(o, o["tex"])
        TEXNODES[o["id"]] = node
    else:
        mat = make_surface_mat(o)
    me.materials.append(mat)
    ob.visible_shadow = bool(o.get("castShadow"))
    add_bevel(ob, o)
    if o.get("mat") == "grass" and o.get("shape") == "plane":
        try:
            add_grass(ob, o)
        except Exception as e:
            log("rumput dilewati:", e)
    return ob


def unit_plane(name):
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-0.5, 0, 0), (0.5, 0, 0), (0.5, 1, 0), (-0.5, 1, 0)], [], [(0, 1, 2, 3)])
    uvl = me.uv_layers.new(name="UV")
    for li, uv in zip(range(4), [(0, 0), (1, 0), (1, 1), (0, 1)]):
        uvl.data[li].uv = uv
    me.update()
    return me


def blob_mat(strength):
    mat = bpy.data.materials.new("blob")
    nt, nodes, links = nodes_of(mat)
    out = nodes.new("ShaderNodeOutputMaterial")
    tc = nodes.new("ShaderNodeTexCoord")
    gr = nodes.new("ShaderNodeTexGradient"); gr.gradient_type = "SPHERICAL"
    links.new(tc.outputs["Object"], gr.inputs[0])
    mm = nodes.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; mm.inputs[1].default_value = strength
    pw = nodes.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = 1.6
    links.new(gr.outputs["Fac"], pw.inputs[0]); links.new(pw.outputs[0], mm.inputs[0])
    tr = nodes.new("ShaderNodeBsdfTransparent")
    dk = nodes.new("ShaderNodeBsdfDiffuse"); dk.inputs["Color"].default_value = (0, 0, 0, 1)
    mx = nodes.new("ShaderNodeMixShader")
    links.new(mm.outputs[0], mx.inputs[0]); links.new(tr.outputs[0], mx.inputs[1]); links.new(dk.outputs[0], mx.inputs[2])
    links.new(mx.outputs[0], out.inputs["Surface"])
    mat_common(mat, True, blend=True)
    return mat


def glow_mat(color, strength):
    mat = bpy.data.materials.new("glow")
    nt, nodes, links = nodes_of(mat)
    out = nodes.new("ShaderNodeOutputMaterial")
    tc = nodes.new("ShaderNodeTexCoord")
    mp = nodes.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (0, -1, 0)
    mp.inputs["Scale"].default_value = (2, 2, 2)
    links.new(tc.outputs["Object"], mp.inputs[0])
    gr = nodes.new("ShaderNodeTexGradient"); gr.gradient_type = "QUADRATIC_SPHERE"
    links.new(mp.outputs[0], gr.inputs[0])
    e = nodes.new("ShaderNodeEmission"); e.inputs["Color"].default_value = (*hex_rgb(color), 1)
    e.inputs["Strength"].default_value = strength
    tr = nodes.new("ShaderNodeBsdfTransparent")
    mm = nodes.new("ShaderNodeMath"); mm.operation = "POWER"; mm.inputs[1].default_value = 2.2
    links.new(gr.outputs["Fac"], mm.inputs[0])
    sc_ = nodes.new("ShaderNodeMixShader")
    links.new(mm.outputs[0], sc_.inputs[0])
    links.new(tr.outputs[0], sc_.inputs[1]); links.new(e.outputs[0], sc_.inputs[2])
    links.new(sc_.outputs[0], out.inputs["Surface"])
    mat_common(mat, True, blend=True)
    return mat


TEXNODES = {}   # id → node gambar (papan & tekstur beranimasi)
OBJS = {}       # id → object blender
EXTRA = {}      # id → objek pendamping (blob, glow)
PARTS = {}      # id → list objek partikel
CUR_IMG = {}    # id → kunci gambar yang sedang dipakai


def build_world_objects():
    char_em = float(OPTS.get("charEmission", 0.75))
    blob_strength = min(0.85, float(ENV.get("shadow", 0.22)) * 2.6)
    plane = unit_plane("board")
    for o in ST["objects"]:
        t = o["type"]
        if t == "mesh":
            OBJS[o["id"]] = build_mesh(o)
        elif t == "character":
            mat, node = make_board_mat(f"char_{o['id']}", char_em)
            me = plane.copy(); me.materials.append(mat)
            ob = new_obj(o["name"] or o["id"], me)
            ob.visible_shadow = bool(o.get("shadow", True))
            OBJS[o["id"]] = ob; TEXNODES[o["id"]] = node
            if o.get("shadow", True):
                bm = bpy.data.meshes.new("blob")
                n = 32
                bm.from_pydata([(0, 0, 0)] + [(math.cos(a) * 1, 0, math.sin(a) * 1) for a in (2 * math.pi * i / n for i in range(n))], [],
                               [(0, (i + 1) % n + 1, i + 1) for i in range(n)])
                bm.materials.append(blob_mat(blob_strength))
                b = new_obj(f"{o['id']}_blob", bm)
                b.visible_shadow = False
                r = o["height"] * 0.2
                b["scale"] = (r, 1, r * 0.7)
                EXTRA[o["id"] + "_blob"] = b
        elif t == "sprite":
            mat, node = make_board_mat(f"spr_{o['id']}", 0.85)
            me = plane.copy(); me.materials.append(mat)
            ob = new_obj(o["name"] or o["id"], me)
            ob.visible_shadow = bool(o.get("castShadow"))
            OBJS[o["id"]] = ob; TEXNODES[o["id"]] = node
        elif t == "light":
            ld = bpy.data.lights.new(o["id"], "POINT")
            ld.color = hex_rgb(o["color"])
            ld.energy = float(o["intensity"]) * float(o["radius"]) ** 2 * 60 * float(OPTS.get("lights", 1.0))
            ld.shadow_soft_size = 0.08
            if hasattr(ld, "use_soft_falloff"):
                ld.use_soft_falloff = True
            ob = new_obj(o["name"] or o["id"], ld)
            OBJS[o["id"]] = ob
            gm = plane.copy(); gm.materials.append(glow_mat(o["color"], float(o["intensity"]) * 1.2))
            g = new_obj(f"{o['id']}_glow", gm); g.visible_shadow = False
            g["r"] = float(o["radius"])
            EXTRA[o["id"] + "_glow"] = g
        elif t == "particles":
            sm = bpy.data.meshes.new("p")
            import bmesh
            bmm = bmesh.new(); bmesh.ops.create_icosphere(bmm, subdivisions=1, radius=float(o["size"])); bmm.to_mesh(sm); bmm.free()
            pm = bpy.data.materials.new("part")
            nt, nodes, links = nodes_of(pm)
            out = nodes.new("ShaderNodeOutputMaterial")
            p = principled(nodes)
            p.inputs["Base Color"].default_value = (*hex_rgb(o["color"]), 1)
            sock(p, "Emission Color").default_value = (*hex_rgb(o["color"]), 1)
            set_in(p, "Emission Strength", 1.2)
            set_in(p, "Alpha", float(o.get("opacity", 1)))
            links.new(p.outputs[0], out.inputs["Surface"])
            mat_common(pm, True, blend=float(o.get("opacity", 1)) < 1)
            sm.materials.append(pm)
            lst = []
            for i in range(int(o["count"])):
                pob = new_obj(f"{o['id']}_{i}", sm); pob.visible_shadow = False; pob.hide_render = True
                lst.append(pob)
            PARTS[o["id"]] = lst


def setup_world_light():
    sc = bpy.context.scene
    w = bpy.data.worlds.new("sky"); sc.world = w
    nt, nodes, links = nodes_of(w)
    out = nodes.new("ShaderNodeOutputWorld")
    lp = nodes.new("ShaderNodeLightPath")
    sky = ENV.get("sky")
    if isinstance(sky, dict):
        top, bot = hex_rgb(sky.get("top")), hex_rgb(sky.get("bottom"))
        amb = tuple(0.55 * a + 0.45 * b for a, b in zip(top, bot))
    else:
        amb = (0.45, 0.52, 0.62)
    amb_bg = nodes.new("ShaderNodeBackground")
    amb_bg.inputs["Color"].default_value = (*amb, 1)
    amb_bg.inputs["Strength"].default_value = float(ENV.get("ambient", 0.55)) * float(OPTS.get("ambient", 1.1))
    tc = nodes.new("ShaderNodeTexCoord")
    it = nodes.new("ShaderNodeTexImage"); it.extension = "EXTEND"
    links.new(tc.outputs["Window"], it.inputs[0])
    cam_bg = nodes.new("ShaderNodeBackground")
    links.new(it.outputs["Color"], cam_bg.inputs["Color"])
    cam_bg.inputs["Strength"].default_value = 1.0
    mx = nodes.new("ShaderNodeMixShader")
    links.new(lp.outputs["Is Camera Ray"], mx.inputs[0])
    links.new(amb_bg.outputs[0], mx.inputs[1]); links.new(cam_bg.outputs[0], mx.inputs[2])
    links.new(mx.outputs[0], out.inputs["Surface"])
    TEXNODES["__sky"] = it
    # matahari
    sd = bpy.data.lights.new("sun", "SUN")
    sd.color = hex_rgb(ENV.get("lightColor", "#ffffff"))
    sd.energy = float(OPTS.get("sun", 4.0))
    sd.angle = math.radians(float(OPTS.get("sunSoft", 2.5)))
    sun = new_obj("sun", sd)
    d = (ROOT.to_3x3() @ Vector(ENV.get("sun") or [-0.45, 0.8, 0.4])).normalized()
    sun.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    # kabut → mist pass (dikomposit)
    fog = ENV.get("fog")
    if fog:
        w.mist_settings.start = float(fog.get("near", 10))
        w.mist_settings.depth = max(0.1, float(fog.get("far", 40)) - float(fog.get("near", 10)))
        w.mist_settings.falloff = "LINEAR"


def setup_camera():
    cd = bpy.data.cameras.new("cam")
    cd.sensor_fit = "VERTICAL"; cd.sensor_height = 24.0; cd.sensor_width = 24.0 * DUMP["width"] / DUMP["height"]
    cd.clip_start = 0.05; cd.clip_end = 500
    dof = OPTS.get("dof", {})
    if dof is not False:
        cd.dof.use_dof = True
        cd.dof.aperture_fstop = float((dof or {}).get("fstop", 4.0))
        cd.dof.aperture_blades = 7
    cam = new_obj("cam", cd)
    bpy.context.scene.camera = cam
    return cam


def setup_compositor():
    sc = bpy.context.scene
    bloom = OPTS.get("bloom", {"strength": 0.35, "threshold": 0.85})
    fog = ENV.get("fog")
    if not bloom and not fog:
        return
    try:
        if fog:
            bpy.context.view_layer.use_pass_mist = True
        if V5 or hasattr(sc, "compositing_node_group"):
            ng = bpy.data.node_groups.new("comp", "CompositorNodeTree")
            sc.compositing_node_group = ng
            ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            outn = ng.nodes.new("NodeGroupOutput")
            out_in = outn.inputs[0]
        else:
            sc.use_nodes = True
            ng = sc.node_tree
            for n in list(ng.nodes):
                ng.nodes.remove(n)
            outn = ng.nodes.new("CompositorNodeComposite")
            out_in = outn.inputs[0]
        L = ng.links
        rl = ng.nodes.new("CompositorNodeRLayers")
        img = rl.outputs["Image"]
        if fog:
            mix_t = "ShaderNodeMix" if V5 else "CompositorNodeMixRGB"
            mx = ng.nodes.new(mix_t)
            col = (*hex_rgb(fog.get("color", "#cfd8e8")), 1)
            fmax = float(fog.get("max", 0.85))
            mm = ng.nodes.new("ShaderNodeMath" if V5 else "CompositorNodeMath"); mm.operation = "MULTIPLY"
            mm.inputs[1].default_value = fmax
            L.new(rl.outputs["Mist"], mm.inputs[0])
            if mix_t == "ShaderNodeMix":
                mx.data_type = "RGBA"
                L.new(mm.outputs[0], mx.inputs[0]); L.new(img, mx.inputs[6]); mx.inputs[7].default_value = col
                img = mx.outputs[2]
            else:
                L.new(mm.outputs[0], mx.inputs[0]); L.new(img, mx.inputs[1]); mx.inputs[2].default_value = col
                img = mx.outputs[0]
        if bloom:
            g = ng.nodes.new("CompositorNodeGlare")
            if "Type" in [s.name for s in g.inputs]:
                g.inputs["Type"].default_value = "Bloom"
                set_in(g, "Threshold", float(bloom.get("threshold", 0.85)))
                set_in(g, "Strength", float(bloom.get("strength", 0.35)))
                set_in(g, "Size", float(bloom.get("size", 0.6)))
                set_in(g, "Quality", "High" if Q == "high" else "Medium")
            else:
                g.glare_type = "BLOOM" if "BLOOM" in [e.identifier for e in g.bl_rna.properties["glare_type"].enum_items] else "FOG_GLOW"
                g.threshold = float(bloom.get("threshold", 0.85))
                g.mix = -1 + float(bloom.get("strength", 0.35)) * 0.6
                g.size = 8
            L.new(img, g.inputs[0])
            img = g.outputs[0]
        L.new(img, out_in)
    except Exception as e:  # komposit opsional: jangan gagalkan render
        log("compositor dilewati:", e)


# ---------------------------------------------------------------- per frame
def set_image(oid, key):
    node = TEXNODES.get(oid)
    if node is None or CUR_IMG.get(oid) == key:
        return
    old = CUR_IMG.get(oid)
    node.image = load_img(key)
    CUR_IMG[oid] = key
    if old and old not in CUR_IMG.values() and old in IMAGES:
        bpy.data.images.remove(IMAGES.pop(old))


def apply_frame(fr, cam):
    sc = bpy.context.scene
    for oid, m in fr["xf"].items():
        if oid.endswith("_blob"):
            b = EXTRA.get(oid)
            if b is not None:
                r = b["scale"]
                b.matrix_world = ROOT @ M(m) @ Matrix.Diagonal((r[0], 1, r[2], 1))
                b.hide_render = OBJS[oid[:-5]].hide_render
            continue
        ob = OBJS.get(oid)
        if ob is None:
            continue
        if m is None:
            ob.hide_render = True
        else:
            ob.hide_render = False
            ob.matrix_world = ROOT @ M(m)
        bl = EXTRA.get(oid + "_blob")
        if bl is not None:
            bl.hide_render = ob.hide_render
    for oid, key in fr["img"].items():
        set_image(oid, key)
    if fr.get("sky"):
        set_image("__sky", fr["sky"])
    for oid, pts in fr["parts"].items():
        for pob, p in zip(PARTS.get(oid, []), pts):
            if p is None:
                pob.hide_render = True
            else:
                pob.hide_render = False
                pob.location = ROOT @ Vector(p)
    c = fr["cam"]
    cam.matrix_world = ROOT @ M(c["m"])
    cam.data.lens = 12.0 / math.tan(math.radians(c["fov"]) / 2)
    if cam.data.dof.use_dof:
        cam.data.dof.focus_distance = max(0.1, c["focus"])
    # glow lampu menghadap kamera
    cr = cam.matrix_world.to_3x3()
    for gid, g in EXTRA.items():
        if gid.endswith("_glow"):
            lo = OBJS[gid[:-5]]
            r = g["r"]
            g.hide_render = lo.hide_render
            g.matrix_world = Matrix.Translation(lo.matrix_world.translation) @ (cr.to_4x4()) @ Matrix.Diagonal((r * 2, r * 2, 1, 1)) @ Matrix.Translation((0, -0.5, 0))


def main():
    t0 = time.time()
    sc = setup_scene()
    build_world_objects()
    setup_world_light()
    cam = setup_camera()
    setup_compositor()
    os.makedirs(OUT_DIR, exist_ok=True)
    frames = DUMP["frames"]
    log(f"adegan siap ({len(ST['objects'])} objek) dalam {time.time() - t0:.1f}s, render {len(frames)} frame [{Q}]")
    for k, fr in enumerate(frames):
        tf = time.time()
        apply_frame(fr, cam)
        out = os.path.join(OUT_DIR, f"f{fr['gi']:06d}.jpg")
        tmp = out[:-4] + ".tmp.jpg"
        sc.render.filepath = tmp
        bpy.ops.render.render(write_still=True)
        os.replace(tmp, out)  # file lengkap saja yang dianggap selesai (aman bila dihentikan)
        print(f"BLENDER_FRAME {k + 1}/{len(frames)} gi={fr['gi']} {time.time() - tf:.2f}s", flush=True)
    log(f"selesai {len(frames)} frame dalam {time.time() - t0:.1f}s")


main()
