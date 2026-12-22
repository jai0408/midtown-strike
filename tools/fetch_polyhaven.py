#!/usr/bin/env python3
"""
Downloads the CC0 scans from Poly Haven (https://polyhaven.com/license) that the Cedar Lodge art is built from.

  python3 -I tools/fetch_polyhaven.py [out_dir]        # default: ../polyhaven_raw, outside the repository

Every file is checked against the MD5 the Poly Haven API lists; files that are already complete are skipped.
"""
import hashlib
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(os.path.dirname(ROOT), 'polyhaven_raw')
API = 'https://api.polyhaven.com/files/'
CDN = 'https://dl.polyhaven.org/'
AGENT = 'asset-fetch/1.0'
WORKERS = 8

MODELS = ('fir_tree_01 fir_sapling_medium tree_small_02 island_tree_02 rock_moss_set_01 rock_moss_set_02 boulder_01 '
          'namaqualand_boulder_02 dead_tree_trunk_02 tree_stump_01 fern_02 grass_medium_01 Barrel_01 Barrel_02 '
          'wooden_crate_01 wooden_crate_02 old_military_crate old_tyre covered_car '
          # the square mile: undergrowth, dead wood, cliffs
          'pine_sapling_small celandine_01 nettle_plant shrub_01 shrub_04 weed_plant_02 dandelion_01 periwinkle_plant moss_01 '
          'dry_branches_medium_01 root_cluster_01 tree_stump_02 rock_face_01 rock_face_02 mountainside namaqualand_cliff_01 '
          'namaqualand_cliff_02 namaqualand_boulder_03').split()
TEXTURES = ('forrest_ground_01 forest_leaves_02 rocky_trail leafy_grass aerial_rocks_02 rock_face_03 pine_bark '
            'bark_brown_02 wood_trunk_wall weathered_brown_planks grey_roof_01 '
            'leaves_forest_ground forest_ground_04 mossy_rock lichen_rock').split()
HDRIS = ['alps_field']
# The glTF files point at JPEG colour maps, which lose the cutout: fetch the alpha maps next to them.
ALPHA_MAPS = ('twigs_alpha', 'twig_alpha', 'leaves_alpha', 'Alpha')


def curl(url, *args):
    return subprocess.run(['curl', '-sSfL', '--retry', '4', '-m', '900', '-A', AGENT, *args, url], capture_output=True, check=True).stdout


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def jobs_for(kind, asset):
    """[(path below OUT, file record)] of one asset."""
    files = json.loads(curl(API + asset))
    base = os.path.join(kind, asset)
    if kind == 'models':
        g = files['gltf'].get('1k', files['gltf'].get('2k'))['gltf']
        jobs = [(os.path.join(base, asset + '.gltf'), g)] + [(os.path.join(base, rel), rec) for rel, rec in g['include'].items()]
        alphas = [files[m]['1k']['png'] for m in ALPHA_MAPS if m in files]
        return jobs + [(os.path.join(base, 'textures', os.path.basename(r['url'])), r) for r in alphas]
    if kind == 'textures':
        recs = [files[m]['2k']['jpg'] for m in ('Diffuse', 'nor_gl', 'arm')]
        return [(os.path.join(base, os.path.basename(r['url'])), r) for r in recs]
    rec = files['hdri']['2k']['hdr']
    return [(os.path.join(base, os.path.basename(rec['url'])), rec)]


def fetch(job):
    rel, rec = job
    path = os.path.normpath(os.path.join(OUT, rel))
    if not path.startswith(OUT + os.sep) or not rec['url'].startswith(CDN):
        raise ValueError(f'unexpected path or host: {rel} {rec["url"]}')
    if os.path.isfile(path) and md5(path) == rec['md5']:
        return 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    curl(rec['url'], '-o', path + '.part')
    if md5(path + '.part') != rec['md5']:
        raise ValueError('checksum mismatch: ' + rel)
    os.replace(path + '.part', path)
    return rec['size']


def main():
    assets = [('models', a) for a in MODELS] + [('textures', a) for a in TEXTURES] + [('hdris', a) for a in HDRIS]
    with ThreadPoolExecutor(WORKERS) as pool:
        jobs = [j for js in pool.map(lambda a: jobs_for(*a), assets) for j in js]
        print(f'{len(assets)} assets, {len(jobs)} files, {sum(r["size"] for _, r in jobs) / 1e6:.0f} MB -> {OUT}', flush=True)
        got = sum(pool.map(fetch, jobs))
    print(f'done: {got / 1e6:.0f} MB downloaded, all checksums match')


if __name__ == '__main__':
    main()
