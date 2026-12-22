"""
Midtown Strike - the "New" soldier's body, fitted from the owner-supplied Tripo scan onto the 25-bone A-pose rig.

  1. SOLDIER_TRIS=22000 SOLDIER_CACHE=<dir> blender -b --python tools/blender/build_soldier_glb.py -- --bakeonly
  2. SOLDIER_CACHE=<dir> blender -b --python tools/blender/build_soldier_scan.py -- <out dir>
  3. node tools/build_soldier2_glb.mjs --body <out dir>     (adds the gloves, the 23 clips and packs the GLB)

Writes body_lod0.json, body_lod1.json (positions, normals, uv, 4 joints + weights) and col / nrm / orm .rgb (raw 8-bit).
The scan's colour map is a patchwork, so only its fine detail is kept: every texel gets its material (camo cloth,
coyote nylon, rubber mask, suede boots) from where it sits on the body, and the camo itself is 3D noise, so no UV seams.
"""
import bpy
import json
import math
import os
import subprocess
import sys
import numpy as np

CACHE = os.environ['SOLDIER_CACHE']
OUT = sys.argv[sys.argv.index('--') + 1]
LOD1_RATIO = 0.27
TEX = 2048
BODY_V = 0.9            # the scan's maps fill the top 90 % of the atlas; the gloves get the strip below
SCAN = 1.865            # scan units -> metres at 1.83 m tall
os.makedirs(OUT, exist_ok=True)

# rig rest joints, game space (x right, y up, -z forward): keep in step with BONES in build_soldier2_glb.mjs
BONES = ['hips', 'spine', 'chest', 'neck', 'head', 'clavicleL', 'upperArmL', 'forearmL', 'handL', 'thumbL', 'fingersL',
         'clavicleR', 'upperArmR', 'forearmR', 'handR', 'thumbR', 'fingersR', 'thighL', 'shinL', 'footL', 'toeL',
         'thighR', 'shinR', 'footR', 'toeR']
BI = {n: i for i, n in enumerate(BONES)}
REST = dict(hips=(0, .96, 0), spine=(0, 1.07, 0), chest=(0, 1.27, 0), neck=(0, 1.52, 0), head=(0, 1.61, 0),
            upperArm=(.205, 1.475, 0), forearm=(.434, 1.315, .015), hand=(.647, 1.166, 0),
            thigh=(.102, .935, 0), shin=(.108, .505, -.005), foot=(.112, .085, .01), toe=(.112, .028, -.125))
# matching joints on the scan (x forward, y left, z up), left side
SJ = {k: np.array(v, float) for k, v in dict(
    hips=(.02, 0, -.04), spine=(.02, 0, .02), chest=(.02, 0, .14), neck=(.02, 0, .262), head=(.035, 0, .30), headtop=(.05, 0, .49),
    shoulder=(.01, .175, .245), elbow=(.02, .235, .085), wrist=(.09, .24, 0), tip=(.11, .24, -.09),
    hip=(.02, .075, -.04), knee=(.075, .15, -.2), ankle=(.01, .19, -.43), toe=(.13, .20, -.47)).items()}
M = np.array([[0, -1, 0], [0, 0, 1], [-1, 0, 0]], float)      # scan -> game axes


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------------------------------------ skinning
def chain(P, joints, wins):
    cum = np.concatenate([[0], np.cumsum([np.linalg.norm(b - a) for a, b in zip(joints[:-1], joints[1:])])])
    D = np.full(len(P), 1e9)
    S = np.zeros(len(P))
    for i, (a, b) in enumerate(zip(joints[:-1], joints[1:])):
        L = np.linalg.norm(b - a)
        u = (b - a) / L
        t = np.clip((P - a) @ u, 0, L)
        d = np.linalg.norm(P - (a + np.outer(t, u)), axis=1)
        m = d < D
        D[m], S[m] = d[m], cum[i] + t[m]
    w0 = 1 - ss(cum[1] - wins[0], cum[1] + wins[0], S)
    w2 = ss(cum[2] - wins[1], cum[2] + wins[1], S)
    return w0, np.clip(1 - w0 - w2, 0, 1), w2, D


