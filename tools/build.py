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


def smoothstep(low, high, field):
    weight = np.clip((field - low) / (high - low), 0, 1)
    return weight * weight * (3 - 2 * weight)


def marine_paint(rng):
    """A chipped blue topcoat over red oxide primer and pitted steel."""
    # A shared periodic wear field keeps all three maps aligned at the seams.
    weather = noise(rng, 5, 5)
    pitting = noise(rng, 124, 124)
    grit = noise(rng, SIZE, SIZE)
    chips = (weather + .55 * noise(rng, 13, 13) + .33 * noise(rng, 29, 29)
             + .23 * noise(rng, 60, 60) + .16 * pitting + .085 * grit)
    exposed = smoothstep(.185, .224, chips)
    primer_loss = smoothstep(.243, .29, chips)
    rim = smoothstep(.128, .19, chips) - exposed
    bare_metal = smoothstep(.49, .61, chips + .17 * pitting)

    staining = noise(rng, 65, 4) * .055 + weather * .05
    coat = color((.16, .415, .46), staining + .035 * grit + .14 * rim)
    primer = color((.39, .152, .083), .09 * pitting + .055 * grit)
    patina = noise(rng, 25, 25) * .35 + .28 * pitting + .2 * grit
    oxide = color((.55, .273, .111), patina - .14 * chips)
    steel = color((.52, .49, .445), .18 * grit + .12 * pitting)
    base = coat + (primer - coat) * exposed[:, :, None]
    base += (oxide - base) * primer_loss[:, :, None]
    base += (steel - base) * bare_metal[:, :, None]
    roughness = .43 + .1 * weather + .09 * grit + .38 * exposed - .41 * bare_metal
    height = (.012 * grit + .048 * rim - .078 * exposed - .045 * primer_loss
              + exposed * (.07 * grit + .13 * pitting) - .025 * bare_metal)
    return base, roughness, bare_metal, height


def diamond_plate(rng):
    """Rolled steel deck plate with worn treads and rust in the recesses."""
    # An even grid keeps the alternating diagonals continuous across tiles.
    y, x = np.indices((SIZE, SIZE)) * (8 / SIZE)
    direction = 1 - 2 * ((np.floor(x) + np.floor(y)) % 2)
    x, y = x % 1 - .5, (y % 1 - .5) * direction
    along, across = np.abs(x + y), np.abs(x - y)
    radius = ((along / .78) ** 1.5 + (across / .205) ** 1.5) ** (1 / 1.5)
    grain = noise(rng, SIZE, SIZE)
    pits = noise(rng, 163, 163)
    radius += .038 * pits + .016 * grain
    bevel = 1 - smoothstep(.57, 1.04, radius)
    crown = 1 - smoothstep(.02, .82, radius)
    foot = smoothstep(.77, 1, radius) - smoothstep(1, 1.24, radius)

    # Shoes polish the high spots, while water gathers around each tread.
    scale = noise(rng, 6, 6) + .55 * noise(rng, 23, 23)
    scuffs = noise(rng, 26, 300)
    wear = smoothstep(.24, .83, bevel - .58 * scale + .28 * scuffs + .25 * pits)
    corrosion = (.48 * scale + .45 * noise(rng, 53, 53) + .36 * pits
                 + .17 * grain + .23 * foot - .42 * bevel)
    rust = smoothstep(.29, .4, corrosion)
    tarnish = smoothstep(.13, .4, corrosion)
    metal = color((.47, .515, .55), -.12 * scale + .07 * grain - .13 * tarnish)
    polish = color((.735, .75, .76), .085 * scuffs + .04 * grain)
    oxide = color((.43, .215, .1), .04 * grain)
    oxide *= (1 + .52 * pits - .32 * scale + .39 * grain)[:, :, None]
    base = metal + (polish - metal) * wear[:, :, None]
    base += (oxide - base) * rust[:, :, None]
    roughness = .51 + .14 * scale + .06 * scuffs + .06 * grain - .23 * wear + .26 * rust
    height = (.45 * bevel + .085 * crown + .043 * pits + .021 * grain
              + .009 * scuffs - .036 * foot + rust * (.11 * pits + .057 * grain - .055))
    return base, roughness, 1 - rust, height


