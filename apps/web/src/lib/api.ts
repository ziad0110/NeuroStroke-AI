export type Study = {
  id: string;
  project_id: string;
  study_code: string;
  subject_code: string;
  is_demo: boolean;
  qc_status: string;
  created_at: string;
  sequences: string[];
};
export type Account = {
  id: string;
  display_name: string;
  projects: { id: string; name: string; role: string }[];
};
export type Model = {
  id: string;
  project_id: string;
  name: string;
  version: string;
  adapter: string;
  required_sequences: string[];
  weights_available: boolean;
};
export type Geometry = {
  shape: number[];
  spacing: number[];
  affine: number[][];
  orientation: string;
  units: string;
};
export type Manifest = {
  study: Study;
  aligned: boolean;
  volumes: { sequence: string; url: string; geometry: Geometry }[];
  mask: { url: string; source: string } | null;
  measurement: {
    pipeline_version: string;
    source: string;
    mask_sha256: string;
    voxel_count: number;
    volume_ml: number;
    components: number;
    bbox_voxel_inclusive: number[][] | null;
    centroid_world_mm: number[] | null;
    slice_distribution_axial_voxel_axis_2: number[];
  } | null;
  trustmap: { available: boolean; reason: string };
  warnings: string[];
};
export type Job = {
  job_id: string;
  status: string;
  status_message?: string;
  error_code?: string;
  is_demo: boolean;
};
export type Timeline = {
  id: string;
  kind: string;
  detail: Record<string, unknown>;
  created_at: string;
};
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    credentials: 'same-origin',
    cache: 'no-store',
    ...init,
    headers:
      init?.body instanceof FormData
        ? init.headers
        : { 'Content-Type': 'application/json', ...init?.headers },
  });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      message = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* proxy may return no JSON */
    }
    throw new ApiError(response.status, message);
  }
  return response.json();
}
export function downloadEvidence(
  manifest: Manifest,
  preview: Record<string, unknown> | null = null,
) {
  const content = {
    title: 'NeuroStroke AI — Research evidence record',
    exported_at: new Date().toISOString(),
    warning: 'Research Use Only — Not for Clinical Diagnosis or Treatment Decisions',
    study: manifest.study,
    is_synthetic: manifest.study.is_demo,
    geometry: manifest.volumes.map((v) => ({ sequence: v.sequence, geometry: v.geometry })),
    measurement: manifest.measurement,
    trustmap: manifest.trustmap,
    ai_prediction: null,
    perturbation_preview: preview,
  };
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(content, null, 2)], { type: 'application/json' }),
  );
  const a = document.createElement('a');
  a.href = url;
  a.download = `${manifest.study.study_code}-evidence.json`;
  a.click();
  URL.revokeObjectURL(url);
}