def weights(V, edges):
    x, y, z = V.T
    ay = np.abs(y)
    n = len(V)
    W = np.zeros((n, 25))
    pack = (1 - ss(-.07, -.03, x)) * ss(.02, .06, z)          # the backpack rides with the chest
    ze = z + .13 * pack
    wh, wc = 1 - ss(-.03, .05, ze), ss(.05, .15, ze)
    thr = np.interp(x, [0, .10], [.325, .272])
    head = ss(thr - .012, thr + .016, z) * (1 - ss(.12, .16, ay)) * ss(-.02, .012, x)
    neck = ss(.235, .27, z) * (1 - ss(.055, .095, ay)) * (1 - pack) * (1 - head)
    up = np.zeros((n, 25))
    up[:, BI['hips']], up[:, BI['chest']] = wh, wc
    up[:, BI['spine']] = np.clip(1 - wh - wc, 0, 1)
    up *= (1 - head - neck)[:, None]
    up[:, BI['head']] += head
    up[:, BI['neck']] += neck
    leg = np.zeros((n, 25))
    left = ss(-.02, .02, y)
    for side, sg, sw in (('L', 1, left), ('R', -1, 1 - left)):
        P = np.stack([x, sg * y, z], 1)
        a, b, c, _ = chain(P, [SJ['hip'], SJ['knee'], SJ['ankle'], SJ['toe']], (.04, .022))
        toe = c * ss(.075, .11, x)
        for bone, w in (('thigh', a), ('shin', b), ('foot', c - toe), ('toe', toe)):
            leg[:, BI[bone + side]] = w * sw
    lz = (1 - ss(-.10, -.015, z))[:, None]
    body = (1 - lz) * up + lz * leg
    out = body.copy()
    yb = np.interp(z, [-.1, 0, .05, .2, .3], [.2, .2, .175, .15, .11])
    raw = ss(yb - .012, yb + .03, ay) * ss(-.17, -.13, z) * (1 - ss(.30, .32, z))
    raw *= 1 - (1 - ss(-.07, -.03, x)) * ss(.24, .28, z)
    for side, sg in (('L', 1), ('R', -1)):
        P = np.stack([x, sg * y, z], 1)
        a, b, c, D = chain(P, [SJ['shoulder'], SJ['elbow'], SJ['wrist'], SJ['tip']], (.035, .016))
        low = 1 - ss(.02, .06, z)
        near = (1 - ss(.045, .075, D)) * ss(-.17, -.13, z)
        am = ((1 - low) * raw + low * near) * ss(-.01, .015, sg * y)
        sock = 1 - ss(.02, .10, np.linalg.norm(P - SJ['shoulder'], axis=1))
        arm = np.zeros((n, 25))
        arm[:, BI['upperArm' + side]] = a * (1 - .55 * sock)
        arm[:, BI['clavicle' + side]] = a * .35 * sock
        arm[:, BI['chest']] = a * .20 * sock
        arm[:, BI['forearm' + side]] = b
        arm[:, BI['hand' + side]] = c
        out += am[:, None] * (arm - body)
    # a few rounds of neighbour averaging: the scan's pouches and folds otherwise tear at the joint windows
    a, b = edges.T
    deg = np.bincount(np.r_[a, b], minlength=n)[:, None] + 1e-9
    for _ in range(4):
        nb = np.zeros_like(out)
        np.add.at(nb, a, out[b])
        np.add.at(nb, b, out[a])
        out = .5 * out + .5 * nb / deg
    idx = np.argsort(-out, 1)[:, :4]
    w = np.take_along_axis(out, idx, 1)
    w[w < .02] = 0
    return idx, w / w.sum(1, keepdims=True)


# ------------------------------------------------------------------------------------------------ retarget
def align(a, b):
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v, c = np.cross(a, b), a @ b
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


TORSO = np.diag([1.16, 1.0, 1.42])      # metres per scan unit: across, (fitted), deep
LIMB = dict(upperArm=1.34, forearm=1.22, hand=1.3, thigh=1.40, shin=1.42, foot=1.52, toe=1.52)


