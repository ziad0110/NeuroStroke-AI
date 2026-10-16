"""Validate the downloaded GLB and derive a display-only surface for NiiVue.

Run in an isolated tool environment; no production dependencies are changed:
uv run --no-project --python 3.12 --with trimesh==5.1.1 --with DracoPy==2.2.0 --with numpy==2.5.4 python scripts/prepare-anatomy-reference.py
"""

import hashlib
import importlib.metadata
import json
import struct
from collections import Counter
from pathlib import Path

import numpy as np
import trimesh


def main():
    folder = (
        Path(__file__).resolve().parents[1] / "assets" / "anatomy" / "z-anatomy-brain"
    )
    source_file = folder / "brain.glb"
    record_file = folder / "SOURCE.json"
    record = json.loads(record_file.read_text(encoding="utf-8"))
    expected = next(f["sha256"] for f in record["files"] if f["path"] == "brain.glb")
    body = source_file.read_bytes()
    if hashlib.sha256(body).hexdigest() != expected:
        raise ValueError(
            "Source model checksum changed; review provenance before processing"
        )
    magic, version, length = struct.unpack_from("<4sII", body)
    if magic != b"glTF" or version != 2 or length != len(body):
        raise ValueError("Invalid binary glTF header")
    json_length, chunk_type = struct.unpack_from("<II", body, 12)
    if chunk_type != 0x4E4F534A:
        raise ValueError("Invalid glTF JSON chunk")
    doc = json.loads(body[20 : 20 + json_length])
    if any("uri" in buffer for buffer in doc.get("buffers", [])):
        raise ValueError("Only self-contained buffers are accepted")
    if any(
        "uri" in image and not image["uri"].startswith("data:")
        for image in doc.get("images", [])
    ):
        raise ValueError("External textures need a separate provenance review")
    categories = {
        node["name"]: node.get("extras", {}).get("bx_cat") for node in doc["nodes"]
    }
    scene = trimesh.load(source_file, force="scene", process=False)
    parent = {child: ancestor for ancestor, child, _ in scene.graph.to_edgelist()}
    keep = {"cortex", "cerebellum", "brainstem"}
    selected = []
    selected_counts = Counter()
    total_vertices = total_faces = 0
    for name in scene.graph.nodes_geometry:
        matrix, geometry_name = scene.graph[name]
        mesh = scene.geometry[geometry_name]
        vertices, faces = np.asarray(mesh.vertices), np.asarray(mesh.faces)
        if not np.isfinite(vertices).all() or not np.isfinite(matrix).all():
            raise ValueError(f"Non-finite geometry in {name}")
        if faces.ndim != 2 or faces.shape[1] != 3 or not len(faces):
            raise ValueError(f"Expected indexed triangles in {name}")
        if int(faces.min()) < 0 or int(faces.max()) >= len(vertices):
            raise ValueError(f"Invalid face indices in {name}")
        total_vertices += len(vertices)
        total_faces += len(faces)
        ancestor, visited = name, set()
        while ancestor not in categories and ancestor in parent:
            if ancestor in visited:
                raise ValueError("Cycle in the scene hierarchy")
            visited.add(ancestor)
            ancestor = parent[ancestor]
        category = categories.get(ancestor)
        if category in keep:
            transformed = mesh.copy()
            transformed.apply_transform(matrix)
            selected.append(transformed)
            selected_counts[category] += 1
    if set(selected_counts) != keep:
        raise ValueError("Cortex, cerebellum and brainstem must all be present")
    surface = trimesh.util.concatenate(selected)
    source_center = surface.bounds.mean(axis=0)
    # glTF Y-up metres -> centred Z-up display millimetres. This is NOT MRI registration.
    rotation = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], dtype=float)
    transform = np.eye(4)
    transform[:3, :3] = 1000 * rotation
    transform[:3, 3] = -(1000 * rotation @ source_center)
    surface.apply_transform(transform)
    # A neutral display material; upstream geometry remains untouched in brain.glb.
    surface.visual = trimesh.visual.ColorVisuals(
        mesh=surface, vertex_colors=[154, 188, 212, 255]
    )
    derived = folder / "brain-surface.ply"
    exported = trimesh.exchange.ply.export_ply(surface, encoding="binary_little_endian")
    derived.write_bytes(exported)
    roundtrip = trimesh.load(derived, force="mesh", process=False)
    if (
        len(roundtrip.faces) != len(surface.faces)
        or not np.isfinite(roundtrip.vertices).all()
    ):
        raise ValueError("Surface round-trip validation failed")
    if not np.allclose(roundtrip.bounds, surface.bounds, atol=1e-3):
        raise ValueError("Surface round-trip bounds mismatch")
    record["verification"].update(
        {
            "geometry_decode_validated": True,
            "decoded_geometry_count": len(scene.geometry),
            "decoded_vertices": total_vertices,
            "decoded_triangles": total_faces,
            "source_scene_bounds_metres": scene.bounds.tolist(),
            "validator_tool_versions": {
                p: importlib.metadata.version(p)
                for p in ("trimesh", "DracoPy", "numpy")
            },
        }
    )
    record["derived_surface"] = {
        "path": derived.name,
        "license": "CC-BY-SA-4.0",
        "sha256": hashlib.sha256(exported).hexdigest(),
        "bytes": len(exported),
        "triangles": len(surface.faces),
        "vertices": len(surface.vertices),
        "selected_primitives_by_category": dict(selected_counts),
        "source_to_display_affine": transform.tolist(),
        "display_units": "mm",
        "display_axes": "Z-up; anatomical left/right and RAS/MNI correspondence NOT independently verified",
        "bounds_mm": surface.bounds.tolist(),
        "changes": "Select cortex/cerebellum/brainstem, bake source node transforms, centre, convert Y-up metres to Z-up display mm, merge and assign neutral vertex colour. No smoothing, decimation or synthetic lesion.",
        "registered_to_any_study": False,
        "roundtrip_geometry_validated": True,
    }
    record_file.write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "geometry_verified": record["verification"],
                "derived_surface": record["derived_surface"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
