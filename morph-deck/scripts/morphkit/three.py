"""
3D for PowerPoint Morph: mesh generators, glTF-binary writer/loader, PowerPoint camera framing,
software renderers (raster fallback + motion preview) and the am3d:model3d XML.

Conventions (verified against PowerPoint-authored files and real exports):
  * glTF +Y up; PowerPoint's camera sits on +Z looking at the origin, 45 deg field of view.
  * am3d:rot ax/ay/az (degrees) compose as R = Rz . Ry . Rx, counter-clockwise positive.
  * Morph interpolates the rotation per axis along the SHORTER way round: keep every step < 150 deg
    on each axis or the model may spin the wrong way.
  * Meshes are recentred on the origin when written, so preTrans stays 0.
"""
from __future__ import annotations

import io
import json
import math
import struct
import uuid
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

EMU_PER_M = 36_000_000
FOV_DEG = 45.0
_TAN = math.tan(math.radians(FOV_DEG / 2))
NS_AM3D = "http://schemas.microsoft.com/office/drawing/2017/model3d"
REL_MODEL3D = "http://schemas.microsoft.com/office/2017/06/relationships/model3d"


# --------------------------------------------------------------------------- #
# noise + textures
# --------------------------------------------------------------------------- #
def _hash(ix, iy, iz):
    return ((ix * 73856093) ^ (iy * 19349663) ^ (iz * 83492791)) & 0xFFFFF


_TAB = {}


def value_noise3(P, seed=0):
    if seed not in _TAB:
        _TAB[seed] = np.random.default_rng(seed).random(1 << 20, dtype=np.float32)
    tab = _TAB[seed]
    Pf = np.floor(P)
    f = P - Pf
    i = Pf.astype(np.int64)
    u = f * f * (3 - 2 * f)
    out = np.zeros(P.shape[0], np.float32)
    for dx in (0, 1):
        wx = u[:, 0] if dx else 1 - u[:, 0]
        for dy in (0, 1):
            wy = u[:, 1] if dy else 1 - u[:, 1]
            for dz in (0, 1):
                wz = u[:, 2] if dz else 1 - u[:, 2]
                out += tab[_hash(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz)] * wx * wy * wz
    return out


