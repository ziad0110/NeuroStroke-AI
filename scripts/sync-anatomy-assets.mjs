import { readFile, writeFile, mkdir, copyFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const taskRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const source = path.join(taskRoot, 'assets/anatomy/z-anatomy-brain');
const destination = path.join(taskRoot, 'apps/web/public/anatomy');
const provenance = JSON.parse(await readFile(path.join(source, 'SOURCE.json'), 'utf8'));
const derivative = provenance.derived_surface;
const bytes = await readFile(path.join(source, 'brain-surface.ply'));
const sha256 = createHash('sha256').update(bytes).digest('hex');
if (sha256 !== derivative.sha256 || bytes.length !== derivative.bytes) {
  throw new Error('Anatomical reference checksum mismatch. Rebuild/review the source asset.');
}
if (provenance.license !== 'CC-BY-SA-4.0' || derivative.registered_to_any_study !== false) {
  throw new Error(
    'Anatomical reference must retain its licence and remain unregistered to studies.',
  );
}
await mkdir(destination, { recursive: true });
const meshName = `brain-surface-${sha256.slice(0, 12)}.ply`;
await writeFile(path.join(destination, meshName), bytes);
for (const name of ['ATTRIBUTION.md', 'LICENSE-CC-BY-SA-4.0.txt', 'UPSTREAM-LICENSE.txt']) {
  await copyFile(path.join(source, name), path.join(destination, name));
}
await writeFile(
  path.join(destination, 'reference.json'),
  JSON.stringify(
    {
      id: 'z-anatomy-brain',
      name: 'Z-Anatomy / BodyParts3D',
      mesh_url: `/anatomy/${meshName}`,
      sha256,
      bytes: bytes.length,
      licence: provenance.license,
      licence_url: provenance.license_url,
      source_url: `${provenance.repository}/tree/${provenance.revision}`,
      source_revision: provenance.revision,
      attribution: 'Z-Anatomy contributors · BodyParts3D / DBCLS · Brain Project / Itay Inbar',
      vertices: derivative.vertices,
      triangles: derivative.triangles,
      categories: ['cortex', 'cerebellum', 'brainstem'],
      registered_to_study: false,
      used_for_measurements: false,
    },
    null,
    2,
  ) + '\n',
);
process.stdout.write(
  `Verified and packaged anatomical reference (${(bytes.length / 1024 ** 2).toFixed(2)} MiB).\n`,
);

const mniSource = path.join(taskRoot, 'assets/anatomy/mni-icbm152-2009c');
const mni = JSON.parse(await readFile(path.join(mniSource, 'SOURCE.json'), 'utf8'));
const volume = await readFile(path.join(mniSource, 't1-brain.nii.gz'));
const licence = await readFile(path.join(mniSource, 'COPYING.txt'));
const volumeSha = createHash('sha256').update(volume).digest('hex');
if (
  volumeSha !== mni.derivative.sha256 ||
  volume.length !== mni.derivative.bytes ||
  createHash('sha256').update(licence).digest('hex') !== mni.licence_sha256 ||
  mni.derivative.registered_to_study !== false ||
  mni.derivative.used_for_measurements !== false
) {
  throw new Error('MRI reference provenance check failed');
}
const volumeName = `mni-t1-brain-${volumeSha.slice(0, 12)}.nii.gz`;
await writeFile(path.join(destination, volumeName), volume);
await writeFile(path.join(destination, 'MNI-COPYING.txt'), licence);
await writeFile(
  path.join(destination, 'mni-reference.json'),
  JSON.stringify(
    {
      id: mni.id,
      volume_url: `/anatomy/${volumeName}`,
      sha256: volumeSha,
      bytes: volume.length,
      source_url: mni.source_url,
      source_archive_sha256: mni.archive_sha256,
      shape: mni.derivative.shape,
      spacing_mm: mni.derivative.spacing_mm,
      affine: mni.derivative.affine,
      window: mni.derivative.window,
      registered_to_study: false,
      used_for_measurements: false,
    },
    null,
    2,
  ) + '\n',
);
process.stdout.write(
  `Verified and packaged McGill MRI reference (${(volume.length / 1024 ** 2).toFixed(2)} MiB).\n`,
);
