import Workspace from '@/components/workspace';
export default async function Workspace3D({ params }: { params: Promise<{ studyId: string }> }) {
  const { studyId } = await params;
  return <Workspace key={studyId} id={studyId} initialView="render" />;
}
