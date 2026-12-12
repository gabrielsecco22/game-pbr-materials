# Game PBR Materials

Three original tileable PBR surface materials for 3D games. Each surface includes
editable Blender nodes, 512 × 512 PNG maps and an example GLB with embedded maps.

![Concrete, wood and steel shader spheres rendered in Blender](preview.png)

| Material | Map folder | Example GLB |
| --- | --- | --- |
| Cast Concrete | [PNG maps](textures/cast-concrete) | [Concrete sample](exports/cast-concrete.glb) |
| Oiled Wood | [PNG maps](textures/oiled-wood) | [Wood sample](exports/oiled-wood.glb) |
| Brushed Steel | [PNG maps](textures/brushed-steel) | [Steel sample](exports/brushed-steel.glb) |

## Use in Blender

Open [surface-materials.blend](library/surface-materials.blend) for sample planes
and editable Principled BSDF node graphs. The images are packed into the
Blender file. To reuse the materials, add this repository's `library/` folder
under **Preferences → File Paths → Asset Libraries**, then drag a material from
the Asset Browser onto a UV-mapped mesh.

## Use the PNG maps in your engine

| Map | Color space | Wiring |
| --- | --- | --- |
| `base_color.png` | sRGB | Base color |
| `normal.png` | Linear / Non-Color | Tangent-space normal, OpenGL (+Y). Flip the green channel if your import path expects −Y. |
| `roughness_metallic.png` | Linear / Non-Color | G = roughness, B = metallic, R = 1.0 (unused). |

Set the sampler to repeat. For an engine shader that expects smoothness, use
`1 − roughness`. The source textures use the glTF metallic-roughness
packing convention.

The GLBs are UV-mapped 2 m sample planes. Import them to check how the embedded
PBR maps look in an engine, or wire the PNG maps into the engine's own material
system.

## Use from an agent or tool

Read [catalog.json](catalog.json) at the repository root for stable IDs, Blender
material names, relative file paths, color spaces, resolution and channel
conventions. Pin the Git tag or commit used to resolve the paths in a build.
The published GLBs and PNGs can be imported directly.

## Rebuild

From the repository root with Blender 4.5 LTS and its bundled Python/NumPy:

```sh
blender --background --factory-startup --python-exit-code 1 --python tools/build.py
```

See [Game 3D Models](https://github.com/gabrielsecco22/game-3d-models) for
modular meshes to use with these materials.

The materials, texture maps, scripts and preview in this repository are licensed
under [MIT](LICENSE).
