"""The eight street vehicles, described with vehicle_shapes.py. Outer sizes match the colliders in src/world/props.js."""
from vehicle_shapes import Shape, blob, bar, rbox, wheel

ROUND = 1.0
CAR = dict(
    hl=2.30, hw=.91, corner=(.42, .44), corner2=(.36, .38), bow=.05, shoulder=.075, wheels=[(-1.44, .335, .385), (1.40, .335, .385)],
    side_z=(-.60, .31, 1.03),
    belt=[(-2.3, .755), (-2.1, .80), (-1.5, .872), (-.85, .925), (.3, .95), (1.4, .985), (2.0, 1.0), (2.3, .975)],
    crown=[(-2.3, .02), (-1.6, .055), (-.85, .05), (1.4, .02), (2.3, .012)],
    sill=[(-2.3, .235), (-1.8, .22), (0, .25), (1.8, .24), (2.3, .29)],
    section=[(.2, .955), (.33, .985), (.56, 1.0), (.76, .994), (.97, .962)],
    waist=[(-2.3, .965), (-1.4, 1.0), (1.4, 1.0), (2.3, .97)],
    nose=[(.2, .08), (.29, .012), (.42, 0), (.50, .006), (.58, .035), (.70, .075), (.80, .11)],
    tail=[(.2, .09), (.31, .012), (.50, 0), (.57, .035), (.78, .04), (.92, .015), (1.0, .02)],
    cabin=dict(roof=1.45, open=(-.52, 1.12), screen_bow=.12, bulge=.04, camber=.025, drop=.05, peak=.25, edge=.055, edge_in=.12, cols=[
        (0, -.95, 0, -.10, 'screen'), (.67, -.80, .52, -.03, 'paint'), (.765, -.62, .590, .07, 'glass'), (.785, .27, .605, .30, 'dark'),
        (.785, .36, .605, .38, 'glass'), (.765, 1.06, .590, .80, 'paint'), (.68, 1.42, .52, .95, 'screen'), (0, 1.56, 0, 1.03, 'end')]))

SUV = dict(
    hl=2.45, hw=.965, corner=(.40, .40), corner2=(.30, .30), bow=.045, shoulder=.08, wheels=[(-1.58, .37, .43), (1.52, .37, .43)],
    lip=.028, lip_surf='plastic', side_z=(-.84, .48, 1.34),
    belt=[(-2.45, .93), (-2.2, .985), (-1.5, 1.035), (-.95, 1.07), (1, 1.10), (2.45, 1.10)],
    crown=[(-2.45, .02), (-1.7, .06), (-.95, .05), (2.45, .01)],
    sill=[(-2.45, .32), (-1.9, .30), (0, .34), (1.9, .32), (2.45, .38)],
    section=[(.3, .955), (.45, .985), (.68, 1.0), (.9, .995), (1.1, .965)],
    waist=[(-2.45, .97), (-1.5, 1.0), (1.5, 1.0), (2.45, .975)],
    nose=[(.3, .08), (.38, .012), (.55, 0), (.66, .008), (.76, .035), (.88, .06), (.98, .09)],
    tail=[(.3, .08), (.42, .012), (.62, 0), (.70, .04), (.95, .05), (1.1, .07)],
    cabin=dict(roof=1.78, open=(-.62, 2.0), screen_bow=.10, bulge=.035, camber=.03, drop=.012, peak=.4, edge=.065, edge_in=.13, cols=[
        (0, -1.06, 0, -.26, 'screen'), (.73, -.92, .60, -.18, 'paint'), (.835, -.74, .685, -.06, 'glass'), (.85, .42, .705, .42, 'dark'),
        (.85, .52, .705, .52, 'glass'), (.85, 1.32, .70, 1.28, 'dark'), (.85, 1.42, .70, 1.38, 'glass'), (.82, 2.02, .68, 1.86, 'paint'),
        (.73, 2.26, .60, 2.03, 'screen'), (0, 2.34, 0, 2.10, 'end')]))

