import Workspace from '@/components/workspace';
export default async function WorkspacePage({
  params,
  searchParams,
}: {
  params: Promise<{ studyId: string }>;
  searchParams: Promise<{ mask_asset_id?: string }>;
}) {
  const { studyId } = await params;
  const query = await searchParams;
  return (
    <Workspace
      key={`${studyId}:${query.mask_asset_id ?? ''}`}
      id={studyId}
      initialMaskId={query.mask_asset_id}
    />
  );
}