def bone_maps():
    out = []
    for name in BONES:
        side = name[-1] if name[-1] in 'LR' else ''
        base = name[:-1] if side else name
        sg = -1 if side == 'L' else 1            # game x of the left side is negative
        T = lambda k: np.array(REST[k]) * [sg if side else 1, 1, 1]
        G = lambda k: M @ (SJ[k] * [1, (1 if side == 'L' else -1) if side else 1, 1])
        nxt = dict(hips='spine', spine='chest', chest='neck')
        limb = dict(upperArm=('shoulder', 'elbow', 'forearm'), forearm=('elbow', 'wrist', 'hand'), hand=('wrist', 'tip', None),
                    thigh=('hip', 'knee', 'shin'), shin=('knee', 'ankle', 'foot'))
        if base in nxt:
            k = (T(nxt[base])[1] - T(base)[1]) / (G(nxt[base])[1] - G(base)[1])
            A, t, j = TORSO * [[1], [k], [1]], T(base), G(base)
        elif base == 'clavicle':
            A, t, j = out[BI['chest']]
        elif base in ('neck', 'head'):
            A, t, j = np.diag([1.40, 1.32, 1.40]), T(base), G(base)
            if base == 'head':
                t = t + [0, -.03, 0]
        elif base in limb:
            a, b, c = limb[base]
            d = G(b) - G(a)
            e = d / np.linalg.norm(d)
            dt = T(c) - T(base) if c else T('hand') - T('forearm')
            k = np.linalg.norm(dt) / np.linalg.norm(d) if c else LIMB[base]
            E = np.outer(e, e)
            A, t, j = align(d, dt) @ (LIMB[base] * (np.eye(3) - E) + k * E), T(base), G(a)
        elif base in ('foot', 'toe'):
            f = G('toe') - G('ankle')
            yaw = math.atan2(f[0], -f[2])        # turn the toes straight ahead
            c, s = math.cos(yaw), math.sin(yaw)
            A, t, j = LIMB[base] * np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]), T('foot'), G('ankle')
        else:                                     # thumbs, fingers: unused, the gloves are procedural
            A, t, j = np.eye(3), T('hand'), G('wrist')
        out.append((A, t, j))
    return out


MAPS = bone_maps()


def trim_sleeves(P):
    """Folds everything past the wrist onto one plane; returns the mask of those vertices (the scan's mitts)."""
    out, past = P.copy(), np.zeros(len(P), bool)
    for sg in (-1, 1):
        f, h = (np.array(REST[k]) * [sg, 1, 1] for k in ('forearm', 'hand'))
        e = (h - f) / np.linalg.norm(h - f)
        t = (P - f) @ e - np.linalg.norm(h - f) + CUFF
        m = (t > 0) & (sg * P[:, 0] > .45)
        flat = P[m] - np.outer(t[m], e)
        axis = f + np.outer((flat - f) @ e, e)
        r = np.linalg.norm(flat - axis, axis=1, keepdims=True)
        out[m] = axis + (flat - axis) * np.minimum(1, CUFF_R / np.maximum(r, 1e-6))
        past |= m
    return out, past


CUFF, CUFF_R = .035, .043        # the sleeve ends this far before the wrist joint, at most this wide


def retarget(V, idx, w):
    g = V @ M.T
    out = np.zeros_like(g)
    for b, (A, t, j) in enumerate(MAPS):
        wb = (w * (idx == b)).sum(1)
        m = wb > 0
        out[m] += wb[m, None] * (t + (g[m] - j) @ A.T)
    return out


# ------------------------------------------------------------------------------------------------ mesh out
def loops_of(me):
    me.calc_loop_triangles()
    tl = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get('loops', tl)
    lv = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get('vertex_index', lv)
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers[0].uv.foreach_get('vector', uv)
    return tl, lv, uv.reshape(-1, 2)


def export(me, name):
    n = len(me.vertices)
    V = np.empty(n * 3)
    me.vertices.foreach_get('co', V)
    V = V.reshape(-1, 3)
    E = np.empty(len(me.edges) * 2, np.int32)
    me.edges.foreach_get('vertices', E)
    idx, w = weights(V, E.reshape(-1, 2))
    P, past = trim_sleeves(retarget(V, idx, w))
    P[:, 1] -= P[:, 1].min()
    me.vertices.foreach_set('co', np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1).astype(np.float32).ravel())
    me.update()
    tl, lv, uv = loops_of(me)
    cn = np.empty(len(me.loops) * 3, np.float32)
    me.corner_normals.foreach_get('vector', cn)
    cn = cn.reshape(-1, 3)
    tri = tl.reshape(-1, 3)
    tri = tri[~past[lv[tri]].all(1)]           # the procedural gloves replace the scan's mitts
    used = tri.ravel()
    key = np.c_[lv[used], np.round(cn[used] * 60).astype(int), np.round(uv[used] * 8192).astype(int)]
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    c = used[first]
    v = lv[c]
    N = np.stack([cn[c, 0], cn[c, 2], -cn[c, 1]], 1)
    data = dict(pos=P[v].round(5).ravel().tolist(), nor=N.round(4).ravel().tolist(),
                uv=np.stack([uv[c, 0], (1 - uv[c, 1]) * BODY_V], 1).round(5).ravel().tolist(),
                joints=idx[v].ravel().tolist(), weights=w[v].round(4).ravel().tolist(), idx=inv.ravel().tolist())
    json.dump(data, open(os.path.join(OUT, name + '.json'), 'w'))
    print(f'{name}: {len(c)} verts {len(tri)} tris, size {np.ptp(P, 0).round(3)}, top {P[:, 1].max():.3f}')


