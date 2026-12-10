import BrainExplorer from '@/components/brain-explorer';
import { FeatureHelp } from '@/components/feature-help';

export default function AnatomyPage() {
  return (
    <>
      <BrainExplorer />
      <FeatureHelp feature="anatomy" />
    </>
  );
}