def fbm3(P, octaves=5, freq=2.0, seed=0, gain=0.5):
    acc = np.zeros(P.shape[0], np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        acc += amp * value_noise3(P * freq * (2 ** o), seed + o)
        tot += amp
        amp *= gain
    return acc / tot


def _equirect(W, H):
    lon = (np.arange(W) + 0.5) / W * 2 * math.pi - math.pi
    lat = math.pi / 2 - (np.arange(H) + 0.5) / H * math.pi
    LON, LAT = np.meshgrid(lon, lat)
    P = np.stack([np.cos(LAT) * np.sin(LON), np.sin(LAT), np.cos(LAT) * np.cos(LON)], -1).reshape(-1, 3)
    return P.astype(np.float32), LAT


def _hex(c):
    c = c.lstrip("#")
    return np.array([int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def ramp(t, stops):
    xs = np.array([s[0] for s in stops], np.float32)
    cs = np.stack([_hex(s[1]) for s in stops])
    return np.stack([np.interp(t, xs, cs[:, k]) for k in range(3)], -1)


def _img(rgb, H, W):
    return Image.fromarray((np.clip(rgb, 0, 1).reshape(H, W, 3) * 255 + 0.5).astype(np.uint8), "RGB")


PLANET_STYLES = {
    # name: (band strength, band freq, noise freq, colour stops)
    "saturn": (0.55, 11, 1.6, [(0, "#6E4A23"), (0.35, "#B07D43"), (0.62, "#D9B072"), (0.85, "#EBD3A0"), (1, "#F4E6C4")]),
    "jupiter": (0.7, 16, 2.2, [(0, "#5A3A26"), (0.3, "#A86B45"), (0.55, "#D9B48C"), (0.8, "#F0E2CC"), (1, "#C98F63")]),
    "titan": (0.15, 9, 1.6, [(0, "#8A4A16"), (0.35, "#C2722B"), (0.65, "#DC9A4A"), (1, "#EFC27D")]),
    "mars": (0.05, 6, 2.6, [(0, "#5A1F10"), (0.4, "#9C3B1C"), (0.7, "#C9653A"), (1, "#E59A6A")]),
    "neptune": (0.35, 10, 1.8, [(0, "#0D2A7A"), (0.45, "#2457C5"), (0.75, "#4E8DE8"), (1, "#A9CCF5")]),
    "venus": (0.25, 7, 1.4, [(0, "#8C6A3A"), (0.5, "#D9B47A"), (1, "#F4E3B8")]),
    "moon": (0.0, 1, 3.2, [(0, "#3C3C40"), (0.5, "#8D8D92"), (1, "#D9D9DC")]),
    "ice": (0.2, 8, 2.0, [(0, "#9EC8DD"), (0.5, "#D5EEF7"), (1, "#FFFFFF")]),
}


def tex_planet(style="saturn", W=1024, H=512, seed=5):
    band, bf, nf, stops = PLANET_STYLES[style]
    P, LAT = _equirect(W, H)
    n = fbm3(P, 5, nf, seed)
    lat = LAT.reshape(-1)
    bands = 0.5 + 0.5 * np.sin(np.sin(lat) * bf + n * 3.0)
    t = np.clip((1 - band) * n + band * bands, 0, 1)
    if style == "moon":
        craters = fbm3(P * 3.1 + 7, 3, 4.0, seed + 9)
        t = np.clip(t - 0.25 * (craters > 0.62), 0, 1)
    return _img(ramp(t, stops), H, W)


def tex_earth(W=1024, H=512, seed=3):
    P, LAT = _equirect(W, H)
    h = fbm3(P, 6, 1.4, seed)
    land = h > 0.52
    lat = np.abs(LAT.reshape(-1))
    ocean = ramp(np.clip((h - 0.2) / 0.32, 0, 1), [(0, "#06204F"), (1, "#1A5FA8")])
    ground = ramp(np.clip((h - 0.52) / 0.3, 0, 1), [(0, "#3E6B2E"), (0.5, "#8C7B4A"), (1, "#D9CFB0")])
    rgb = np.where(land[:, None], ground, ocean)
    ice = lat > 1.25
    rgb = np.where(ice[:, None], np.array([0.93, 0.95, 0.98]), rgb)
    clouds = np.clip((fbm3(P * 1.7 + 11, 5, 2.0, seed + 4) - 0.5) * 3, 0, 0.85)[:, None]
    return _img(rgb * (1 - clouds) + clouds, H, W)


def tex_sun(W=1024, H=512, seed=11):
    P, _ = _equirect(W, H)
    n = fbm3(P, 6, 3.0, seed)
    g = fbm3(P * 8, 2, 4.0, seed + 3)
    t = np.clip(0.65 * n + 0.35 * g, 0, 1)
    return _img(ramp(t, [(0, "#7A1A02"), (0.35, "#D9480F"), (0.6, "#F98C1B"), (0.85, "#FFD166"), (1, "#FFF3B0")]), H, W)


def tex_rings(W=1024, inner=1.24, outer=2.3, seed=2):
    r = np.linspace(0, 1, W)
    rng = np.random.default_rng(seed)
    fine = np.convolve(rng.random(W), np.ones(5) / 5, mode="same")
    dens = 0.55 + 0.45 * np.sin(r * 38) * 0.3 + (fine - 0.5) * 0.6
    gap = np.exp(-((r - 0.62) / 0.018) ** 2)                      # Cassini-like division
    a = np.clip(dens * (1 - 0.92 * gap), 0, 1) * np.clip(r * 8, 0, 1) * np.clip((1 - r) * 10, 0, 1)
    col = ramp(np.clip(0.4 + 0.6 * fine, 0, 1), [(0, "#9C7E58"), (0.5, "#CDB28A"), (1, "#EADBC0")])
    rgba = np.concatenate([col, a[:, None]], 1)
    img = Image.fromarray((np.repeat(rgba[None], 8, 0) * 255).astype(np.uint8), "RGBA")
    return img


# --------------------------------------------------------------------------- #
# meshes
# --------------------------------------------------------------------------- #
def sphere(n_lat=64, n_lon=128, r=1.0):
    lat = np.linspace(math.pi / 2, -math.pi / 2, n_lat + 1)
    lon = np.linspace(-math.pi, math.pi, n_lon + 1)
    LON, LAT = np.meshgrid(lon, lat)
    N = np.stack([np.cos(LAT) * np.sin(LON), np.sin(LAT), np.cos(LAT) * np.cos(LON)], -1).reshape(-1, 3)
    UV = np.stack([(LON + math.pi) / (2 * math.pi), (math.pi / 2 - LAT) / math.pi], -1).reshape(-1, 2)
    W = n_lon + 1
    i, j = np.meshgrid(np.arange(n_lat), np.arange(n_lon), indexing="ij")
    a = (i * W + j).ravel()
    b, c, d = a + 1, a + W, a + W + 1
    idx = np.stack([a, c, b, b, c, d], 1).ravel()
    return dict(positions=(N * r).astype(np.float32), normals=N.astype(np.float32), uvs=UV.astype(np.float32),
                indices=idx.astype(np.uint32))


def ring(r_in=1.24, r_out=2.3, segs=256):
    ang = np.linspace(0, 2 * math.pi, segs + 1)
    pos, nrm, uv, idx = [], [], [], []
    for side, ny in ((0, 1.0), (1, -1.0)):
        base = len(pos)
        for t in ang:
            for r, u in ((r_in, 0.0), (r_out, 1.0)):
                pos.append([r * math.cos(t), 0.0, r * math.sin(t)])
                nrm.append([0.0, ny, 0.0])
                uv.append([u, 0.5])
        for k in range(segs):
            i0, i1, i2, i3 = base + 2 * k, base + 2 * k + 1, base + 2 * k + 2, base + 2 * k + 3
            idx += [i0, i2, i1, i1, i2, i3] if side == 0 else [i0, i1, i2, i1, i3, i2]
    return dict(positions=np.array(pos, np.float32), normals=np.array(nrm, np.float32),
                uvs=np.array(uv, np.float32), indices=np.array(idx, np.uint32))


def lathe(profile, segs=96, cap_top=True, cap_bottom=True):
    """Surface of revolution around Y. profile: list of (radius, y) from bottom to top. UV u=angle, v=height."""
    prof = np.asarray(profile, np.float32)
    n = len(prof)
    ang = np.linspace(0, 2 * math.pi, segs + 1)
    # per-vertex normals from the 2D profile
    d = np.gradient(prof, axis=0)
    n2 = np.stack([d[:, 1], -d[:, 0]], 1)
    n2 /= np.linalg.norm(n2, axis=1, keepdims=True) + 1e-9
    pos, nrm, uv = [], [], []
    ys = prof[:, 1]
    v = (ys - ys.min()) / max(1e-6, ys.max() - ys.min())
    for k, t in enumerate(ang):
        c, s = math.cos(t), math.sin(t)
        for i in range(n):
            r, y = prof[i]
            pos.append([r * s, y, r * c])
            nrm.append([n2[i, 0] * s, n2[i, 1], n2[i, 0] * c])
            uv.append([k / segs, 1 - v[i]])
    idx = []
    for k in range(segs):
        for i in range(n - 1):
            a = k * n + i
            b = (k + 1) * n + i
            idx += [a, b, a + 1, a + 1, b, b + 1]
    out = dict(positions=np.array(pos, np.float32), normals=np.array(nrm, np.float32),
               uvs=np.array(uv, np.float32), indices=np.array(idx, np.uint32))
    caps = []
    for flag, i, ny in ((cap_bottom, 0, -1.0), (cap_top, n - 1, 1.0)):
        if not flag or prof[i, 0] < 1e-4:
            continue
        r, y = prof[i]
        cpos = [[0, y, 0]] + [[r * math.sin(t), y, r * math.cos(t)] for t in ang]
        cuv = [[0.5, 0.5]] + [[0.5 + 0.5 * math.sin(t), 0.5 + 0.5 * math.cos(t)] for t in ang]
        cidx = []
        for k in range(segs):
            cidx += [0, k + 1, k + 2] if ny > 0 else [0, k + 2, k + 1]
        caps.append(dict(positions=np.array(cpos, np.float32), normals=np.tile([0, ny, 0], (segs + 2, 1)).astype(np.float32),
                         uvs=np.array(cuv, np.float32), indices=np.array(cidx, np.uint32)))
    return out, caps


def rounded_box(w, h, d, r, seg=8):
    """Box with rounded vertical edges (phone/tablet/card slab). Front face (+Z) gets UV 0..1."""
    hw, hh = w / 2, h / 2
    r = min(r, hw, hh)
    # outline of a rounded rectangle in XY, counter-clockwise
    pts = []
    for cx, cy, a0 in ((hw - r, hh - r, 0), (-hw + r, hh - r, 90), (-hw + r, -hh + r, 180), (hw - r, -hh + r, 270)):
        for k in range(seg + 1):
            a = math.radians(a0 + 90 * k / seg)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    pts = np.array(pts, np.float32)
    m = len(pts)
    faces = []
    for z, nz in ((d / 2, 1.0), (-d / 2, -1.0)):
        P = np.concatenate([[[0, 0, z]], np.c_[pts, np.full(m, z)]]).astype(np.float32)
        uv = np.concatenate([[[0.5, 0.5]], np.c_[(pts[:, 0] + hw) / w, 1 - (pts[:, 1] + hh) / h]]).astype(np.float32)
        if nz < 0:
            uv[:, 0] = 1 - uv[:, 0]
        idx = []
        for k in range(m):
            a, b = k + 1, (k + 1) % m + 1
            idx += [0, a, b] if nz > 0 else [0, b, a]
        faces.append(dict(positions=P, normals=np.tile([0, 0, nz], (m + 1, 1)).astype(np.float32),
                          uvs=uv, indices=np.array(idx, np.uint32)))
    # side band
    pos, nrm, uv, idx = [], [], [], []
    cen = pts.mean(0)
    for k in range(m):
        p = pts[k]
        nv = p - np.array([np.clip(p[0], -hw + r, hw - r), np.clip(p[1], -hh + r, hh - r)])
        nv = nv / (np.linalg.norm(nv) + 1e-9)
        for z in (d / 2, -d / 2):
            pos.append([p[0], p[1], z])
            nrm.append([nv[0], nv[1], 0])
            uv.append([k / m, 0 if z > 0 else 1])
    for k in range(m):
        a, b = 2 * k, 2 * ((k + 1) % m)
        idx += [a, a + 1, b, b, a + 1, b + 1]
    side = dict(positions=np.array(pos, np.float32), normals=np.array(nrm, np.float32),
                uvs=np.array(uv, np.float32), indices=np.array(idx, np.uint32))
    return faces[0], faces[1], side


def grid_face(w, h, r, nx=36, ny=72, z=0.0):
    """Flat rounded rectangle facing +Z built from a fine grid (textures look right in previews too)."""
    xs = np.linspace(-w / 2, w / 2, nx + 1)
    ys = np.linspace(h / 2, -h / 2, ny + 1)
    X, Y = np.meshgrid(xs, ys)
    P = np.stack([X, Y, np.full_like(X, z)], -1).reshape(-1, 3)
    UV = np.stack([(X + w / 2) / w, (h / 2 - Y) / h], -1).reshape(-1, 2)
    idx = []
    W1 = nx + 1

    def inside(x, y):
        dx = max(abs(x) - (w / 2 - r), 0)
        dy = max(abs(y) - (h / 2 - r), 0)
        return dx * dx + dy * dy <= r * r * 1.0001

    for j in range(ny):
        for i in range(nx):
            a = j * W1 + i
            cx, cy = (xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2
            if inside(cx, cy):
                idx += [a, a + W1, a + 1, a + 1, a + W1, a + W1 + 1]
    return dict(positions=P.astype(np.float32), normals=np.tile([0, 0, 1.0], (len(P), 1)).astype(np.float32),
                uvs=UV.astype(np.float32), indices=np.array(idx, np.uint32))


def torus(R=1.0, r=0.35, seg=128, side=48):
    u = np.linspace(0, 2 * math.pi, seg + 1)
    v = np.linspace(0, 2 * math.pi, side + 1)
    U, V = np.meshgrid(u, v, indexing="ij")
    X = (R + r * np.cos(V)) * np.cos(U)
    Y = r * np.sin(V)
    Z = (R + r * np.cos(V)) * np.sin(U)
    N = np.stack([np.cos(V) * np.cos(U), np.sin(V), np.cos(V) * np.sin(U)], -1).reshape(-1, 3)
    P = np.stack([X, Y, Z], -1).reshape(-1, 3)
    UV = np.stack([U / (2 * math.pi), V / (2 * math.pi)], -1).reshape(-1, 2)
    Wd = side + 1
    i, j = np.meshgrid(np.arange(seg), np.arange(side), indexing="ij")
    a = (i * Wd + j).ravel()
    b, c, d = a + 1, a + Wd, a + Wd + 1
    idx = np.stack([a, b, c, b, d, c], 1).ravel()
    return dict(positions=P.astype(np.float32), normals=N.astype(np.float32), uvs=UV.astype(np.float32),
                indices=idx.astype(np.uint32))


# --------------------------------------------------------------------------- #
# glTF binary
# --------------------------------------------------------------------------- #
def _img_bytes(img, jpeg):
    b = io.BytesIO()
    (img.convert("RGB") if jpeg else img).save(b, "JPEG" if jpeg else "PNG", **({"quality": 90} if jpeg else {}))
    return b.getvalue()


def glb_bytes(parts, name="model"):
    """parts: list of dicts {positions, normals, uvs, indices, color=(r,g,b,a), texture=PIL, emissive=PIL|rgb,
    metallic, roughness, alpha(bool), double_sided(bool), jpeg(bool)}"""
    binp, off = [], 0
    G = {"asset": {"version": "2.0", "generator": "morph-deck"}, "buffers": [], "bufferViews": [], "accessors": [],
         "images": [], "textures": [], "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497,
                                                     "wrapT": 33071}],
         "materials": [], "meshes": [], "nodes": [], "scenes": [{"nodes": [0]}], "scene": 0}

    def view(data, target=None):
        nonlocal off
        pad = (-off) % 4
        if pad:
            binp.append(b"\0" * pad)
            off += pad
        v = {"buffer": 0, "byteOffset": off, "byteLength": len(data)}
        if target:
            v["target"] = target
        G["bufferViews"].append(v)
        binp.append(data)
        off += len(data)
        return len(G["bufferViews"]) - 1

    def acc(arr, ctype, typ, target, mm=False):
        a = {"bufferView": view(arr.tobytes(), target), "componentType": ctype, "count": int(arr.shape[0]), "type": typ}
        if mm:
            a["min"] = [float(x) for x in arr.min(0)]
            a["max"] = [float(x) for x in arr.max(0)]
        G["accessors"].append(a)
        return len(G["accessors"]) - 1

    texc = {}

    def tex(img, jpeg):
        if id(img) not in texc:
            G["images"].append({"bufferView": view(_img_bytes(img, jpeg)), "mimeType": "image/jpeg" if jpeg else "image/png"})
            G["textures"].append({"sampler": 0, "source": len(G["images"]) - 1})
            texc[id(img)] = len(G["textures"]) - 1
        return texc[id(img)]

    prims = []
    for p in parts:
        attrs = {"POSITION": acc(np.ascontiguousarray(p["positions"], np.float32), 5126, "VEC3", 34962, True),
                 "NORMAL": acc(np.ascontiguousarray(p["normals"], np.float32), 5126, "VEC3", 34962)}
        if p.get("uvs") is not None:
            attrs["TEXCOORD_0"] = acc(np.ascontiguousarray(p["uvs"], np.float32), 5126, "VEC2", 34962)
        pbr = {"metallicFactor": float(p.get("metallic", 0.0)), "roughnessFactor": float(p.get("roughness", 0.8))}
        if p.get("color") is not None:
            pbr["baseColorFactor"] = [float(c) for c in p["color"]]
        if p.get("texture") is not None:
            pbr["baseColorTexture"] = {"index": tex(p["texture"], p.get("jpeg", False))}
        mat = {"name": p.get("name", f"m{len(G['materials'])}"), "pbrMetallicRoughness": pbr}
        em = p.get("emissive")
        if isinstance(em, Image.Image):
            mat["emissiveTexture"] = {"index": tex(em, p.get("jpeg", False))}
            mat["emissiveFactor"] = [1.0, 1.0, 1.0]
        elif em is not None:
            mat["emissiveFactor"] = [float(c) for c in em]
        if p.get("alpha"):
            mat["alphaMode"] = "BLEND"
        if p.get("double_sided"):
            mat["doubleSided"] = True
        G["materials"].append(mat)
        prims.append({"attributes": attrs, "indices": acc(np.ascontiguousarray(p["indices"], np.uint32), 5125,
                                                           "SCALAR", 34963), "material": len(G["materials"]) - 1})
    G["meshes"].append({"name": name, "primitives": prims})
    G["nodes"].append({"name": name, "mesh": 0})
    binary = b"".join(binp)
    binary += b"\0" * ((-len(binary)) % 4)
    G["buffers"].append({"byteLength": len(binary)})
    js = json.dumps(G, separators=(",", ":")).encode()
    js += b" " * ((-len(js)) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(binary)) + struct.pack("<I4s", len(js), b"JSON") + js
            + struct.pack("<I4s", len(binary), b"BIN\0") + binary)


def _quat_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def load_glb(path):
    """Read a .glb (or .gltf with embedded/adjacent buffers) and flatten it into parts in world space.
    Keeps base colour (factor + texture), metallic/roughness, emissive, alpha mode. Extensions are dropped."""
    path = Path(path)
    data = path.read_bytes()
    if data[:4] == b"glTF":
        jlen = struct.unpack("<I", data[12:16])[0]
        G = json.loads(data[20:20 + jlen])
        off = 20 + jlen
        blen = struct.unpack("<I", data[off:off + 4])[0]
        buffers = [data[off + 8:off + 8 + blen]]
    else:
        G = json.loads(data)
        buffers = []
        for b in G["buffers"]:
            uri = b["uri"]
            if uri.startswith("data:"):
                import base64
                buffers.append(base64.b64decode(uri.split(",", 1)[1]))
            else:
                buffers.append((path.parent / uri).read_bytes())

    def view_bytes(vi):
        v = G["bufferViews"][vi]
        b = buffers[v.get("buffer", 0)]
        return b[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]], v.get("byteStride")

    CT = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8, 5122: np.int16, 5120: np.int8}
    NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

    def accessor(ai):
        a = G["accessors"][ai]
        raw, stride = view_bytes(a["bufferView"])
        dt = np.dtype(CT[a["componentType"]])
        nc = NC[a["type"]]
        start = a.get("byteOffset", 0)
        if stride and stride != dt.itemsize * nc:
            arr = np.stack([np.frombuffer(raw, dt, nc, start + i * stride) for i in range(a["count"])])
        else:
            arr = np.frombuffer(raw, dt, a["count"] * nc, start).reshape(a["count"], nc)
        if a.get("normalized") and dt != np.float32:
            arr = arr.astype(np.float32) / np.iinfo(dt).max
        return arr

    imgs = {}

    def image(ti):
        if ti not in imgs:
            src = G["images"][G["textures"][ti]["source"]]
            if "bufferView" in src:
                raw, _ = view_bytes(src["bufferView"])
                imgs[ti] = Image.open(io.BytesIO(raw))
            else:
                imgs[ti] = Image.open(path.parent / src["uri"])
            imgs[ti].load()
        return imgs[ti]

    parts = []

    def walk(ni, M):
        n = G["nodes"][ni]
        L = np.eye(4)
        if "matrix" in n:
            L = np.array(n["matrix"], float).reshape(4, 4).T
        else:
            T = np.eye(4)
            T[:3, 3] = n.get("translation", [0, 0, 0])
            Rm = np.eye(4)
            Rm[:3, :3] = _quat_mat(n.get("rotation", [0, 0, 0, 1]))
            S = np.diag(list(n.get("scale", [1, 1, 1])) + [1])
            L = T @ Rm @ S
        Mw = M @ L
        if "mesh" in n:
            for pr in G["meshes"][n["mesh"]]["primitives"]:
                if pr.get("mode", 4) != 4:
                    continue
                P = accessor(pr["attributes"]["POSITION"]).astype(np.float64)
                P = (np.c_[P, np.ones(len(P))] @ Mw.T)[:, :3]
                if "NORMAL" in pr["attributes"]:
                    Nn = accessor(pr["attributes"]["NORMAL"]).astype(np.float64) @ np.linalg.inv(Mw[:3, :3])
                    Nn /= np.linalg.norm(Nn, axis=1, keepdims=True) + 1e-12
                else:
                    Nn = np.zeros_like(P)
                uv = accessor(pr["attributes"]["TEXCOORD_0"]) if "TEXCOORD_0" in pr["attributes"] else None
                idx = accessor(pr["indices"]).ravel().astype(np.uint32) if "indices" in pr else np.arange(len(P), dtype=np.uint32)
                if np.linalg.det(Mw[:3, :3]) < 0:
                    idx = idx.reshape(-1, 3)[:, ::-1].ravel()
                part = dict(positions=P.astype(np.float32), normals=Nn.astype(np.float32),
                            uvs=None if uv is None else uv.astype(np.float32), indices=idx)
                m = G["materials"][pr["material"]] if "material" in pr else {}
                pbr = m.get("pbrMetallicRoughness", {})
                part["color"] = pbr.get("baseColorFactor", [1, 1, 1, 1])
                part["metallic"] = pbr.get("metallicFactor", 1.0)
                part["roughness"] = pbr.get("roughnessFactor", 1.0)
                if "baseColorTexture" in pbr and uv is not None:
                    part["texture"] = image(pbr["baseColorTexture"]["index"])
                if "metallicRoughnessTexture" in pbr and uv is not None:
                    # the per-pixel map is dropped: keep its average so the surface reads the same
                    try:
                        mr = np.asarray(image(pbr["metallicRoughnessTexture"]["index"]).convert("RGB"), np.float32) / 255
                        part["roughness"] = float(part["roughness"] * mr[..., 1].mean())
                        part["metallic"] = float(part["metallic"] * mr[..., 2].mean())
                    except Exception:
                        pass
                ef = m.get("emissiveFactor", [0, 0, 0])
                if "emissiveTexture" in m and uv is not None and max(ef) > 0:
                    em = image(m["emissiveTexture"]["index"]).convert("RGB")
                    if max(ef) < 0.999:
                        em = Image.fromarray((np.asarray(em, np.float32) * np.array(ef[:3], np.float32)).astype(np.uint8))
                    part["emissive"] = em
                elif max(ef) > 0:
                    part["emissive"] = ef
                part["alpha"] = m.get("alphaMode") == "BLEND"
                part["double_sided"] = m.get("doubleSided", False)
                parts.append(part)
        for c in n.get("children", []):
            walk(c, Mw)

    scene = G["scenes"][G.get("scene", 0)]
    for ni in scene["nodes"]:
        walk(ni, np.eye(4))
    return parts