VAN = dict(
    hl=2.80, hw=.995, corner=(.40, .38), corner2=(.10, .10), bow=.05, shoulder=.08, wheels=[(-1.85, .38, .44), (1.65, .38, .44)],
    side_z=(-1.12, .15, 1.65),
    belt=[(-2.8, 1.0), (-2.55, 1.07), (-2.0, 1.17), (-1.3, 1.23), (2.8, 1.23)],
    crown=[(-2.8, .02), (-2.1, .06), (-1.3, .03), (2.8, 0)],
    sill=[(-2.8, .33), (-2.3, .31), (0, .36), (2.8, .40)],
    section=[(.3, .96), (.5, .99), (.8, 1.0), (1.23, .985)],
    nose=[(.3, .08), (.4, .01), (.58, 0), (.68, .01), (.80, .04), (.95, .08), (1.05, .12)],
    tail=[(.3, .05), (.45, 0), (.60, 0), (.64, .035), (1.23, .04)],
    cabin=dict(roof=2.27, open=(-1.75, 2.5), screen_bow=.12, bulge=.02, camber=.02, edge=.08, edge_in=.14, cols=[
        (0, -2.24, 0, -1.28, 'screen'), (.78, -2.08, .70, -1.18, 'paint'), (.90, -1.84, .815, -1.02, 'glass'), (.945, -.98, .87, -.88, 'dark'),
        (.945, -.88, .87, -.78, 'paint'), (.945, 2.58, .87, 2.52, 'paint'), (.88, 2.70, .81, 2.64, 'paint'), (0, 2.725, 0, 2.67, 'end')]))

HUMVEE = dict(
    hl=2.40, hw=1.075, corner=(.14, .12), corner2=(.10, .10), bow=.0, shoulder=.035, nose_round=1.0, wheels=[(-1.65, .46, .54), (1.65, .46, .54)],
    lip=.05, lip_surf='army', well=.34, side_z=(-.55, .11, .62, 1.36),
    belt=[(-2.4, 1.02), (-2.2, 1.05), (-1.0, 1.13), (2.4, 1.15)],
    crown=[(-2.4, .03), (-1.0, .06), (2.4, 0)], sill=[(-2.4, .60), (0, .50), (2.4, .60)],
    section=[(.5, .985), (.62, 1.0), (1.15, .985)], nose=[(.5, .10), (.70, .02), (1.05, 0)], tail=[(.5, .08), (.7, 0), (1.15, 0)],
    cabin=dict(roof=1.86, open=(-.55, 2.0), screen_bow=0, bulge=.0, camber=.01, edge=.03, edge_in=.05, cols=[
        (0, -.80, 0, -.62, 'screen'), (.80, -.80, .76, -.62, 'army'), (.94, -.74, .885, -.55, 'glass'), (.95, .06, .89, .06, 'army'),
        (.95, .20, .89, .20, 'glass'), (.95, 1.18, .89, 1.18, 'army'), (.95, 2.20, .89, 1.62, 'army'), (.90, 2.26, .84, 1.68, 'army'),
        (0, 2.27, 0, 1.69, 'end')]))

CAB = dict(     # built round z = 0, then moved to the front axle (CAB_Z)
    hl=1.05, hw=1.12, corner=(.22, .20), corner2=(.06, .06), bow=.05, shoulder=.05, wheels=[(-.10, .50, .57)], well=.36, lip_surf='paint2',
    belt=[(-1.05, 1.42), (1.05, 1.42)], crown=[(-1.05, 0), (1.05, 0)], sill=[(-1.05, .46), (1.05, .60)],
    section=[(.45, .97), (.6, 1.0), (1.42, .99)], nose=[(.45, .05), (.56, 0), (.76, 0), (.80, .035), (1.42, .05)], tail=[(.45, 0), (1.42, 0)],
    cabin=dict(roof=2.56, open=(-.9, .9), screen_bow=.07, bulge=.01, camber=.02, edge=.08, edge_in=.14, mask='paint2', cols=[
        (0, -.985, 0, -.80, 'screen'), (.90, -.93, .86, -.745, 'paint'), (1.055, -.78, 1.0, -.62, 'glass'), (1.065, .10, 1.01, .10, 'paint'),
        (1.065, .94, 1.01, .92, 'paint'), (1.0, 1.0, .95, .98, 'paint'), (0, 1.005, 0, .985, 'end')]))
CAB_Z = -3.05

_PANES = [(-5.30, -4.25), (-4.13, -2.85), (-2.73, -1.45), (-1.33, .33), (.45, 1.65), (1.77, 3.0), (3.12, 4.3), (4.42, 5.40)]
_BUS = [(0, -5.95, 0, -5.78, 'screen'), (1.02, -5.88, .98, -5.71, 'dark'), (1.215, -5.66, 1.17, -5.55, 'dark')]
for _a, _b in _PANES:
    _BUS += [(1.235, _a, 1.185, _a, 'glass'), (1.235, _b, 1.185, _b, 'dark')]
