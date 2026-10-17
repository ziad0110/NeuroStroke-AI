# McGill / MNI MRI reference

`t1-brain.nii.gz` is a display derivative of the **ICBM152 nonlinear symmetric
2009c T1-weighted population-average template**, published by McGill / MNI. It
comes from human MRI and depicts normal population anatomy. It is not an
individual patient's MRI, a stroke example, a predicted lesion, or the analytic
phantom used in the application's integration tests.

- [Official description and citations](https://www.mcgill.ca/bic/software/tools-data-analysis/anatomical-mri/atlases/icbm152-non-linear-2009)
- [Original archive](https://www.bic.mni.mcgill.ca/~vfonov/icbm/2009/mni_icbm152_nlin_sym_09c_nifti.zip)
- [Copyright and permission, preserved verbatim](COPYING.txt)
- [Source archive, member and derivative checksums; processing record](SOURCE.json)

Copyright (C) 1993–2004 Louis Collins, McConnell Brain Imaging Centre, Montreal
Neurological Institute, McGill University. Attribute Fonov et al. (2009, 2011),
as requested by the publisher; publication links are in SOURCE.json.

The published brain mask removes nonbrain tissue. Intensities are linearly
quantized to uint8 for a small public display asset (about 1.6 MB). The original
193 × 229 × 193 grid, 1 mm spacing, RAS orientation and affine are retained. The
mask contains floating-point values close to zero and one; the reproducible
preparation script validates that tolerance. No interpolated detail, smoothing,
lesion or AI output is introduced. Display magnification cannot create detail
beyond the source resolution.

To reproduce, download the original archive to
`data/reference-downloads/mni_icbm152_nlin_sym_09c_nifti.zip`, then run:

```powershell
uv run --directory services/api python ../../scripts/prepare-mni-reference.py
node scripts/sync-anatomy-assets.mjs
```

The script requires the pinned archive SHA-256 before reading two named volume
members and COPYING; it never extracts arbitrary archive paths. Dev/build verify
the derivative and licence before copying them to the public anatomy directory.
The browser verifies the compressed volume SHA-256 before parsing it.

This template is **not registered** to uploaded studies or the independent
Z-Anatomy mesh. They are separate views. It is not a model input, prediction,
reference lesion mask, comparison case or clinical measurement source.
