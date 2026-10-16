# 3D asset pipeline

Rebuild with `scripts/assets/fetch_models.sh` (needs network + `npx`). Budget per organ (SPEC §8.2):
≤ 150 k triangles, ≤ 8 MB.

| Model | Source file (HRA, `main` branch, fetched 2026-10-16) | Processing | Result |
|---|---|---|---|
| `heart.glb` | `VH_Male/v1.2/VH_M_Heart.glb` (14 meshes, 164 k tris) | weld, simplify 0.6 / err 0.002, prune, quantize | 99 k tris, 1.6 MB |
| `lungs.glb` | `VH_Male/v1.4/3d-vh-m-lung.glb` (58 meshes, 225 k) | weld, simplify 0.4 / 0.01, prune, quantize | 126 k, 5.3 MB |
| `brain.glb` | `VH_Male/v1.2/Allen_M_Brain.glb` (283 meshes, 656 k) | weld, simplify 0.2 / 0.03, prune, quantize | 133 k, 2.2 MB |
| `liver.glb` | `VH_Male/v1.2/VH_M_Liver.glb` (26 meshes, 60 k) | weld, prune, quantize | 60 k, 0.9 MB |
| `kidney.glb` | `VH_Male/v1.2/VH_M_Kidney_L.glb` (22 meshes, 84 k) | weld, prune, quantize | 84 k, 1.2 MB |

All from the Human Reference Atlas 3D Reference Object Library, HuBMAP Consortium, CC BY 4.0.
Mesh (node) names are kept; `content/parts/*/*.json` map them to parts via `meshNames`.
`gltf-transform` = `@gltf-transform/cli` 4.5.1.

**Arm muscles:** not in the HRA. The Z-Anatomy source (CC BY-SA 4.0) is a Blender template and
Blender isn't installed, so v1 uses the spec's **placeholder mode**: procedural primitives with
meshes named `arm_deltoid`, `arm_biceps_brachii`, `arm_brachialis`, `arm_triceps_brachii`,
`arm_humerus`. To replace it: open `Z-Anatomy.zip` in Blender, select those four muscles plus the
humerus, export GLB with object names, save as `arm.glb`, and update `meshNames` in
`content/parts/arm/*.json`. The export stays CC BY-SA 4.0.