_BUS += [(1.235, 5.52, 1.185, 5.50, 'paint'), (1.16, 5.88, 1.11, 5.80, 'paint'), (0, 5.93, 0, 5.85, 'end')]
BUS = dict(
    hl=6.0, hw=1.27, corner=(.26, .24), corner2=(.16, .16), bow=.05, shoulder=.035, wheels=[(-3.70, .50, .58), (3.20, .50, .58)], well=.36,
    belt=[(-6, 1.26), (6, 1.26)], crown=[(-6, 0), (6, 0)], sill=[(-6, .36), (0, .33), (6, .40)],
    section=[(.33, .97), (.5, 1.0), (1.26, 1.0)], nose=[(.33, .07), (.45, 0), (.72, 0), (.76, .03), (1.26, .03)], tail=[(.33, .06), (.45, 0), (1.26, .02)],
    cabin=dict(roof=3.06, open=(-5.6, 5.6), screen_bow=.08, bulge=.01, camber=.03, edge=.14, edge_in=.22, mask='pillar', cols=_BUS))


def wheels(m, spec, width, lod, style, dx=0.03, rim=.66):
    for zc, R, _ in spec['wheels']:
        for sd in (-1, 1):
            wheel(m, spec['hw'] - dx, zc, R, width, sd, lod, rim, style)


def mirrors(m, x, y, z, lod, size=(.085, .062, .05), surf='paint'):
    if lod == 2:
        return
    for sg in (1, -1):
        blob(m, (sg * x, y, z), size, surf, (12, 8)[lod], (6, 4)[lod])
        rbox(m, (sg * x, y, z + size[2] * .82), (size[0] * .82, size[1] * .76, size[2] * .22), .005, 'chrome')
        bar(m, (sg * (x - size[0] - .07), y - .05, z + .01), (sg * (x - size[0] * .5), y - .02, z), .016, 'plastic', 5)


def handles(b, spans, lo, hi, surf='paint'):
    if b.lod:
        return
    for z in spans:
        b.patch(b.u_side(z), b.u_side(z + .17), lo, hi, surf, off=.020, n=1)


def car_face(b, head, tail, plate_f, plate_r, grille, intake, hood_seam=None):
    """Lamps, grille, intake and plates shared by the car-like vehicles. head / tail: (u0, u1, lo, hi)."""
    b.patch(*head, 'lamp', off=.007, uv='headlamp')
    b.patch(*tail, 'lamp', off=.009, uv='taillamp')
    if grille:
        b.mid_patch(*grille, 'under', uv='grille')
    if b.lod < 2:
        b.mid_patch(*plate_f, 'plate', uv='plate', off=.022)
        b.mid_patch(*plate_r, 'plate', uv='plate', rear=True, off=.014)
        if intake:
            b.mid_patch(*intake, 'under', uv='grille', off=.006)


def pick(v, t):
    return v[0] + (v[1] - v[0]) * t if isinstance(v, (list, tuple)) else v


def glow(b, head, tail):
    H = b.quad_on(head[0] + .12, head[0] + .62 * (head[1] - head[0]), pick(head[2], .3) + .012, pick(head[3], .3) - .012)
    R = b.quad_on(tail[1] - .62 * (tail[1] - tail[0]), tail[1] - .06, pick(tail[2], .6) + .014, pick(tail[3], .6) - .014)
    return {'head': H, 'tail': R, 'roof': []}