# ------------------------------------------------------------------------------------------------ textures
def position_map(me):
    """scan-space position of every texel, spread past the island borders"""
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', V)
    V = V.reshape(-1, 3)
    tl, lv, uv = loops_of(me)
    pos = np.zeros((TEX, TEX, 3), np.float32)
    hit = np.zeros((TEX, TEX), bool)
    for t in tl.reshape(-1, 3):
        q, p = uv[t] * TEX - .5, V[lv[t]]
        x0, y0 = np.maximum(np.floor(q.min(0)).astype(int) - 1, 0)
        x1, y1 = np.minimum(np.ceil(q.max(0)).astype(int) + 2, TEX)
        X, Y = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1))
        d = (q[1, 0] - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[2, 0] - q[0, 0]) * (q[1, 1] - q[0, 1])
        if abs(d) < 1e-9:
            continue
        b = ((X - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[2, 0] - q[0, 0]) * (Y - q[0, 1])) / d
        c = ((q[1, 0] - q[0, 0]) * (Y - q[0, 1]) - (X - q[0, 0]) * (q[1, 1] - q[0, 1])) / d
        m = (b > -.08) & (c > -.08) & (b + c < 1.08)
        pos[Y[m], X[m]] = p[0] + b[m, None] * (p[1] - p[0]) + c[m, None] * (p[2] - p[0])
        hit[Y[m], X[m]] = True
    for _ in range(12):
        for ax, sh in ((0, 1), (0, -1), (1, 1), (1, -1)):
            h2 = np.roll(hit, sh, ax)
            m = h2 & ~hit
            pos[m] = np.roll(pos, sh, ax)[m]
            hit |= h2
    return pos


def blur(a, r):
    for ax in (0, 1):
        for _ in range(2):
            c = np.cumsum(np.concatenate([np.take(a, range(-r - 1, 0), ax), a, np.take(a, range(r), ax)], ax), ax)
            n = a.shape[ax]
            a = (np.take(c, range(2 * r + 1, 2 * r + 1 + n), ax) - np.take(c, range(n), ax)) / (2 * r + 1)
    return a


_rs = np.random.RandomState(7)
_LAT = _rs.rand(32, 32, 32).astype(np.float32)


def noise(p):
    i = np.floor(p).astype(int)
    f = (p - i).astype(np.float32)
    f = f * f * (3 - 2 * f)
    out = 0
    for c in range(8):
        o = np.array([c & 1, c >> 1 & 1, c >> 2 & 1])
        q = (i + o) & 31
        out = out + _LAT[q[..., 0], q[..., 1], q[..., 2]] * np.prod(np.where(o, f, 1 - f), -1)
    return out


def lin(r, g, b):
    c = np.array([r, g, b]) / 255
    return np.where(c < .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4).astype(np.float32)


def camo(p):
    """broken-up blotches stretched sideways, like a transitional woodland print"""
    q = p * [1, 1, 1.7]
    big = .65 * noise(q * 13 + 3.1) + .35 * noise(q * 31 + 9.7)
    mid = .6 * noise(q * 21 + 17.3) + .4 * noise(q * 55 + 1.9)
    sml = .5 * noise(q * 34 + 23.9) + .5 * noise(q * 80 + 5.3)
    out = np.broadcast_to(lin(140, 126, 94), p.shape).copy()
    for v, lo, hi, c in ((big, .50, .53, lin(96, 100, 68)), (mid, .57, .59, lin(104, 84, 60)), (sml, .635, .65, lin(54, 51, 40)),
                         (1 - sml, .68, .69, lin(164, 150, 118))):
        out += ss(lo, hi, v)[..., None] * (c - out)
    return out


