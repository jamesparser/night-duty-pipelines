"""Export the original Roost Crest bronze garden sculpture as a standalone GLB."""
import argparse
import json
import math
from pathlib import Path
import struct


def make_crest():
    positions, normals, indices = [], [], []

    def ellipsoid(center, scale, tilt=0.0):
        cx, cy, cz = center
        sx, sy, sz = scale
        c, s = math.cos(tilt), math.sin(tilt)
        base = len(positions)

        def vertex(u, v, w):
            x, y, z = u * sx, v * sy, w * sz
            positions.append((cx + c*x - s*y, cy + s*x + c*y, cz + z))
            nx, ny, nz = u/sx, v/sy, w/sz
            n = math.sqrt(nx*nx + ny*ny + nz*nz)
            normals.append(((c*nx - s*ny)/n, (s*nx + c*ny)/n, nz/n))

        sides, rings = 16, 12
        vertex(0, 1, 0)
        for j in range(1, rings):
            v = math.pi * j / rings
            for i in range(sides):
                u = 2 * math.pi * i / sides
                vertex(math.sin(v) * math.cos(u), math.cos(v), math.sin(v) * math.sin(u))
        bottom = len(positions)
        vertex(0, -1, 0)
        for i in range(sides):
            a, b = base + 1 + i, base + 1 + (i + 1) % sides
            indices.extend((base, b, a))
            for j in range(rings - 2):
                upper, right = a + j * sides, b + j * sides
                indices.extend((upper, right, upper + sides, right, right + sides, upper + sides))
            indices.extend((a + (rings - 2)*sides, b + (rings - 2)*sides, bottom))

    ellipsoid((0, .72, 0), (.73, .50, .40), .13)  # breast
    ellipsoid((.46, 1.11, 0), (.27, .44, .27), -.32)  # neck
    ellipsoid((.58, 1.48, 0), (.30, .26, .25))
    ellipsoid((.87, 1.46, 0), (.23, .085, .10), -.15)
    for x, h, r in ((.38, 1.66, .15), (.52, 1.72, .22), (.67, 1.72, .18)):
        ellipsoid((x, h, 0), (.10, r, .07), .22)
    for side in (-1, 1):
        ellipsoid((-.11, .76, side*.34), (.47, .24, .107), .28)
        ellipsoid((.69, 1.54, side*.219), (.041, .045, .045))
        ellipsoid((.01, .27, side*.19), (.076, .25, .072), -.2)
        ellipsoid((.13, .081, side*.19), (.21, .065, .083))
        ellipsoid((-.81, 1.13, side*.11), (.13, .55, .11), .74)
    ellipsoid((-.93, 1.31, 0), (.14, .64, .135), .61)
    return positions, normals, indices


def export_glb(path):
    p, n, i = make_crest()
    assert len(p) == len(n) and len(p) < 65536
    # Validate outward triangle winding, including the poles, before export.
    for a, b, c in zip(i[::3], i[1::3], i[2::3]):
        u = [p[b][k]-p[a][k] for k in range(3)]
        v = [p[c][k]-p[a][k] for k in range(3)]
        outward = [u[(k+1)%3]*v[(k+2)%3]-u[(k+2)%3]*v[(k+1)%3] for k in range(3)]
        assert sum(outward[k]*n[a][k] for k in range(3)) > 1e-10
    blobs = [b''.join(struct.pack('<3f', *v) for v in values) for values in (p, n)]
    blobs.append(struct.pack('<' + 'H'*len(i), *i))
    raw = b''.join(blobs)
    doc = {
        'asset': {'version': '2.0', 'generator': 'Roost Crest original mesh'},
        'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0, 'name': 'RoostCrest'}],
        'meshes': [{'primitives': [{'attributes': {'POSITION': 0, 'NORMAL': 1}, 'indices': 2, 'material': 0}]}],
        'materials': [{'name': 'Satin Bronze', 'pbrMetallicRoughness': {
            'baseColorFactor': [.57, .31, .12, 1.0], 'metallicFactor': .78, 'roughnessFactor': .37}}],
        'buffers': [{'byteLength': len(raw)}],
        'bufferViews': [{'buffer': 0, 'byteOffset': sum(map(len, blobs[:j])),
                         'byteLength': len(b), 'target': target}
                        for j, (b, target) in enumerate(zip(blobs, (34962, 34962, 34963)))],
        'accessors': [
            {'bufferView': 0, 'componentType': 5126, 'count': len(p), 'type': 'VEC3',
             'min': [min(v) for v in zip(*p)], 'max': [max(v) for v in zip(*p)]},
            {'bufferView': 1, 'componentType': 5126, 'count': len(n), 'type': 'VEC3'},
            {'bufferView': 2, 'componentType': 5123, 'count': len(i), 'type': 'SCALAR'}],
    }
    encoded = json.dumps(doc, separators=(',', ':')).encode()
    encoded += b' ' * (-len(encoded) % 4)
    raw += b'\0' * (-len(raw) % 4)
    path.write_bytes(struct.pack('<4sII', b'glTF', 2, 28 + len(encoded) + len(raw))
                     + struct.pack('<I4s', len(encoded), b'JSON') + encoded
                     + struct.pack('<I4s', len(raw), b'BIN\0') + raw)
    print(f'Roost Crest: {len(p)} vertices, {len(i)//3} triangles, {path.stat().st_size} bytes')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    export_glb(args.out)