# --------------------------------------------------------------------------- #
# camera framing (PowerPoint insert defaults)
# --------------------------------------------------------------------------- #
def rot_matrix(ax, ay, az):
    a, b, c = (math.radians(v) for v in (ax, ay, az))
    Rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    Ry = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    Rz = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


class Model:
    """A 3D asset: parts (meshes+materials), recentred on the origin. Render with .sprite(), place with deck."""

    def __init__(self, parts, name="3D model", renderer=None, shading="lit"):
        allp = np.concatenate([p["positions"] for p in parts])
        mn, mx = allp.min(0), allp.max(0)
        c = (mn + mx) / 2
        self.parts = []
        for p in parts:
            q = dict(p)
            q["positions"] = (p["positions"] - c).astype(np.float32)
            self.parts.append(q)
        self.ext = (mx - mn)
        self.mpu = 1.0 / float(self.ext.max())
        self.radius_m = float(np.linalg.norm(self.ext / 2)) * self.mpu
        self.cam_m = self.radius_m / math.sin(math.radians(FOV_DEG / 2))
        self.name = name
        self._glb = None
        self._renderer = renderer      # optional exact renderer: f(size, rot) -> RGBA
        self.shading = shading
        self._sil = {}
        self._pts = np.concatenate([p["positions"] for p in self.parts])
        if len(self._pts) > 6000:
            self._pts = self._pts[np.random.default_rng(0).choice(len(self._pts), 6000, replace=False)]

    @property
    def glb(self):
        if self._glb is None:
            self._glb = glb_bytes(self.parts, self.name)
        return self._glb

    def __deepcopy__(self, memo):
        return self

    # projected extent of the model in NDC of the square viewport
    def silhouette(self, rot):
        key = tuple(round(v, 2) for v in rot)
        if key not in self._sil:
            Pw = (self._pts * self.mpu) @ rot_matrix(*rot).T
            x = Pw[:, 0] / (self.cam_m - Pw[:, 2]) / _TAN
            y = Pw[:, 1] / (self.cam_m - Pw[:, 2]) / _TAN
            self._sil[key] = (float(x.min()), float(x.max()), float(y.min()), float(y.max()))
        return self._sil[key]

    def frame(self, width_px, rot):
        """Graphic frame (w, h) in px and viewport size S so the visible model is width_px wide, centred."""
        x0, x1, y0, y1 = self.silhouette(rot)
        S = 2 * width_px / (x1 - x0)
        hw, hh = max(-x0, x1), max(-y0, y1)
        return hw * S * 1.02, hh * S * 1.02, S

    def visible_box(self, cx, cy, width_px, rot):
        """Bounding box of what is actually drawn (px)."""
        x0, x1, y0, y1 = self.silhouette(rot)
        S = 2 * width_px / (x1 - x0)
        return (cx + x0 * S / 2, cy - y1 * S / 2, cx + x1 * S / 2, cy - y0 * S / 2)

    def render(self, size, rot):
        """RGBA render of the whole square viewport (what PowerPoint's camera sees)."""
        if self._renderer:
            return self._renderer(size, rot)
        return render_mesh(self, size, rot)


