"""Export Cluckers' original, paintable Roost Rally body shell as an untextured GLB."""
import argparse
import json
import math
from pathlib import Path
import struct

# Longitudinal stations: z, half-width, shoulder height, deck height. Negative
# z is the nose. Narrow caps leave the separate bumper/lenses clear. Wider
# stations at the wheel centers give the body flared fenders.
STATIONS = (
    (-3.76, 1.91, -.17, .10), (-3.51, 2.10, .02, .25),
    (-2.63, 2.33, .12, .44), (-1.79, 2.25, .14, .48),
    (-.62, 2.17, .14, .46), (.65, 2.17, .14, .46),
    (1.78, 2.25, .14, .48), (2.61, 2.33, .12, .48),
    (3.43, 2.10, .03, .31), (3.74, 1.92, -.16, .13),
)


def geometry():
    positions, triangles = [], []
    for z, w, shoulder, deck in STATIONS:
        positions.extend((x, y, z) for x, y in (
            (.78*w, -.55), (.96*w, -.40), (w, shoulder),
            (.94*w, shoulder + .13), (.69*w, deck - .045), (.42*w, deck),
            (-.42*w, deck), (-.69*w, deck - .045), (-.94*w, shoulder + .13),
            (-w, shoulder), (-.96*w, -.40), (-.78*w, -.55),
        ))
    ring = len(positions) // len(STATIONS)
    for r in range(len(STATIONS) - 1):
        for edge in range(ring):
            a, b = r*ring + edge, r*ring + (edge+1)%ring
            triangles.extend(((a, b, a+ring), (b, b+ring, a+ring)))
    for r, front in ((0, True), (len(STATIONS)-1, False)):
        center = len(positions)
        positions.append((0, -.17, STATIONS[r][0]))
        for edge in range(ring):
            a, b = r*ring+edge, r*ring+(edge+1)%ring
            triangles.append((center, b, a) if front else (center, a, b))
    normals = [[0., 0., 0.] for _ in positions]
    incidence = {}
    volume = 0.
    for a, b, c in triangles:
        x, y, z = positions[a], positions[b], positions[c]
        u, v = [y[i]-x[i] for i in range(3)], [z[i]-x[i] for i in range(3)]
        normal = [u[(i+1)%3]*v[(i+2)%3] - u[(i+2)%3]*v[(i+1)%3] for i in range(3)]
        assert math.hypot(*normal) > 1e-8
        volume += sum(x[i]*normal[i] for i in range(3))/6
        for p in (a, b, c):
            for i in range(3):
                normals[p][i] += normal[i]
        for p, q in ((a, b), (b, c), (c, a)):
            edge = tuple(sorted((p, q)))
            incidence.setdefault(edge, []).append(p < q)
    assert volume > 0 and all(sorted(directions) == [False, True] for directions in incidence.values())
    normals = [tuple(n/math.hypot(*normal) for n in normal) for normal in normals]
    bounds = tuple((min(v), max(v)) for v in zip(*positions))
    assert bounds == ((-2.33, 2.33), (-.55, .48), (-3.76, 3.74))
    return positions, normals, triangles, bounds


def export(path):
    p, n, t, bounds = geometry()
    chunks = [b''.join(struct.pack('<3f', *v) for v in a) for a in (p, n)]
    chunks.append(b''.join(struct.pack('<3H', *face) for face in t))
    raw = b''.join(chunks)
    doc = {
        'asset': {'version': '2.0', 'generator': 'Cluckers original rally shell'},
        'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0, 'name': 'RoostRallyShell'}],
        'meshes': [{'primitives': [{'attributes': {'POSITION': 0, 'NORMAL': 1}, 'indices': 2}]}],
        'buffers': [{'byteLength': len(raw)}],
        'bufferViews': [{'buffer': 0, 'byteOffset': sum(map(len, chunks[:i])),
                         'byteLength': len(b), 'target': target}
                        for i, (b, target) in enumerate(zip(chunks, (34962, 34962, 34963)))],
        'accessors': [
            {'bufferView': 0, 'componentType': 5126, 'count': len(p), 'type': 'VEC3',
             'min': [b[0] for b in bounds], 'max': [b[1] for b in bounds]},
            {'bufferView': 1, 'componentType': 5126, 'count': len(n), 'type': 'VEC3'},
            {'bufferView': 2, 'componentType': 5123, 'count': 3*len(t), 'type': 'SCALAR'},
        ],
    }
    data = json.dumps(doc, separators=(',', ':')).encode()
    data += b' ' * (-len(data) % 4)
    raw += b'\0' * (-len(raw) % 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack('<4sII', b'glTF', 2, 28 + len(data) + len(raw))
                     + struct.pack('<I4s', len(data), b'JSON') + data
                     + struct.pack('<I4s', len(raw), b'BIN\0') + raw)
    print(f'Roost Rally shell: {len(p)} vertices, {len(t)} outward triangles, bounds {bounds}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    export(parser.parse_args().output)
