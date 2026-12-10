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
  has_password: boolean;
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
  status: 'draft' | 'ready' | 'disabled';
  weights_sha256: string | null;
  weights_bytes: number;
  source_revision: string | null;
  profile: Record<string, unknown>;
  environment: Record<string, string>;
  is_demo: boolean;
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
  mask: { id: string; url: string; source: string } | null;
  prediction: {
    id: string;
    source: string;
    mask_asset_id: string | null;
    provenance: Record<string, unknown>;
  } | null;
  annotation_version: {
    id: string;
    annotation_id: string;
    number: number;
    status: string;
    method: string;
    author_id: string;
  } | null;
  workflow: { saved_report_count: number };
  probability: { url: string; semantics: string } | null;
  readiness: Readiness;
  measurement: {
    pipeline_version: string;
    source: string;
    mask_sha256: string;
    mask_asset_id: string;
    voxel_count: number;
    volume_ml: number;
    components: number;
    bbox_voxel_inclusive: number[][] | null;
    centroid_world_mm: number[] | null;
    slice_distribution_axial_voxel_axis_2: number[];
  } | null;
  trustmap: {
    available: boolean;
    reason: string;
    method?: string | null;
    limitations?: string | null;
    run_id?: string | null;
    temperature?: number | null;
    ece?: number | null;
    mce?: number | null;
    brier_score?: number | null;
    reliability_diagram?: ReliabilityBin[];
    compartments?: CompartmentBreakdown | null;
    surrogate_binary_input?: boolean;
    uncertainty_url?: string | null;
  };
  warnings: string[];
};
export type Job = {
  job_id: string;
  status: string;
  status_message?: string;
  error_code?: string;
  is_demo: boolean;
  model_version_id: string;
  model_name: string;
  model_version: string;
  prediction_id: string | null;
  attempts: number;
  created_at: string;
};
export type Readiness = {
  file_validation: string;
  model_ready: boolean;
  aligned: boolean;
  reasons: string[];
  missing_sequences: string[];
  required_sequences: string[];
  acquisition_quality_verified: false;
};
export type Prediction = {
  id: string;
  source: string;
  mask_asset_id: string | null;
  probability_asset_id: string | null;
  provenance: Record<string, unknown>;
  inference_job_id: string;
  created_at: string;
};
export type Timeline = {
  id: string;
  kind: string;
  detail: Record<string, unknown>;
  created_at: string;
};
export type PreprocessingRun = {
  id: string;
  project_id: string;
  study_id: string;
  sequence: string;
  pipeline_name: string;
  pipeline_version: string;
  config: {
    resample?: boolean;
    target_spacing?: number[];
    skull_strip?: boolean;
    intensity_norm?: string;
  };
  inverse_transform_metadata: {
    pipeline_version: string;
    native_shape: number[];
    native_spacing: number[];
    native_affine: number[][];
    preprocessed_shape: number[];
    preprocessed_spacing: number[];
    preprocessed_affine: number[][];
    zoom_factors: number[];
    inverse_zoom_factors: number[];
    forward_matrix_voxel: number[][];
    inverse_matrix_voxel: number[][];
    roundtrip_max_corner_error_mm: number;
    inverse_transform_verified: boolean;
  };
  qc_metrics: {
    pipeline_version: string;
    config: Record<string, unknown>;
    native_stats: { min: number; max: number; mean: number; std: number };
    preprocessed_stats: { min: number; max: number; mean: number; std: number };
    brain_mask_voxels: number | null;
    brain_volume_ml: number | null;
    roundtrip_corner_error_mm: number;
    verified_inverse_ready?: boolean;
  };
  status: string;
  created_by: string;
  created_at: string;
  input_asset_id: string;
  output_asset_id: string;
  mask_asset_id: string | null;
  input_url: string | null;
  output_url: string | null;
  mask_url: string | null;
  output_sha256: string | null;
  mask_sha256: string | null;
};
export type ReliabilityBin = {
  bin_idx: number;
  bin_lower: number;
  bin_upper: number;
  confidence: number;
  accuracy: number;
  count: number;
  calibration_gap: number;
};
export type CalibrationMetrics = {
  pipeline_version?: string;
  ece: number | null;
  mce: number | null;
  brier_score: number | null;
  reliability_diagram: ReliabilityBin[];
  total_voxels?: number;
  is_calibrated?: boolean;
  surrogate_binary_input?: boolean;
  self_calibrated_warning?: boolean;
  temperature?: number;
  ece_before?: number;
  brier_before?: number;
};
export type CompartmentBreakdown = {
  pipeline_version?: string;
  models_count?: number;
  core_volume_ml: number;
  penumbra_boundary_volume_ml: number;
  total_lesion_volume_ml: number;
  voxel_count_core: number;
  voxel_count_penumbra: number;
  mean_lesion_variance: number;
  mean_lesion_entropy: number;
  variance_threshold?: number;
  entropy_threshold?: number;
  interpretation?: string;
};
export type TrustMapRun = {
  id: string;
  study_id: string;
  name: string;
  method: 'ensemble_variance' | 'temperature_scaling' | 'entropy' | 'mc_dropout';
  model_version_ids: string[];
  reference_mask_asset_id: string | null;
  reference_mask_url: string | null;
  probability_asset_id: string;
  probability_url: string | null;
  uncertainty_asset_id: string;
  uncertainty_url: string | null;
  temperature: number;
  calibration_metrics: CalibrationMetrics;
  compartment_breakdown: CompartmentBreakdown;
  provenance: Record<string, unknown>;
  status: string;
  created_at: string;
  created_by: string;
};
export type TemporalMetrics = {
  pipeline_version: string;
  baseline_volume_ml: number;
  followup_volume_ml: number;
  volume_change_ml: number;
  volume_change_percent: number | null;
  resampled_to_baseline_grid?: boolean;
  persistent_core_volume_ml: number;
  expansion_volume_ml: number;
  contraction_volume_ml: number;
  voxel_count_baseline: number;
  voxel_count_followup: number;
  voxel_count_core: number;
  voxel_count_expansion: number;
  voxel_count_contraction: number;
  dice_overlap: number | null;
  jaccard_overlap: number | null;
  time_interval_days: number | null;
  growth_rate_ml_per_day: number | null;
  evolution_trajectory: 'expansion' | 'contraction' | 'stable';
  interpretation: string;
};
export type TemporalAnalysis = {
  id: string;
  project_id: string;
  subject_id: string;
  baseline_study_id: string;
  baseline_study_code: string | null;
  followup_study_id: string;
  followup_study_code: string | null;
  baseline_mask_asset_id: string;
  followup_mask_asset_id: string;
  baseline_mask_url: string | null;
  followup_mask_url: string | null;
  evolution_map_asset_id: string | null;
  evolution_map_url: string | null;
  name: string;
  time_interval_days: number | null;
  metrics: TemporalMetrics;
  provenance: Record<string, unknown>;
  status: 'completed' | 'failed' | 'processing';
  created_by: string;
  created_at: string;
};
export type SubjectStudySummary = {
  id: string;
  study_code: string;
  subject_code: string;
  created_at: string;
  is_demo: boolean;
  masks: Array<{
    id: string;
    purpose: string;
    sequence: string;
    created_at: string;
  }>;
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
    trustmap: {
      available: manifest.trustmap.available,
      reason: manifest.trustmap.reason,
      method: manifest.trustmap.method,
      limitations: manifest.trustmap.limitations,
      run_id: manifest.trustmap.run_id,
      temperature: manifest.trustmap.temperature,
      ece: manifest.trustmap.ece,
      mce: manifest.trustmap.mce,
      brier_score: manifest.trustmap.brier_score,
      reliability_diagram: manifest.trustmap.reliability_diagram,
      compartments: manifest.trustmap.compartments,
    },
    ai_prediction: manifest.prediction?.source === 'model_output' ? manifest.prediction : null,
    selected_prediction: manifest.prediction,
    selected_mask: manifest.mask ? { id: manifest.mask.id, source: manifest.mask.source } : null,
    annotation_version: manifest.annotation_version,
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

export function uploadWithProgress(path: string, file: File, onProgress: (value: number) => void) {
  return new Promise<void>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `/api/v1${path}`);
    xhr.withCredentials = true;
    xhr.responseType = 'json';
    xhr.timeout = 120_000;
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onerror = () => reject(new Error('Upload connection failed'));
    xhr.ontimeout = () =>
      reject(new Error('Upload timed out; reload study details before retrying'));
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) resolve();
      else
        reject(
          new ApiError(
            xhr.status,
            typeof xhr.response?.detail === 'string' ? xhr.response.detail : 'Upload failed',
          ),
        );
    };
    const body = new FormData();
    body.set('file', file);
    xhr.send(body);
  });
}
