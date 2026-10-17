'use client';
import { useResource } from '@/lib/use-resource';
import { useResearchText } from '@/lib/research-i18n';
import { Loading, ErrorState } from './ui';
type ShapeProfile = {
  pipeline_version: string;
  voxel_face_surface_area_mm2: number;
  components_truncated: boolean;
  components: {
    component_id: number;
    voxel_count: number;
    volume_ml: number;
    centroid_world_mm: number[];
    extent_mm_voxel_axes: number[];
    bbox_voxel_inclusive: number[][];
  }[];
};
export function LesionComponents({
  maskId,
  focus,
}: {
  maskId: string;
  focus: (point: number[]) => void;
}) {
  const r = useResearchText();
  const profile = useResource<ShapeProfile>(`/assets/${maskId}/shape-profile`);
  return (
    <details className="provenance component-analysis">
      <summary>{r('shapeProfile')}</summary>
      {profile.loading ? (
        <Loading />
      ) : profile.error ? (
        <ErrorState error={profile.error} retry={profile.reload} />
      ) : (
        <>
          <p className="small muted">{r('shapeHelp')}</p>
          <p className="small">
            {r('voxelSurface')}: {profile.data?.voxel_face_surface_area_mm2.toFixed(2)} mm²
          </p>
          {profile.data?.components.map((component) => (
            <div className="component-record" key={component.component_id}>
              <strong>
                #{component.component_id} · {component.volume_ml.toFixed(3)} mL
              </strong>
              <p>{component.voxel_count.toLocaleString()} voxels</p>
              <p className="small muted">
                {r('extent')}{' '}
                <code dir="ltr">
                  {component.extent_mm_voxel_axes.map((v) => v.toFixed(2)).join(' × ')} mm
                </code>
              </p>
              <button
                className="button small-button"
                onClick={() => focus(component.centroid_world_mm)}
              >
                {r('focusComponent')}
              </button>
            </div>
          ))}
          {profile.data?.components_truncated && <p>{r('largestComponents')}</p>}
          <p className="small muted">{profile.data?.pipeline_version}</p>
        </>
      )}
    </details>
  );
}
