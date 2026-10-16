import Workspace from '@/components/workspace';
export default async function Workspace3D({ params }: { params: Promise<{ studyId: string }> }) {
  const { studyId } = await params;
  return <Workspace id={studyId} initialView="render" />;
}