# --------------------------------------------------------------------------- #
# renderers
# --------------------------------------------------------------------------- #
_LIGHT = np.array([-0.45, 0.55, 0.7])
_LIGHT /= np.linalg.norm(_LIGHT)


def render_mesh(model: Model, size, rot, ambient=0.28):
    """Painter's-algorithm rasteriser, flat shaded, texture sampled per triangle. Good enough for previews."""
    S = 3 if size <= 400 else 2
    W = size * S
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    R = rot_matrix(*rot)
    tris = []
    for p in model.parts:
        P = (p["positions"] * model.mpu) @ R.T
        N = p["normals"] @ R.T
        idx = p["indices"].reshape(-1, 3)
        if len(idx) > 40000:
            idx = idx[:: int(math.ceil(len(idx) / 40000))]
        v = P[idx]
        z = model.cam_m - v[..., 2]
        sx = (v[..., 0] / z / _TAN * 0.5 + 0.5) * W
        sy = (0.5 - v[..., 1] / z / _TAN * 0.5) * W
        fn = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
        fn /= np.linalg.norm(fn, axis=1, keepdims=True) + 1e-12
        nrm = N[idx].mean(1)
        nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-12
        cen = v.mean(1)
        view = cen - np.array([0, 0, model.cam_m])
        facing = (fn * view).sum(1) < 0
        keep = facing | bool(p.get("double_sided")) | bool(p.get("alpha"))
        col = np.tile(np.asarray(p.get("color", [1, 1, 1, 1]), np.float32)[:4], (len(idx), 1))
        tex = p.get("texture")
        if tex is not None and p.get("uvs") is not None:
            T = np.asarray(tex.convert("RGBA"), np.float32) / 255
            uv = p["uvs"][idx].mean(1)
            tu = np.clip((uv[:, 0] % 1) * (T.shape[1] - 1), 0, T.shape[1] - 1).astype(int)
            tv = np.clip(np.clip(uv[:, 1], 0, 1) * (T.shape[0] - 1), 0, T.shape[0] - 1).astype(int)
            col = col * T[tv, tu]
        lam = np.clip(nrm @ _LIGHT, 0, 1)
        hv = _LIGHT + np.array([0, 0, 1.0])
        hv /= np.linalg.norm(hv)
        spec = np.clip(nrm @ hv, 0, 1) ** 60 * (1 - float(p.get("roughness", 0.8))) * 0.6
        em = p.get("emissive")
        if isinstance(em, Image.Image) and p.get("uvs") is not None:
            E = np.asarray(em.convert("RGB"), np.float32) / 255
            uv = p["uvs"][idx].mean(1)
            eu = np.clip((uv[:, 0] % 1) * (E.shape[1] - 1), 0, E.shape[1] - 1).astype(int)
            ev = np.clip(np.clip(uv[:, 1], 0, 1) * (E.shape[0] - 1), 0, E.shape[0] - 1).astype(int)
            emc = E[ev, eu]
        elif em is not None:
            emc = np.tile(np.asarray(em, np.float32)[:3], (len(idx), 1))
        else:
            emc = 0
        rgb = np.clip(col[:, :3] * (ambient + (1 - ambient) * lam[:, None]) + spec[:, None] + emc, 0, 1)
        if p.get("planar") and tex is not None and keep.any():
            # crisp texture on a flat face: homography of the whole image + mask from its triangles
            uvs = p["uvs"]
            Pp = (p["positions"] * model.mpu) @ R.T
            zc = model.cam_m - Pp[:, 2]
            qx = (Pp[:, 0] / zc / _TAN * 0.5 + 0.5) * W
            qy = (0.5 - Pp[:, 1] / zc / _TAN * 0.5) * W
            corners = []
            for cu, cv in ((0, 0), (1, 0), (1, 1), (0, 1)):
                j = int(np.argmin((uvs[:, 0] - cu) ** 2 + (uvs[:, 1] - cv) ** 2))
                corners.append((qx[j], qy[j]))
            mask = Image.new("L", (W, W), 0)
            md = ImageDraw.Draw(mask)
            for k in np.nonzero(keep)[0]:
                md.polygon([(sx[k, j], sy[k, j]) for j in range(3)], fill=255)
            src = tex.convert("RGB")
            tw, th = src.size
            A_, B_ = [], []
            for (X_, Y_), (x_, y_) in zip(corners, [(0, 0), (tw, 0), (tw, th), (0, th)]):
                A_.append([X_, Y_, 1, 0, 0, 0, -x_ * X_, -x_ * Y_])
                A_.append([0, 0, 0, X_, Y_, 1, -y_ * X_, -y_ * Y_])
                B_ += [x_, y_]
            try:
                coef = np.linalg.solve(np.array(A_, float), np.array(B_, float))
                warped = src.transform((W, W), Image.PERSPECTIVE, tuple(coef), Image.BICUBIC)
                warped.putalpha(mask)
                tris.append((float(z.mean()) - float(p.get("bias", 0.0)), "img", warped))
            except np.linalg.LinAlgError:
                pass
            continue
        for k in np.nonzero(keep)[0]:
            tris.append((float(z[k].mean()) - float(p.get("bias", 0.0)), [(sx[k, j], sy[k, j]) for j in range(3)],
                         tuple(int(c * 255) for c in rgb[k]) + (int(col[k, 3] * 255),)))
    tris.sort(key=lambda t: -t[0])
    for _, pts, c in tris:
        if isinstance(pts, str):
            img.alpha_composite(c)
            dr = ImageDraw.Draw(img)
        else:
            dr.polygon(pts, fill=c)
    return img.resize((size, size), Image.LANCZOS)


