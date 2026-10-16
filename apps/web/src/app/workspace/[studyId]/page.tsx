import Workspace from '@/components/workspace';
export default async function WorkspacePage({ params }: { params: Promise<{ studyId: string }> }) {
  const { studyId } = await params;
  return <Workspace id={studyId} />;
}
