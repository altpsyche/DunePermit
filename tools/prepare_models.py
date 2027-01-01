#!/usr/bin/env python3
"""Gives models texture coordinates in meters, and makes the dunes. The results are in the repository already.

The models are made for plain colors, so their texture coordinates are of no use. Here each triangle gets a texture from
the side it faces. Shapes and normals stay as the artists made them.

python3 tools/prepare_models.py
"""
import json
import math
import struct
from pathlib import Path

MODELS = Path(__file__).resolve().parents[1] / "assets/models"
# Model: (its scale in the game, meters of one texture, True if the grain follows the longest side of each face)
WORK = {
    "building/wall.glb": ((1.25,) * 3, 1.6, False),
    "building/wall-window-wide-square.glb": ((1.25,) * 3, 1.6, False),
    "building/floor.glb": ((1.25,) * 3, 1.8, False),
    "building/roof-flat-center.glb": ((1.25,) * 3, 1.6, False),
    "furniture/table.glb": ((3.4, 2.75, 2.35), 1.5, True),
    "nature/fence_simple.glb": ((3, 3.6, 3), 1.1, True),
    "nature/fence_gate.glb": ((3, 3.6, 3), 1.1, True),
    "nature/statue_head.glb": ((12,) * 3, 7.0, False),
    "nature/statue_ring.glb": ((14,) * 3, 7.0, False),
    "nature/statue_obelisk.glb": ((11,) * 3, 7.0, False),
    "nature/rock_largeA.glb": ((2.4,) * 3, 2.0, False),
    "nature/stone_tallB.glb": ((2.6,) * 3, 2.0, False),
}
TYPES = {5121: ("B", 1), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}


def read(file):
    data = file.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20:20 + size]), data[28 + size:]


def values(root, blob, index):
    accessor = root["accessors"][index]
    view = root["bufferViews"][accessor["bufferView"]]
    letter, size = TYPES[accessor["componentType"]]
    parts = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[accessor["type"]]
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    step = view.get("byteStride", size * parts)
    return [struct.unpack_from(f"<{parts}{letter}", blob, start + i * step) for i in range(accessor["count"])]


class Writer:
    """Collects arrays for the file."""
    def __init__(self):
        self.blob, self.views, self.accessors = bytearray(), [], []

    def add(self, rows, kind, letter="f", bounds=False):
        number = {"f": 5126, "I": 5125}[letter]
        self.views.append({"buffer": 0, "byteOffset": len(self.blob), "byteLength": 4 * sum(len(row) for row in rows)})
        accessor = {"bufferView": len(self.views) - 1, "componentType": number, "count": len(rows), "type": kind}
        if bounds:
            accessor["min"], accessor["max"] = ([float(f(column)) for column in zip(*rows)] for f in (min, max))
        for row in rows:
            self.blob += struct.pack(f"<{len(row)}{letter}", *row)
        self.accessors.append(accessor)
        return len(self.accessors) - 1

    def save(self, file, root):
        root["bufferViews"], root["accessors"] = self.views, self.accessors
        root["buffers"] = [{"byteLength": len(self.blob)}]
        text = json.dumps(root, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        file.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(self.blob)) + struct.pack("<I4s", len(text), b"JSON") + text
                         + struct.pack("<I4s", len(self.blob), b"BIN\0") + self.blob)


def longest_sides(triangles):
    """For each triangle the longest side (0, 1 or 2) of its face. A face is everything that touches and looks the same way."""
    parent = {}

    def find(point):
        while parent.setdefault(point, point) != point:
            parent[point] = parent[parent[point]]
            point = parent[point]
        return point

    keys = []
    for a, b, c in triangles:
        u, v = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
        normal = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        length = math.sqrt(sum(n * n for n in normal)) or 1.0
        facing = tuple(round(n / length, 1) + 0.0 for n in normal)
        keys.append([(*(round(x, 4) for x in corner), facing) for corner in (a, b, c)])
    for a, b, c in keys:
        parent[find(a)] = find(b)
        parent[find(b)] = find(c)
    faces = {}
    for triangle in keys:
        faces.setdefault(find(triangle[0]), []).extend(triangle)
    sides = {}
    for face, points in faces.items():
        extent = [max(column) - min(column) for column in list(zip(*points))[:3]]
        sides[face] = extent.index(max(extent))
    return [sides[find(triangle[0])] for triangle in keys]


