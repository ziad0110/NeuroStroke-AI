import Workspace from '@/components/workspace';
export default async function WorkspacePage({
  params,
  searchParams,
}: {
  params: Promise<{ studyId: string }>;
  searchParams: Promise<{ mask_asset_id?: string; scene?: string; tour?: string }>;
}) {
  const { studyId } = await params;
  const query = await searchParams;
  return (
    <Workspace
      key={`${studyId}:${query.mask_asset_id ?? ''}:${query.scene ?? ''}`}
      id={studyId}
      initialMaskId={query.mask_asset_id}
      initialTour={query.tour === '1'}
      initialMode={
        query.scene === 'interior' || query.scene === 'anatomy' || query.scene === 'mri'
          ? query.scene
          : undefined
      }
    />
  );
}
