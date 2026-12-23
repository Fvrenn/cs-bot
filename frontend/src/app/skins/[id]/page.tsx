import { Suspense } from "react";

import { SkinView } from "@/components/skin-view";
import { Loading } from "@/components/ui";

export default function Page({ params }: PageProps<"/skins/[id]">) {
  return (
    <Suspense fallback={<Loading />}>
      <SkinLoader params={params} />
    </Suspense>
  );
}

async function SkinLoader({ params }: { params: PageProps<"/skins/[id]">["params"] }) {
  const { id } = await params;
  return <SkinView skinId={Number(id)} />;
}