def tidal_sand(rng):
    """Damp intertidal sand with branching ripples and shell fragments."""
    y, x = np.indices((SIZE, SIZE)) / SIZE
    tau = 2 * np.pi
    # Two wave trains meet at a shallow angle, splitting some of the crests.
    warp = (.83 * noise(rng, 4, 3) + .39 * noise(rng, 7, 5)
            + .095 * noise(rng, 16, 12) + .022 * noise(rng, 37, 31))
    phase = tau * (x + 11 * y + warp)
    cross = phase + tau * (2 * y - x + .39 * noise(rng, 3, 3))
    mix = np.clip(.23 + 1.26 * noise(rng, 4, 3), 0, .9)
    wave = (1 - mix) * np.cos(phase) + mix * np.cos(cross)
    shoulder = (1 - mix) * np.sin(phase) + mix * np.sin(cross)
    ripple = wave + .39 * wave ** 2 + .27 * wave * shoulder

    # Water retained between ripples darkens the sand and softens its grain.
    drift = noise(rng, 5, 5)
    silt = noise(rng, 21, 28)
    coarse = noise(rng, 165, 165)
    grit = noise(rng, SIZE, SIZE)
    wet = np.clip(.41 - .31 * wave + .53 * drift + .19 * silt + .10 * coarse, 0, 1)
    minerals = .19 * grit + .12 * coarse - .18 * (grit + .27 * coarse > .475)
    base = color((.765, .654, .513), minerals + .045 * silt + .053 * drift)
    base -= wet[:, :, None] * (.21, .191, .143)
    roughness = .81 - .35 * wet + .12 * grit + .08 * coarse
    height = (.40 + .19 * drift) * ripple + .1 * silt + .18 * drift
    height += (.059 * grit + .044 * coarse) * (1 - .44 * wet)

    # Scatter irregular shell chips, wrapping each footprint over tile edges.
    dy, dx = np.mgrid[-6:7, -6:7]
    for row, col in rng.integers(0, SIZE, size=(310, 2)):
        if rng.random() > .28 + wet[row, col]:
            continue
        angle = rng.uniform(0, tau)
        radius = 1.15 + 3.9 * rng.random() ** 3
        u = (dx * np.cos(angle) + dy * np.sin(angle)) / radius
        v = (dy * np.cos(angle) - dx * np.sin(angle)) / (radius * rng.uniform(.32, .76))
        patch = ((row + dy) % SIZE, (col + dx) % SIZE)
        edge = np.maximum(np.hypot(u, v), np.abs(v) - .31 * u + .26)
        mask = np.clip(.5 + radius * (1 - edge + .28 * grit[patch]), 0, 1)
        shell = np.array((.95, .904, .8)) - rng.random() ** 2 * np.array((.17, .29, .33))
        base[patch] += (shell - base[patch]) * mask[:, :, None]
        roughness[patch] += (.42 - roughness[patch]) * mask
        height[patch] += mask * (.098 - .043 * v)

    return base, roughness, 0, height


def safety_canvas(rng):
    """Orange nylon ripstop with alternating warp and weft and heavier grid yarns."""
    # Slight lateral wander keeps the 64 threads aligned across tile boundaries.
    t = np.arange(SIZE) / SIZE
    x = 64 * t[None, :] + .16 * noise(rng, 10, 7) + .07 * noise(rng, 41, 12)
    y = 64 * t[:, None] + .16 * noise(rng, 7, 10) + .07 * noise(rng, 12, 41)

    def yarn(across, along):
        # Every eighth yarn is thicker to form a reinforcing grid.
        rib = np.cos(np.pi * across / 8) ** 48
        crown = np.cos(np.pi * across) ** 2
        strand = np.sin(2 * np.pi * (3 * across + .125 * along))
        return (.62 + .14 * rib) * crown + .06 * rib + .04 * strand, rib

    warp, warp_rib = yarn(x, y)
    weft, weft_rib = yarn(y, -x)
    crimp = .45 * np.cos(np.pi * x) * np.cos(np.pi * y)
    warp += crimp
    weft -= crimp
    top = np.clip(.5 + 3 * (warp - weft), 0, 1)
    rib = top * warp_rib + (1 - top) * weft_rib
    relief = np.maximum(warp, weft)

    dye = noise(rng, 6, 6) + .5 * noise(rng, 14, 14)
    fibers = top * noise(rng, 240, 14) + (1 - top) * noise(rng, 14, 240)
    variation = .05 * dye + .07 * fibers + .08 * (relief - .7) + .025 * rib
    base = color((.916, .336, .09), .55 * variation)
    base[:, :, 1] += .45 * variation + .045 * (top - .5) + .055 * dye
    roughness = .63 - .13 * relief - .05 * rib + .14 * fibers + .04 * dye
    return base, roughness, 0, .16 * relief + .022 * fibers


