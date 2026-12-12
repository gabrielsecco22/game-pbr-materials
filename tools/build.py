"""Generate periodic PBR textures and build their Blender asset library."""
import json
import struct
import zlib
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "library" / "surface-materials.blend"
SIZE = 512


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def write_png(path, values):
    rgb = np.round(np.clip(values, 0, 1) * 255).astype(np.uint8)
    pixels = b"".join(b"\0" + row.tobytes() for row in rgb)
    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    with path.open("wb") as output:
        output.write(b"\x89PNG\r\n\x1a\n")
        output.write(chunk(b"IHDR", header))
        output.write(chunk(b"IDAT", zlib.compress(pixels, level=9)))
        output.write(chunk(b"IEND", b""))


def noise(rng, width, height):
    grid = rng.random((height, width))
    x = np.arange(SIZE)[None, :] * width / SIZE
    y = np.arange(SIZE)[:, None] * height / SIZE
    ix, iy = x.astype(int), y.astype(int)
    sx, sy = x - ix, y - iy
    sx, sy = sx * sx * (3 - 2 * sx), sy * sy * (3 - 2 * sy)
    next_x, next_y = (ix + 1) % width, (iy + 1) % height
    top = grid[iy, ix] * (1 - sx) + grid[iy, next_x] * sx
    bottom = grid[next_y, ix] * (1 - sx) + grid[next_y, next_x] * sx
    return top * (1 - sy) + bottom * sy - 0.5


def color(rgb, variation):
    return np.asarray(rgb) + variation[:, :, None]


def concrete(rng):
    mottling = noise(rng, 7, 7)
    grain = noise(rng, 160, 160)
    pores = np.maximum(0, noise(rng, 95, 95) - 0.28)
    base = color((.51, .51, .49), .15 * mottling + .1 * grain - .32 * pores)
    return base, .83 + .13 * mottling + .08 * grain, 0, .2 * grain - .6 * pores


def wood(rng):
    warp = noise(rng, 8, 4)
    vertical = np.arange(SIZE)[:, None] / SIZE
    rings = np.sin(np.pi * 2 * (vertical * 15 + .62 * warp))
    fibers = noise(rng, 15, 170)
    base = color((.50, .31, .18), .085 * rings + .12 * fibers + .12 * warp)
    return base, .48 - .07 * rings + .07 * fibers, 0, .08 * rings + .12 * fibers


def steel(rng):
    streaks = noise(rng, 9, 200)
    variation = noise(rng, 5, 26)
    base = color((.67, .70, .72), .035 * streaks + .045 * variation)
    return base, .34 + .22 * streaks + .12 * variation, 1, .06 * streaks


def maps(asset_id, surface, seed):
    base, roughness, metallic, height = surface(np.random.default_rng(seed))
    dx = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    normal = np.stack((-dx, dy, np.ones_like(height) * .45), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    packed = np.stack((np.ones_like(roughness), roughness,
                       np.full_like(roughness, metallic)), axis=-1)
    paths = {}
    for name, values, color_space in (
        ("base_color", base, "sRGB"),
        ("normal", normal * .5 + .5, "Non-Color"),
        ("roughness_metallic", packed, "Non-Color"),
    ):
        path = ROOT / "textures" / asset_id / f"{name}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        write_png(path, values)
        paths[name] = {"path": path.relative_to(ROOT).as_posix(), "color_space": color_space}
    return paths


def material(asset_id, label, description, paths):
    surface = bpy.data.materials.new(label)
    surface.use_nodes = True
    surface.asset_mark()
    surface.asset_data.description = description
    surface.asset_data.tags.new("PBR")
    nodes, links = surface.node_tree.nodes, surface.node_tree.links
    shader = nodes.get("Principled BSDF")
    textures = {}
    for role, info in paths.items():
        tex = nodes.new("ShaderNodeTexImage")
        tex.label = role.replace("_", " ").title()
        tex.image = bpy.data.images.load(str(ROOT / info["path"]))
        tex.image.name = f"{asset_id}-{role}"
        tex.image.colorspace_settings.name = info["color_space"]
        tex.image.pack()
        tex.extension = "REPEAT"
        textures[role] = tex
    textures["base_color"].location = (-630, 360)
    textures["roughness_metallic"].location = (-630, 60)
    textures["normal"].location = (-630, -240)
    links.new(textures["base_color"].outputs["Color"], shader.inputs["Base Color"])
    separate = nodes.new("ShaderNodeSeparateColor")
    separate.location = (-330, 60)
    links.new(textures["roughness_metallic"].outputs["Color"], separate.inputs["Color"])
    links.new(separate.outputs["Green"], shader.inputs["Roughness"])
    links.new(separate.outputs["Blue"], shader.inputs["Metallic"])
    normal = nodes.new("ShaderNodeNormalMap")
    normal.location = (-330, -240)
    links.new(textures["normal"].outputs["Color"], normal.inputs["Color"])
    links.new(normal.outputs["Normal"], shader.inputs["Normal"])
    return surface


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    LIBRARY.parent.mkdir(exist_ok=True)
    (ROOT / "exports").mkdir(exist_ok=True)
    catalog = []
    for index, (asset_id, label, description, generator) in enumerate((
        ("cast-concrete", "Cast Concrete", "Neutral concrete with mottling and small pores.", concrete),
        ("oiled-wood", "Oiled Wood", "Warm wood with directional grain and a low sheen.", wood),
        ("brushed-steel", "Brushed Steel", "Cool metal with directional roughness variation.", steel),
    )):
        paths = maps(asset_id, generator, 17 + index)
        surface = material(asset_id, label, description, paths)
        bpy.ops.mesh.primitive_plane_add(size=2)
        swatch = bpy.context.object
        swatch.name = f"{label} Sample"
        swatch.data.materials.append(surface)
        export = ROOT / "exports" / f"{asset_id}.glb"
        bpy.ops.export_scene.gltf(filepath=str(export), use_selection=True, export_tangents=True)
        swatch.location.x = (index - 1) * 2.4
        catalog.append({
            "id": asset_id, "kind": "pbr_material", "label": label, "description": description,
            "blender": {"path": LIBRARY.relative_to(ROOT).as_posix(), "material": label},
            "glb": export.relative_to(ROOT).as_posix(),
            "maps": paths, "resolution_px": [SIZE, SIZE], "tileable": True,
        })

    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                area.spaces.active.shading.type = "MATERIAL"
                area.spaces.active.region_3d.view_distance = 10
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(LIBRARY))
    manifest = {
        "schema_version": 1,
        "library": "game-pbr-materials",
        "license": "MIT",
        "authoring": {"application": "Blender", "version": "4.5 LTS"},
        "normal_convention": "tangent-space OpenGL (+Y)",
        "roughness_metallic_channels": {"R": "1.0", "G": "roughness", "B": "metallic"},
        "assets": catalog,
    }
    (ROOT / "catalog.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