def car(m, lod, kind):
    b = Shape(m, CAR, lod)
    b.body('side_' + kind)
    b.cabin()
    head, tail = (.80, 1.86, [.60, .665], [.695, .735]), (3.22, 4.52, [.745, .735], [.865, .855])
    car_face(b, head, tail, (.15, .345, .445), (.17, .60, .71), (.33, .53, .655), (.52, .275, .425))
    if lod < 2:
        b.patch(0, 1.95, .245, [.285, .30], 'plastic', off=.010)
        b.patch(3.1, 5, [.32, .30], .425, 'plastic', off=.008)
        b.mid_patch(.60, .790, .797, 'seam', rear=True, off=.002)
        b.patch(1.10, 1.42, .335, .40, 'plastic', off=.008)
    if lod == 0:
        b.patch(1.16, 1.34, .345, .39, 'chrome', off=.014)
        b.patch(4.0, 4.3, .455, .485, 'lamp_t', off=.006)
        for sg in (1, -1):
            bar(m, (sg * .55, .285, 2.05), (sg * .55, .285, 2.27), .036, 'chrome', 8)
        for x0, x1 in ((-.52, -.02), (.10, .56)):        # wipers
            bar(m, (x0, 1.0 - .02, -.955 + .05 * abs(x0)), (x1, 1.045, -.86), .009, 'plastic', 4)
    handles(b, (-.13, .66), .845, .872)
    mirrors(m, .985, 1.02, -.56, lod)
    wheels(m, CAR, .215, lod, 'alloy' if kind != 'police' else 'steel', rim=.68)
    lights = glow(b, head, tail)
    H = 1.455
    if kind == 'taxi':
        rbox(m, (0, H + .015, .32), (.20, .02, .07), .006, 'plastic')
        rbox(m, (0, H + .09, .32), (.29, .062, .085), .03, 'sign', uv='taxi_sign')
        lights['roof'] = [[-.297, H + .045, .25, .297, H + .158, .39]]     # shows at the top and ends, the lettering stays
    elif kind == 'police':
        for sx in (-.38, .38):
            rbox(m, (sx, H + .005, .30), (.03, .03, .06), .008, 'plastic')
        rbox(m, (0, H + .045, .30), (.56, .014, .12), .008, 'plastic')
        for sg, c in ((-1, 'lamp_r'), (1, 'lamp_b')):
            rbox(m, (sg * .29, H + .092, .30), (.25, .036, .10), .022, c)
        rbox(m, (0, H + .085, .30), (.036, .03, .10), .008, 'chrome')
        lights['roof'] = [[-.545, H + .054, .195, -.038, H + .131, .405], [.038, H + .054, .195, .545, H + .131, .405]]
        if lod < 2:
            for sg in (-1, 1):
                bar(m, (sg * .34, .30, -2.38), (sg * .34, .70, -2.36), .022, 'plastic')
            for y in (.36, .52, .68):
                bar(m, (-.40, y, -2.385), (.40, y, -2.385), .018, 'plastic')
    return lights


def suv(m, lod):
    b = Shape(m, SUV, lod)
    b.body('side_suv')
    b.cabin()
    head, tail = (.86, 1.80, [.745, .79], [.865, .885]), (3.30, 4.24, [.80, .80], [1.0, 1.0])
    car_face(b, head, tail, (.16, .47, .575), (.17, .74, .85), (.42, .68, .865), (.56, .39, .60))
    if lod < 2:
        b.patch(0, 1.95, .33, [.385, .42], 'plastic', off=.010)
        b.patch(3.05, 5, [.42, .40], .60, 'plastic', off=.010)
        b.mid_patch(.72, .895, .902, 'seam', rear=True, off=.002)
        rbox(m, (0, 1.722, 2.07), (.54, .018, .10), .012, 'paint')
        for sg in (1, -1):
            bar(m, (sg * .625, 1.775, .06), (sg * .625, 1.775, 1.80), .018, 'plastic_l')
    if lod == 0:
        b.patch(1.14, 1.36, .455, .515, 'chrome', off=.012)
        for sg in (1, -1):
            bar(m, (sg * .625, 1.70, .10), (sg * .625, 1.775, .10), .02, 'plastic_l')
            bar(m, (sg * .625, 1.70, 1.76), (sg * .625, 1.775, 1.76), .02, 'plastic_l')
    handles(b, (-.32, .78), .985, 1.012)
    mirrors(m, 1.04, 1.155, -.66, lod, (.09, .075, .055), 'plastic')
    wheels(m, SUV, .235, lod, 'alloy', rim=.66)
    return glow(b, head, tail)


def van(m, lod):
    b = Shape(m, VAN, lod)
    b.body('side_van')
    b.cabin()
    head, tail = (.78, 1.75, [.80, .86], [.945, 1.0]), (3.35, 4.02, .80, 1.18)
    car_face(b, head, tail, (.16, .50, .605), (.17, .68, .79), (.36, .77, .915), (.62, .42, .62))
    if lod < 2:
        b.patch(0, 1.98, .34, [.40, .52], 'plastic', off=.010)
        b.patch(3.02, 5, .42, .60, 'plastic', off=.012)
        rbox(m, (0, 1.42, 2.765), (.007, .74, .012), .003, 'seam')
        for sg in (1, -1):
            rbox(m, (sg * .07, 1.12, 2.79), (.022, .07, .02), .008, 'plastic')
            if lod == 0:
                for y in (.9,):
                    rbox(m, (sg * .90, y, 2.74), (.03, .05, .03), .01, 'plastic')
    handles(b, (-1.28, .26), 1.09, 1.12, 'plastic')
    mirrors(m, 1.08, 1.45, -1.62, lod, (.08, .13, .06), 'plastic')
    wheels(m, VAN, .225, lod, 'steel', rim=.62)
    return glow(b, head, tail)


