import Workspace from '@/components/workspace';
export default async function Workspace3D({
  params,
  searchParams,
}: {
  params: Promise<{ studyId: string }>;
  searchParams: Promise<{ scene?: string }>;
}) {
  const { studyId } = await params;
  const { scene } = await searchParams;
  return (
    <Workspace
      key={`${studyId}:${scene ?? ''}`}
      id={studyId}
      initialView="render"
      initialMode={
        scene === 'interior' || scene === 'mri' || scene === 'anatomy' ? scene : undefined
      }
    />
  );
}
