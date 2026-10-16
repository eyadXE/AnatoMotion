#!/usr/bin/env bash
# Rebuild frontend/public/content/models/*.glb from the HRA 3D Reference Object Library.
# Source: github.com/hubmapconsortium/ccf-3d-reference-object-library (CC BY 4.0).
# Needs network + npx. Output is committed, so this only runs when updating models.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT="$ROOT/frontend/public/content/models"
SRC="https://raw.githubusercontent.com/hubmapconsortium/ccf-3d-reference-object-library/main"
G="npx -y @gltf-transform/cli@4"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

# name | source file | simplify ratio | simplify error (1 = no simplification)
while read -r name file ratio err; do
  echo "==> $name ($file)"
  curl -fsSL -o "$TMP/$name.src.glb" "$SRC/$file"
  $G weld "$TMP/$name.src.glb" "$TMP/$name.1.glb" >/dev/null
  if [[ "$ratio" != 1 ]]; then
    $G simplify "$TMP/$name.1.glb" "$TMP/$name.2.glb" --ratio "$ratio" --error "$err" >/dev/null
  else
    cp "$TMP/$name.1.glb" "$TMP/$name.2.glb"
  fi
  $G prune "$TMP/$name.2.glb" "$TMP/$name.3.glb" >/dev/null
  $G quantize "$TMP/$name.3.glb" "$OUT/$name.glb" >/dev/null
done <<'LIST'
heart  VH_Male/v1.2/VH_M_Heart.glb      0.6 0.002
lungs  VH_Male/v1.4/3d-vh-m-lung.glb    0.4 0.01
brain  VH_Male/v1.2/Allen_M_Brain.glb   0.2 0.03
liver  VH_Male/v1.2/VH_M_Liver.glb      1   0
kidney VH_Male/v1.2/VH_M_Kidney_L.glb   1   0
LIST
ls -la "$OUT"