def humvee(m, lod):
    b = Shape(m, HUMVEE, lod)
    b.body('side_humvee', 'army')
    b.cabin('army')
    head, tail = (.78, .985, .86, 1.0), (4.02, 4.22, .84, .98)
    b.patch(*head, 'lamp', off=.012, uv='headlamp', n=1)
    b.patch(*tail, 'lamp', off=.012, uv='taillamp', n=1)
    b.mid_patch(.60, .72, 1.0, 'under', uv='slats')
    rbox(m, (0, .62, -2.44), (1.04, .085, .06), .015, 'army_d')
    rbox(m, (0, .66, 2.44), (1.0, .07, .05), .015, 'army_d')
    if lod < 2:
        rbox(m, (0, .75, -2.50), (.16, .06, .07), .02, 'army_k')
        for sg in (1, -1):
            rbox(m, (sg * .90, .78, -2.42), (.05, .10, .03), .012, 'army_k')
            rbox(m, (sg * 1.02, 1.17, 1.65), (.09, .025, .62), .012, 'army')
        rbox(m, (0, 1.165, -1.6), (.34, .02, .36), .015, 'army_d')
        bar(m, (.98, 1.15, 2.2), (1.0, 2.5, 2.3), .008, 'army_k', 4)
        bar(m, (-1.05, .8, -.70), (-1.05, 1.72, -.70), .035, 'army_k', 8)
    mirrors(m, 1.16, 1.42, -.70, lod, (.08, .12, .04), 'army_k')
    wheels(m, HUMVEE, .30, lod, 'steel', dx=.0, rim=.52)
    return {**glow(b, head, tail), 'head': b.quad_on(.80, .97, .88, .98), 'tail': b.quad_on(4.04, 4.20, .86, .96)}


def truck(m, lod):
    n0 = len(m.P)
    b = Shape(m, CAB, lod)
    b.body('side_truckcab', 'paint2')
    b.cabin('paint2')
    head = (.72, 1.55, .80, .96)
    b.patch(*head, 'lamp', off=.010, uv='headlamp')
    b.mid_patch(.62, .84, 1.30, 'under', uv='grille')
    if lod < 2:
        b.patch(0, 1.98, .47, .72, 'plastic', off=.05)
        b.mid_patch(.17, .53, .64, 'plate', uv='plate', off=.07)
    glows = b.quad_on(.80, 1.18, .825, .935)
    m.P[n0:] = [(x, y, z + CAB_Z) for x, y, z in m.P[n0:]]
    glows = [[[x, y, z + CAB_Z] for x, y, z in q] for q in glows]
    box_body(m, lod)
    rbox(m, (0, .78, 1.0), (.42, .13, 3.0), .02, 'under')
    if lod < 2:
        rbox(m, (0, .56, 4.02), (1.12, .055, .05), .012, 'galv')
        rbox(m, (.86, .72, -.2), (.22, .20, .55), .05, 'galv')         # fuel tank
        for sg in (1, -1):
            rbox(m, (sg * 1.17, .82, .6), (.02, .05, 1.1), .01, 'galv')
            rbox(m, (sg * 1.02, .86, 2.45), (.20, .02, .62), .015, 'plastic')
            rbox(m, (sg * 1.02, .62, 3.06), (.18, .20, .008), .004, 'plastic')
        bar(m, (.98, .9, -1.88), (.98, 2.95, -1.88), .05, 'chrome', 8)
    mirrors(m, 1.21, 1.95, -3.72, lod, (.07, .19, .05), 'plastic')
    for sd in (-1, 1):
        wheel(m, 1.12, -3.15, .50, .28, sd, lod, .56, 'steel')
        wheel(m, 1.18, 2.45, .50, .50, sd, lod, .56, 'steel')
    tail = [[[sg * .74, .80, 4.075], [sg * 1.06, .80, 4.075], [sg * 1.06, .92, 4.075], [sg * .74, .92, 4.075]] for sg in (1, -1)]
    for sg in (1, -1):
        rbox(m, (sg * .90, .86, 4.04), (.18, .07, .025), .008, 'lamp', uv='taillamp')
    return {'head': glows, 'tail': tail, 'roof': []}