def sphere_renderer(tex, emissive=False, rings=None, r_in=1.24, r_out=2.3, ambient=0.2, mpu=None):
    """Exact ray-cast renderer for (ringed) planets: smooth edges, correct texture mapping."""
    T = np.asarray(tex.convert("RGB"), np.float32) / 255
    RT = None if rings is None else np.asarray(rings.convert("RGBA"), np.float32) / 255

    def render(size, rot, model):
        R = rot_matrix(*rot)
        Rinv = R.T
        S = 2 if size <= 400 else 1
        n = size * S
        ys, xs = np.mgrid[0:n, 0:n].astype(np.float32)
        D = np.stack([((xs + 0.5) / n * 2 - 1) * _TAN, (1 - (ys + 0.5) / n * 2) * _TAN, -np.ones_like(xs)], -1)
        D /= np.linalg.norm(D, axis=-1, keepdims=True)
        O = np.array([0, 0, model.cam_m], np.float32)
        rs = model.mpu
        b = D @ O
        disc = b * b - (O @ O - rs * rs)
        hit = disc > 0
        t_s = np.where(hit, -b - np.sqrt(np.maximum(disc, 0)), np.inf)
        Pw = O + D * np.where(hit, t_s, 0)[..., None]
        Nw = np.where(hit[..., None], Pw / rs, 0)
        Nm = Nw @ Rinv.T
        lat = np.arcsin(np.clip(Nm[..., 1], -1, 1))
        lon = np.arctan2(Nm[..., 0], Nm[..., 2])
        th, tw = T.shape[:2]
        col = T[np.clip(((0.5 - lat / math.pi) * (th - 1)).astype(int), 0, th - 1),
                np.clip((((lon / (2 * math.pi) + 0.5) % 1) * (tw - 1)).astype(int), 0, tw - 1)]
        if emissive:
            col = col * (0.85 + 0.15 * np.clip(Nw[..., 2], 0, 1))[..., None]
        else:
            col = col * (ambient + (1 - ambient) * np.clip(Nw @ _LIGHT, 0, 1))[..., None]
        rgba = np.zeros((n, n, 4), np.float32)
        rgba[..., :3] = col
        rgba[..., 3] = hit
        if RT is not None:
            nn = R @ np.array([0, 1.0, 0])
            den = D @ nn
            ok = np.abs(den) > 1e-6
            t_r = np.where(ok, -(O @ nn) / np.where(ok, den, 1), 1e9)
            Pm = (O + D * t_r[..., None]) @ Rinv.T / rs
            r = np.sqrt(Pm[..., 0] ** 2 + Pm[..., 2] ** 2)
            on = (t_r > 0) & (r >= r_in) & (r <= r_out)
            ui = np.clip(((r - r_in) / (r_out - r_in) * (RT.shape[1] - 1)).astype(int), 0, RT.shape[1] - 1)
            rc = RT[RT.shape[0] // 2, ui]
            vis = on & ((t_r < t_s) | ~hit)
            a = np.where(vis, rc[..., 3], 0)[..., None]
            lit = ambient + (1 - ambient) * abs(float(nn @ _LIGHT))
            rgba[..., :3] = rgba[..., :3] * (1 - a) + rc[..., :3] * lit * a
            rgba[..., 3] = np.maximum(rgba[..., 3], a[..., 0])
        img = Image.fromarray((np.clip(rgba, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")
        return img.resize((size, size), Image.LANCZOS)

    return render


# --------------------------------------------------------------------------- #
# ready-made assets
# --------------------------------------------------------------------------- #
def planet(style="saturn", rings=None, seed=5, name=None):
    """Procedural planet. style: saturn|jupiter|titan|mars|neptune|venus|moon|ice|earth|sun.
    rings=True adds a Saturn-like ring system (default for 'saturn')."""
    tex = tex_earth(seed=seed) if style == "earth" else tex_sun(seed=seed) if style == "sun" else tex_planet(style, seed=seed)
    emissive = style == "sun"
    if rings is None:
        rings = style == "saturn"
    body = sphere(64, 128)
    body.update(texture=tex, jpeg=True, roughness=0.92)
    if emissive:
        body.update(emissive=tex, color=[0.55, 0.55, 0.55, 1])
    parts = [body]
    rt = None
    if rings:
        rt = tex_rings()
        rp = ring()
        rp.update(texture=rt, alpha=True, roughness=0.9, name="rings")
        parts.append(rp)
    m = Model(parts, name or f"3D model of {style}")
    rend = sphere_renderer(tex, emissive=emissive, rings=rt)
    m._renderer = lambda size, rot, _m=m: rend(size, rot, _m)
    return m


def orb(color="#2F48FF", metallic=0.0, roughness=0.25, name="3D orb"):
    """Glossy sphere in one colour: abstract hero, bubble, pearl."""
    s = sphere(64, 128)
    c = _hex(color)
    s.update(color=[float(c[0]), float(c[1]), float(c[2]), 1], metallic=metallic, roughness=roughness)
    return Model([s], name)


def ring_torus(color="#F2F2F2", metallic=0.6, roughness=0.3, R=1.0, r=0.28, name="3D ring"):
    t = torus(R, r)
    c = _hex(color)
    t.update(color=[float(c[0]), float(c[1]), float(c[2]), 1], metallic=metallic, roughness=roughness)
    return Model([t], name)


def phone(screen=None, body="#16171B", frame="#3A3B40", name="3D phone"):
    """Modern phone slab (19.5:9). screen: PIL image or path shown on the display (emissive)."""
    w, h, d, r = 0.72, 1.5, 0.075, 0.11
    front, back, side = rounded_box(w, h, d, r, 10)
    sw, sh = w * 0.94, h * 0.965
    sf = grid_face(sw, sh, r * 0.86, 36, 76, d / 2 + 0.0015)
    if screen is None:
        g = np.linspace(0, 1, 512)[:, None] * np.ones((1, 256))
        scr = Image.fromarray((np.dstack([0.18 + 0.2 * g, 0.22 + 0.3 * g, 0.9 - 0.3 * g]) * 255).astype(np.uint8))
    else:
        scr = screen if isinstance(screen, Image.Image) else Image.open(screen)
        scr = scr.convert("RGB")
    cb, cf = _hex(body), _hex(frame)
    front.update(color=[*cb, 1], roughness=0.35, metallic=0.2)
    back.update(color=[*cb, 1], roughness=0.3, metallic=0.4)
    side.update(color=[*cf, 1], roughness=0.25, metallic=0.9)
    scr_part = dict(sf[0] if isinstance(sf, tuple) else sf)
    scr_part.update(texture=scr, emissive=scr, color=[0.15, 0.15, 0.15, 1], roughness=0.15, jpeg=True, name="screen",
                    bias=10.0, planar=True)
    lens = sphere(16, 32, 0.045)
    lens["positions"] = lens["positions"] * np.array([1, 1, 0.3], np.float32) + np.array([-w / 2 + 0.11, h / 2 - 0.11, -d / 2 - 0.004], np.float32)
    lens.update(color=[0.05, 0.05, 0.06, 1], metallic=0.8, roughness=0.15)
    return Model([front, back, side, scr_part, lens], name)


def can(label=None, color="#E8E8EC", name="3D can"):
    """Drinks can (330 ml slim proportions). label: PIL image wrapped around the body."""
    prof = [(0.0, 0.0), (0.26, 0.0), (0.30, 0.03), (0.31, 0.08), (0.31, 1.05), (0.29, 1.12), (0.245, 1.17),
            (0.24, 1.19), (0.0, 1.19)]
    body, caps = lathe(prof, 96, cap_top=False, cap_bottom=False)
    if label is None:
        g = np.linspace(0, 1, 256)[None, :] * np.ones((256, 1))
        label = Image.fromarray((np.dstack([0.9 * np.ones_like(g), 0.2 + 0.3 * g, 0.15 + 0 * g]) * 255).astype(np.uint8))
    elif not isinstance(label, Image.Image):
        label = Image.open(label)
    body.update(texture=label.convert("RGB"), jpeg=True, metallic=0.6, roughness=0.3)
    lid_prof = [(0.0, 1.17), (0.24, 1.17), (0.245, 1.19)]
    lid, _ = lathe(lid_prof, 96, False, False)
    c = _hex(color)
    lid.update(color=[*c, 1], metallic=0.9, roughness=0.25)
    return Model([body, lid], name)


def bottle(color="#1E5B3A", liquid=None, name="3D bottle"):
    """Glass-look bottle (dark tinted)."""
    prof = [(0.0, 0.0), (0.27, 0.0), (0.29, 0.03), (0.3, 0.1), (0.3, 0.78), (0.27, 0.9), (0.15, 1.05),
            (0.1, 1.16), (0.1, 1.36), (0.11, 1.38), (0.11, 1.42), (0.0, 1.42)]
    body, _ = lathe(prof, 96, False, False)
    c = _hex(color)
    body.update(color=[*c, 1], metallic=0.1, roughness=0.08)
    return Model([body], name)


def from_file(path, name=None):
    """Use any .glb/.gltf (CC0 models from Khronos, Poly Pizza, your CAD export...)."""
    return Model(load_glb(path), name or Path(path).stem)


# --------------------------------------------------------------------------- #
# PowerPoint XML
# --------------------------------------------------------------------------- #
LIGHT_RIG = (
    '<am3d:ambientLight><am3d:clr><a:scrgbClr r="50000" g="50000" b="50000"/></am3d:clr>'
    '<am3d:illuminance n="500000" d="1000000"/></am3d:ambientLight>'
    '<am3d:ptLight rad="0"><am3d:clr><a:scrgbClr r="100000" g="75000" b="50000"/></am3d:clr>'
    '<am3d:intensity n="9765625" d="1000000"/><am3d:pos x="21959998" y="70920001" z="16344003"/></am3d:ptLight>'
    '<am3d:ptLight rad="0"><am3d:clr><a:scrgbClr r="40000" g="60000" b="95000"/></am3d:clr>'
    '<am3d:intensity n="12250000" d="1000000"/><am3d:pos x="-37964106" y="51130435" z="57631972"/></am3d:ptLight>'
    '<am3d:ptLight rad="0"><am3d:clr><a:scrgbClr r="86837" g="72700" b="100000"/></am3d:clr>'
    '<am3d:intensity n="3125000" d="1000000"/><am3d:pos x="-37739122" y="58056624" z="-34769649"/></am3d:ptLight>')


def creation_guid(key):
    return "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, "morph-deck/" + key)).upper() + "}"


def model_xml(sid, key, model: Model, x, y, w, h, S, rot, glb_rid, img_rid, emu):
    from .ooxml import NS
    ext = ('<a:extLst><a:ext uri="{FF2B5EF4-FFF2-40B4-BE49-F238E27FC236}">'
           f'<a16:creationId xmlns:a16="{NS["a16"]}" id="{creation_guid(key)}"/></a:ext></a:extLst>')
    X, Y, CX, CY = (emu(v) for v in (x, y, w, h))
    mpu_n = int(round(model.mpu * 1_000_000))
    ax, ay, az = (int(round((v % 360) * 60000)) % 21600000 for v in rot)
    descr = model.name.replace('"', "'")
    return (
        f'<mc:AlternateContent xmlns:mc="{NS["mc"]}" xmlns:a="{NS["a"]}" xmlns:p="{NS["p"]}" xmlns:r="{NS["r"]}">'
        f'<mc:Choice xmlns:am3d="{NS_AM3D}" Requires="am3d">'
        f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{sid}" name="!!{key}" descr="{descr}">{ext}</p:cNvPr>'
        f'<p:cNvGraphicFramePr><a:graphicFrameLocks/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
        f'<p:xfrm><a:off x="{X}" y="{Y}"/><a:ext cx="{CX}" cy="{CY}"/></p:xfrm>'
        f'<a:graphic><a:graphicData uri="{NS_AM3D}"><am3d:model3d r:embed="{glb_rid}">'
        f'<am3d:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{CX}" cy="{CY}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></am3d:spPr>'
        f'<am3d:camera><am3d:pos x="0" y="0" z="{int(round(model.cam_m * EMU_PER_M))}"/>'
        f'<am3d:up dx="0" dy="36000000" dz="0"/><am3d:lookAt x="0" y="0" z="0"/>'
        f'<am3d:perspective fov="2700000"/></am3d:camera>'
        f'<am3d:trans><am3d:meterPerModelUnit n="{mpu_n}" d="1000000"/><am3d:preTrans dx="0" dy="0" dz="0"/>'
        f'<am3d:scale><am3d:sx n="1000000" d="1000000"/><am3d:sy n="1000000" d="1000000"/>'
        f'<am3d:sz n="1000000" d="1000000"/></am3d:scale>'
        f'<am3d:rot ax="{ax}" ay="{ay}" az="{az}"/><am3d:postTrans dx="0" dy="0" dz="0"/></am3d:trans>'
        f'<am3d:raster rName="Office3DRenderer" rVer="16.0.8326"><am3d:blip r:embed="{img_rid}"/></am3d:raster>'
        f'<am3d:objViewport viewportSz="{emu(S)}"/>{LIGHT_RIG}'
        f'</am3d:model3d></a:graphicData></a:graphic></p:graphicFrame></mc:Choice>'
        f'<mc:Fallback><p:pic><p:nvPicPr><p:cNvPr id="{sid}" name="!!{key}" descr="{descr}">{ext}</p:cNvPr>'
        f'<p:cNvPicPr><a:picLocks noGrp="1" noRot="1" noChangeAspect="1" noMove="1" noResize="1" '
        f'noEditPoints="1" noAdjustHandles="1" noChangeArrowheads="1" noChangeShapeType="1" noCrop="1"/>'
        f'</p:cNvPicPr><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="{img_rid}"/><a:stretch><a:fillRect/>'
        f'</a:stretch></p:blipFill><p:spPr><a:xfrm><a:off x="{X}" y="{Y}"/><a:ext cx="{CX}" cy="{CY}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic></mc:Fallback></mc:AlternateContent>')