def hull_coating(rng):
    """Worn antifouling paint, salt deposits and an olive tide mark at mid-height."""
    # Distance below a wandering waterline. All bands fade before the vertical wrap.
    y = np.arange(SIZE)[:, None] / SIZE
    waterline = .45 + .043 * noise(rng, 6, 1) + .016 * noise(rng, 18, 1)
    depth = y - waterline - .005 * noise(rng, 71, 1)
    wash = 1 - smoothstep(.03, .27, np.abs(depth))
    damp = smoothstep(-.005, .018, depth) * (1 - smoothstep(.09, .42, depth))
    weather = noise(rng, 7, 5)
    streaks = noise(rng, 94, 4) + .55 * noise(rng, 210, 7)
    grit = noise(rng, SIZE, SIZE)
    pits = noise(rng, 123, 127)
    scuff = noise(rng, 19, 86)
    pigment = .108 * weather + .033 * streaks + .018 * scuff + .042 * grit
    base = color((.531, .146, .149), pigment)
    base += (wash - damp)[..., None] * np.array((.055, .039, .023))
    base -= damp[..., None] * np.array((.066, .022, .015))

    # Expose warm primer around recessed, pitted patches of steel.
    wear = (.63 * noise(rng, 12, 10) + .44 * noise(rng, 24, 26) +
            .28 * noise(rng, 47, 50) + .21 * noise(rng, 92, 89) + .075 * grit)
    wear += .19 * wash + .09 * scuff
    flake = smoothstep(.397, .432, wear)
    lip = smoothstep(.36, .395, wear) - flake
    metal = smoothstep(.497, .541, wear + .07 * pits)
    primer = color((.61, .356, .215), .14 * pits + .11 * grit)
    steel = color((.433, .442, .413), .21 * pits + .18 * grit)

    # Rust washes down from the chips. Each pass doubles the exponential tail.
    runoff = flake
    for distance in (1, 2, 4, 8, 16, 32, 64):
        decay = .93 ** distance
        runoff = (runoff + decay * np.roll(runoff, distance, axis=0)) / (1 + decay)
    stain = np.sqrt(runoff) * (.78 + .86 * streaks)
    base -= stain[..., None] * np.array((.201, .063, .084))
    base += .083 * lip[..., None]
    base += (primer - base) * flake[..., None]
    base += (steel - base) * metal[..., None]

    # A dry crust lies above the wet growth. Both break up into smaller islands.
    bloom = (.54 * noise(rng, 8, 11) + .41 * noise(rng, 21, 27) +
             .28 * noise(rng, 45, 45) + .23 * pits + .14 * grit)
    salt = .77 * smoothstep(.06, .32, .21 - .53 * bloom + .19 * grit - 12 * np.abs(depth + .046))
    density = bloom + .21 - 4.6 * np.abs(depth - .034)
    algae = smoothstep(-.124, .037, density)
    tips = smoothstep(.075, .53, density + .17 * pits + .06 * grit)
    growth = color((.161, .192, .101), .094 * pits + .109 * grit + .053 * streaks)
    growth += tips[..., None] * np.array((.251, .205, .082))
    base += (np.array((.731, .635, .481)) - base) * salt[..., None]
    base += (growth - base) * algae[..., None]
    metal *= (1 - salt) * (1 - algae)
    rough = .53 + .095 * weather + .072 * streaks + .087 * grit - .16 * damp
    rough += .19 * flake + .09 * stain - .26 * metal + .14 * salt
    rough += (.32 + .21 * pits + .12 * grit - rough) * algae
    height = (.019 * grit + .027 * pits + .025 * scuff + .033 * lip - .086 * flake
              + (.088 * pits - .039) * metal + .047 * salt
              + (.081 + .094 * pits + .053 * grit) * algae + .057 * tips)
    return np.clip(base, 0, 1), np.clip(rough, 0, 1), metal, height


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
        tex.image.packed_files[0].filepath = "//../" + info["path"]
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
    with bpy.context.temp_override(id=surface):
        bpy.ops.ed.lib_id_load_custom_preview(filepath=str(ROOT / paths["base_color"]["path"]))
    return surface


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    LIBRARY.parent.mkdir(exist_ok=True)
    (ROOT / "exports").mkdir(exist_ok=True)
    catalog = []
    surfaces = (
        ("cast-concrete", "Cast Concrete", "Neutral concrete with mottling and small pores.", concrete),
        ("oiled-wood", "Oiled Wood", "Warm wood with directional grain and a low sheen.", wood),
        ("brushed-steel", "Brushed Steel", "Cool metal with directional roughness variation.", steel),
        ("weathered-marine-paint", "Weathered Marine Paint",
         "Chipped blue paint, red primer, pitted rust and exposed steel.", marine_paint),
        ("diamond-plate", "Diamond Plate",
         "Raised steel treads with polished crowns and traces of rust.", diamond_plate),
        ("tidal-sand", "Tidal Sand",
         "Intertidal ripples with damp troughs and shell fragments.", tidal_sand),
        ("safety-canvas", "Safety Canvas",
         "Orange ripstop nylon with a woven reinforcement grid.", safety_canvas),
        ("hull-coating", "Hull Coating",
         "Worn red hull paint with salt deposits and algae along the waterline.", hull_coating),
    )
    for index, (asset_id, label, description, generator) in enumerate(surfaces):
        paths = maps(asset_id, generator, 17 + index)
        surface = material(asset_id, label, description, paths)
        bpy.ops.mesh.primitive_plane_add(size=2)
        swatch = bpy.context.object
        swatch.name = f"{label} Sample"
        swatch.data.materials.append(surface)
        export = ROOT / "exports" / f"{asset_id}.glb"
        bpy.ops.export_scene.gltf(filepath=str(export), use_selection=True, export_tangents=True)
        row, column = divmod(index, 4)
        swatch.location = ((column - 1.5) * 2.4, (.5 - row) * 2.4, 0)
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
                view = area.spaces.active.region_3d
                view.view_distance = 13
                view.view_rotation = (1, 0, 0, 0)
                view.view_perspective = "ORTHO"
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
