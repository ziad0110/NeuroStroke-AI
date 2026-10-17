"""Private, resource-limited parser process. No network or model execution."""

import json
from pathlib import Path
import sys

from .isolation import restrict_process


def main():
    source, destination, memory, timeout = sys.argv[1:]
    try:
        restrict_process(int(memory), int(timeout))
    except OSError:
        print(json.dumps({"error": "Validation isolation is unavailable", "unavailable": True}))
        return 2
    from .imaging import gzip_image, validate_nifti

    try:
        image, geometry = validate_nifti(Path(source).read_bytes())
        folder = Path(destination)
        (folder / "validated.nii.gz").write_bytes(gzip_image(image))
        (folder / "geometry.json").write_text(json.dumps(geometry, allow_nan=False), encoding="utf-8")
        print(json.dumps({"status": "validated"}))
        return 0
    except ValueError as exc:
        print(json.dumps({"error": str(exc)[:256]}))
    except Exception:
        print(json.dumps({"error": "Invalid, truncated or unsupported NIfTI volume"}))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
