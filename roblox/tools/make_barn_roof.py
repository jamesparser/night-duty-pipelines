"""Build the original Cluckers Farm standing-seam roof as an untextured GLB."""
import argparse
import json
import math
from pathlib import Path
import struct


def roof_mesh():
    vertices, normals, faces = [], [], []
    run, rise = 9.25, 4.9
    pitch = math.atan2(rise, run)
    span = math.hypot(run, rise)
    # Quad corners are in outward winding. Flat normals keep the seams sharp.
    quads = ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
             (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))
    def prism(cx, cy, cz, width, height, depth, angle):
        c, s = math.cos(angle), math.sin(angle)
        p = [(cx+c*x-s*y, cy+s*x+c*y, cz+z) for x,y,z in (
            (-width/2,-height/2,-depth/2), (width/2,-height/2,-depth/2),
            (width/2,height/2,-depth/2), (-width/2,height/2,-depth/2),
            (-width/2,-height/2,depth/2), (width/2,-height/2,depth/2),
            (width/2,height/2,depth/2), (-width/2,height/2,depth/2))]
        for quad in quads:
            a,b,d,e = (p[k] for k in quad)
            u,v = ([b[i]-a[i] for i in range(3)], [d[i]-a[i] for i in range(3)])
            n = [u[(i+1)%3]*v[(i+2)%3]-u[(i+2)%3]*v[(i+1)%3] for i in range(3)]
            assert sum(n[i]*(a[i]+b[i]+d[i]+e[i]-4*(cx,cy,cz)[i]) for i in range(3)) > 0
            base = len(vertices)
            vertices.extend((a,b,d,e))
            normals.extend([tuple(t/math.hypot(*n) for t in n)]*4)
            faces.extend((base,base+1,base+2,base,base+2,base+3))

    for side in (-1,1):
        angle = -side*pitch
        prism(side*run/2, rise/2, 0, span+.04, .24, 14.18, angle)
        for i in range(-5, 6):
            # Raised metal seams run from the eave to the cap, not across drainage.
            prism(side*(run/2+.073), rise/2+.138, i*1.14, span-.12, .14, .077, angle)
        for z in (-7.04, 7.04):
            prism(side*(run/2+.04), rise/2+.073, z, span+.14, .24, .18, angle)
        prism(side*run, -.045, 0, .19, .30, 14.26, 0)
        prism(side*.21, rise+.105, 0, .52, .16, 14.34, angle)

    axes = tuple(zip(*vertices))
    center = tuple((max(a)+min(a))/2 for a in axes)
    vertices = [tuple(v-origin for v,origin in zip(p, center)) for p in vertices]
    bounds = tuple((min(a), max(a)) for a in zip(*vertices))
    assert 18.5 < bounds[0][1]*2 < 19 and 5 < bounds[1][1]*2 < 5.7
    assert abs(bounds[2][1]*2-14.34) < 1e-9
    return vertices, normals, faces, bounds


def export(path):
    p,n,i,bounds = roof_mesh()
    blobs = [b''.join(struct.pack('<3f', *v) for v in a) for a in (p,n)]
    blobs.append(struct.pack(f'<{len(i)}H', *i))
    raw = b''.join(blobs)
    doc = {
        'asset': {'version': '2.0', 'generator': 'Cluckers Farm standing-seam roof'},
        'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0, 'name': 'CluckersBarnRoof'}],
        'meshes': [{'primitives': [{'attributes': {'POSITION': 0, 'NORMAL': 1}, 'indices': 2}]}],
        'buffers': [{'byteLength': len(raw)}],
        'bufferViews': [{'buffer': 0, 'byteOffset': sum(map(len, blobs[:j])), 'byteLength': len(b), 'target': t}
                        for j,(b,t) in enumerate(zip(blobs,(34962,34962,34963)))],
        'accessors': [
            {'bufferView': 0, 'componentType': 5126, 'count': len(p), 'type': 'VEC3',
             'min': [b[0] for b in bounds], 'max': [b[1] for b in bounds]},
            {'bufferView': 1, 'componentType': 5126, 'count': len(n), 'type': 'VEC3'},
            {'bufferView': 2, 'componentType': 5123, 'count': len(i), 'type': 'SCALAR'}],
    }
    data = json.dumps(doc, separators=(',', ':')).encode()
    data += b' ' * (-len(data) % 4)
    raw += b'\0' * (-len(raw) % 4)
    path.write_bytes(struct.pack('<4sII', b'glTF', 2, 28+len(data)+len(raw))
                     + struct.pack('<I4s', len(data), b'JSON') + data
                     + struct.pack('<I4s', len(raw), b'BIN\0') + raw)
    print(f'Barn roof: {len(p)} vertices, {len(i)//3} outward triangles; bounds {bounds}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    export(parser.parse_args().output)