def prepare(name, scale, size, grain):
    file = MODELS / name
    root, blob = read(file)
    if root["asset"].get("extras", {}).get("texture_coordinates"):
        print(name, "is ready")
        return
    if root.get("images") and any("bufferView" in image for image in root["images"]):
        raise SystemExit(f"error: {name} has pictures inside")
    writer = Writer()
    for mesh in root["meshes"]:
        for primitive in mesh["primitives"]:
            old = primitive["attributes"]
            positions = values(root, blob, old["POSITION"])
            normals = values(root, blob, old["NORMAL"])
            order = [row[0] for row in values(root, blob, primitive["indices"])] if "indices" in primitive else list(range(len(positions)))
            corners = [[tuple(p * s for p, s in zip(positions[i], scale)) for i in order[n:n + 3]] for n in range(0, len(order), 3)]
            sides = longest_sides(corners) if grain else [None] * len(corners)
            uvs = []
            for (a, b, c), side in zip(corners, sides):
                u, v = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
                facing = [abs(u[1] * v[2] - u[2] * v[1]), abs(u[2] * v[0] - u[0] * v[2]), abs(u[0] * v[1] - u[1] * v[0])]
                normal = facing.index(max(facing))
                # Upright by default. The grain of the wood runs along v of the texture
                across, along = {0: (2, 1), 1: (0, 2), 2: (0, 1)}[normal]
                if side is not None and side == across:
                    across, along = along, across
                uvs += [(corner[across] / size, -corner[along] / size) for corner in (a, b, c)]
            attributes = {"POSITION": writer.add([positions[i] for i in order], "VEC3", bounds=True),
                          "NORMAL": writer.add([normals[i] for i in order], "VEC3"), "TEXCOORD_0": writer.add(uvs, "VEC2")}
            primitive["attributes"] = attributes
            primitive["indices"] = writer.add([(i,) for i in range(len(order))], "SCALAR", "I")
    root["asset"]["extras"] = {"texture_coordinates": "changed for Dune Permit"}
    writer.save(file, root)
    print(name)


def noise(x, y, seed):
    """Smooth random values from 0 to 1."""
    def at(i, j):
        n = (i * 374761393 + j * 668265263 + seed * 1274126177) & 0xFFFFFFFF
        n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
        return ((n ^ (n >> 16)) & 0xFFFF) / 65535

    i, j = math.floor(x), math.floor(y)
    u, v = (w * w * w * (w * (6 * w - 15) + 10) for w in (x - i, y - j))
    return (at(i, j) * (1 - u) + at(i + 1, j) * u) * (1 - v) + (at(i, j + 1) * (1 - u) + at(i + 1, j + 1) * u) * v


def soft(a, b, x):
    x = min(1.0, max(0.0, (x - a) / (b - a)))
    return x * x * (3 - 2 * x)


def dune(x, z):
    """Height of the sand. Flat around the booth, and higher the farther away."""
    far = math.hypot(x * 0.8, z)
    # Long waves that bend, steep on the side away from the wind
    wave = (z * 0.021 + x * 0.009 + 1.3 * noise(x * 0.012, z * 0.012, 1)) % 1.0
    ridge = soft(0.0, 0.72, wave) * (1.0 - soft(0.72, 1.0, wave))
    height = ridge * (0.35 + 0.65 * noise(x * 0.016, z * 0.016, 2)) * 17.0 * soft(50, 190, far)
    height += 1.0 * soft(20, 55, far) * (noise(x * 0.07, z * 0.07, 3) - 0.35)
    return height - 0.05


def dunes():
    step, size = 2.0, 3.0
    xs, zs = [-200 + step * i for i in range(201)], [-40 + step * i for i in range(151)]
    positions, normals, uvs = [], [], []
    for z in zs:
        for x in xs:
            slope_x, slope_z = (dune(x + 0.5, z) - dune(x - 0.5, z)), (dune(x, z + 0.5) - dune(x, z - 0.5))
            length = math.sqrt(slope_x ** 2 + slope_z ** 2 + 1)
            positions.append((x, dune(x, z), z))
            normals.append((-slope_x / length, 1 / length, -slope_z / length))
            uvs.append((x / size, z / size))
    wide = len(xs)
    order = [(i,) for row in range(len(zs) - 1) for c in range(wide - 1) for a in [row * wide + c]
             for i in (a, a + wide, a + 1, a + 1, a + wide, a + wide + 1)]
    writer = Writer()

    def mesh(name, positions, normals, uvs, order):
        return {"name": name, "primitives": [{"attributes": {
            "POSITION": writer.add(positions, "VEC3", bounds=True), "NORMAL": writer.add(normals, "VEC3"),
            "TEXCOORD_0": writer.add(uvs, "VEC2")}, "indices": writer.add(order, "SCALAR", "I")}]}

    meshes = [mesh("Dunes", positions, normals, uvs, order)]
    # The road is trodden sand. Its edges are not straight
    places = [(-40 + 0.5 * i, side) for i in range(161) for side in (0, 1)]
    road = [(x, 0.0, 2.4 + 2.6 * side + 0.35 * (noise(x * 0.5, side * 9.0, 4) - 0.5) + 0.12 * (noise(x * 2.0, side * 9.0, 5) - 0.5)) for x, side in places]
    meshes.append(mesh("Road", road, [(0.0, 1.0, 0.0)] * len(road), [(x / 2, z / 2) for x, _, z in road],
                       [(i,) for n in range(0, 320, 2) for i in (n, n + 1, n + 2, n + 2, n + 1, n + 3)]))
    file = MODELS / "desert/dunes.glb"
    file.parent.mkdir(exist_ok=True)
    writer.save(file, {"asset": {"version": "2.0", "generator": "tools/prepare_models.py"}, "scene": 0, "scenes": [{"nodes": [0, 1]}],
                       "nodes": [{"name": "Dunes", "mesh": 0}, {"name": "Road", "mesh": 1}], "meshes": meshes})
    print("desert/dunes.glb")


if __name__ == "__main__":
    for name, how in WORK.items():
        prepare(name, *how)
    dunes()
