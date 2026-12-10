export type DataSource = {
  id: string;
  name: string;
  public_url: string;
  license_text: string;
  permission_confirmed: boolean;
};
export type Dataset = {
  id: string;
  project_id: string;
  name: string;
  source_id: string;
  required_sequences: string[];
  locked: boolean;
  subject_count: number;
  study_count: number;
};
export type DatasetDetail = Dataset & {
  cases: {
    id: string;
    study_id: string;
    study_code: string;
    subject_id: string;
    subject_code: string;
    split: string;
  }[];
  snapshots: { id: string; sha256: string; case_count: number }[];
  offset: number;
  limit: number;
};
export type AnnotationVersion = {
  id: string;
  number: number;
  status: 'draft' | 'submitted' | 'approved' | 'rejected';
  mask_asset_id: string;
  author_id: string;
  method: 'manual' | 'ai_assisted';
  client_edit_seconds: number;
  source_prediction_id: string | null;
};
export type Annotation = {
  id: string;
  project_id: string;
  study_id: string;
  study_code: string;
  title: string;
  assigned_to: string;
  revision: number;
  locked_for_review: boolean;
  head: AnnotationVersion | null;
};
export type AnnotationDetail = Annotation & {
  versions: AnnotationVersion[];
  reference: { url: string; geometry: { shape: number[]; affine: number[][] } };
  drawing: { url: string; asset_id: string } | null;
  can_edit: boolean;
  can_review: boolean;
  initial_prediction_id: string | null;
  reviews: { version_id: string; reviewer_id: string; decision: string; reason: string }[];
};

export function stripSignedUrls<T>(value: T): T {
  if (Array.isArray(value)) {
    return value.map((item) => stripSignedUrls(item)) as unknown as T;
  }
  if (value && typeof value === 'object') {
    const cleaned: Record<string, unknown> = {};
    for (const [key, entry] of Object.entries(value as Record<string, unknown>)) {
      if (typeof entry === 'string' && entry.includes('access=')) {
        continue;
      }
      cleaned[key] = stripSignedUrls(entry);
    }
    return cleaned as T;
  }
  return value;
}

export function downloadJson(name: string, value: unknown) {
  const safe = stripSignedUrls(value);
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(safe, null, 2)], { type: 'application/json' }),
  );
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = name;
  anchor.click();
  URL.revokeObjectURL(url);
}