def paint(pos, maps):
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    ay = np.abs(y)
    up2 = lambda a: np.repeat(np.repeat(a, 2, 0), 2, 1)
    ao = up2(maps['ao'][..., 0])
    lum = maps['col'] @ np.array([.3, .59, .11], np.float32) + .004
    detail = np.clip(lum / blur(lum, 20), .35, 2.4) ** .55
    grime = noise(pos * 9 + 40)
    cloth = camo(pos)
    col, rough = cloth.copy(), np.full(x.shape, .88, np.float32)

    def layer(mask, c, r):
        nonlocal col, rough
        m = np.clip(mask, 0, 1)[..., None]
        col = col + m * (c - col)
        rough = rough + m[..., 0] * (r - rough)

    coyote, coyote_d = lin(126, 106, 76), lin(98, 82, 60)
    arms = ss(.150, .165, ay) * (1 - ss(.30, .31, z))
    vest = ss(-.055, -.045, z) * (1 - ss(.262, .272, z)) * (1 - arms)
    layer(vest, coyote, .82)
    layer(ss(-.055, -.045, z) * (1 - ss(.02, .03, z)) * (1 - ss(.19, .2, ay)), coyote_d, .80)            # belt line
    layer(ss(.055, .065, -x) * ss(.0, .02, z) * (1 - ss(.185, .2, ay)), lin(112, 98, 70), .85)              # backpack
    layer(1 - ss(-.392, -.384, z), lin(108, 86, 60), .80)                                                   # boots
    layer(1 - ss(-.478, -.473, z), lin(34, 32, 30), .92)                                                    # soles
    thr = np.interp(x, [0, .10], [.315, .272])
    head = ss(thr - .004, thr + .004, z) * (1 - ss(.10, .11, ay)) * ss(-.03, -.02, x)
    layer(head, cloth * .92, .84)
    layer(head * (1 - ss(.392, .397, z)) * ss(.045, .055, x), lin(40, 41, 42), .52)                          # gas mask
    layer(head * (1 - ss(.392, .397, z)) * (1 - ss(.045, .055, x)), lin(58, 54, 44), .66)                    # ear cups, straps
    lens = 1 - ss(.0165, .0185, np.hypot(ay - .031, (z - .368) * .95))
    layer(head * lens * ss(.075, .082, x), lin(20, 24, 28), .10)
    shade = detail * (.55 + .45 * np.clip(ao * 1.35, 0, 1)) * (.88 + .24 * grime)
    dust = (1 - ss(-.47, -.30, z)) * (.25 + .5 * noise(pos * 24))
    col = col * shade[..., None]
    col += (dust * .45)[..., None] * (lin(132, 120, 98) * .8 - col)
    rough = np.clip(rough + (detail - 1) * .06, .08, .97)
    return np.clip(col, 0, 1), np.stack([np.clip(.25 + ao * 1.0, 0, 1), rough, np.zeros_like(rough)], -1)


def save_maps(col, nrm, orm):
    srgb = np.where(col <= .0031308, col * 12.92, 1.055 * np.maximum(col, 1e-6) ** (1 / 2.4) - .055)
    rows = int(TEX * BODY_V)
    for n, a in (('col', srgb), ('nrm', nrm), ('orm', orm)):
        np.save(os.path.join(OUT, n + '.npy'), (np.clip(a[::-1], 0, 1) * 255 + .5).astype(np.uint8))
    code = ("import sys,os,numpy as np\nfrom PIL import Image\nd,r=sys.argv[1],int(sys.argv[2])\n"
            "for n in ('col','nrm','orm'):\n f=os.path.join(d,n+'.npy'); a=np.load(f)\n"
            " b=np.asarray(Image.fromarray(a).resize((a.shape[1],r),Image.LANCZOS)); b.tofile(os.path.join(d,n+'.rgb')); os.remove(f)\n")
    subprocess.run(['python3', '-I', '-c', code, OUT, str(rows)], check=True)


bpy.ops.wm.open_mainfile(filepath=os.path.join(CACHE, 'lo.blend'))
lo = bpy.data.objects['lo']
maps = dict(np.load(os.path.join(CACHE, 'maps.npz')))
col, orm = paint(position_map(lo.data), maps)
save_maps(col, maps['nrm'], orm)
far = lo.copy()
far.data = lo.data.copy()
bpy.context.scene.collection.objects.link(far)
md = far.modifiers.new('d', 'DECIMATE')
md.ratio = LOD1_RATIO
md.use_collapse_triangulate = True
bpy.context.view_layer.objects.active = far
bpy.ops.object.modifier_apply(modifier='d')
export(lo.data, 'body_lod0')
export(far.data, 'body_lod1')