def box_body(m, lod):
    w, y0, y1, z0, z1 = 1.225, .98, 3.40, -1.86, 4.08
    P = lambda *a: [m.v(*p) for p in a]
    for sg in (1, -1):
        m.face(P((sg * w, y0, z0), (sg * w, y0, z1), (sg * w, y1, z1), (sg * w, y1, z0)), 'paint', (sg, 0, 0), ('proj', 'side_box', None, None))
    m.face(P((-w, y0, z1), (w, y0, z1), (w, y1, z1), (-w, y1, z1)), 'paint', (0, 0, 1), ('proj', 'rear_box', None, None))
    m.face(P((-w, y0, z0), (w, y0, z0), (w, y1, z0), (-w, y1, z0)), 'paint', (0, 0, -1))
    m.face(P((-w, y1, z0), (w, y1, z0), (w, y1, z1), (-w, y1, z1)), 'paint', (0, 1, 0))
    m.face(P((-w, y0, z0), (w, y0, z0), (w, y0, z1), (-w, y0, z1)), 'under', (0, -1, 0))
    if lod == 2:
        return
    t = .028
    for sg in (1, -1):              # extruded aluminium edge rails and corner posts
        for y in (y0 + .03, y1 - .02):
            rbox(m, (sg * w, y, (z0 + z1) / 2), (t, .045, (z1 - z0) / 2 + t), .012, 'galv')
        for z in (z0, z1):
            rbox(m, (sg * w, (y0 + y1) / 2, z), (t, (y1 - y0) / 2, .04), .012, 'galv')
    for z in (z0, z1):
        for y in (y0 + .03, y1 - .02):
            rbox(m, (0, y, z), (w, .045, t), .012, 'galv')
    if lod == 0:
        for x in (-.42, .42):
            bar(m, (x, y0 + .1, z1 + .045), (x, y1 - .1, z1 + .045), .014, 'galv', 6)
        rbox(m, (0, 3.05, z0 - .17), (.55, .27, .16), .05, 'white')    # refrigeration unit


def bus(m, lod):
    b = Shape(m, BUS, lod)
    b.body('side_bus')
    b.cabin()
    head, tail = (.74, 1.45, .74, .92), (4.0, 4.4, .82, 1.10)
    b.patch(*head, 'lamp', off=.010, uv='headlamp')
    b.patch(*tail, 'lamp', off=.010, uv='taillamp', n=1)
    if lod < 2:
        b.patch(0, 1.98, .37, .56, 'plastic', off=.02)
        b.patch(3.05, 5, .42, .60, 'plastic', off=.02)
        b.mid_patch(.60, .80, 1.05, 'under', uv='grille')
        b.mid_patch(.17, .42, .53, 'plate', uv='plate', off=.03)
        b.mid_patch(.80, .72, 1.16, 'under', uv='grille', rear=True)
        rbox(m, (0, 2.10, 5.90), (.86, .30, .03), .02, 'glass')
        for z0, z1 in ((-5.30, -4.25), (.45, 1.65)):                  # kerb-side doors
            u0, u1 = b.u_side(z0), b.u_side(z1)
            b.patch(u0, u1, .44, 1.27, 'pillar', off=.006, both=False)
            for k in (0, 1):
                a, c = u0 + (u1 - u0) * (.05 + .48 * k), u0 + (u1 - u0) * (.47 + .48 * k)
                b.patch(a, c, .54, 1.25, 'glass', off=.014, both=False)
    rbox(m, (0, 2.82, -5.74), (.86, .12, .05), .02, 'under', uv='bus_sign')
    for z in (-1.5, 2.4):
        rbox(m, (0, 3.10, z), (.80, .10, 1.0), .07, 'white')
    mirrors(m, 1.34, 2.05, -5.84, lod, (.08, .17, .05), 'plastic')
    wheels(m, BUS, .30, lod, 'steel', rim=.58)
    return glow(b, head, tail)


BUILDERS = {
    'sedan': lambda m, lod: car(m, lod, 'sedan'), 'taxi': lambda m, lod: car(m, lod, 'taxi'), 'police': lambda m, lod: car(m, lod, 'police'),
    'suv': suv, 'humvee': humvee, 'van': van, 'truck': truck, 'bus': bus,
}
