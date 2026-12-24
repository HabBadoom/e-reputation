"use client";

import { useParams } from "next/navigation";
import { CollectionView } from "@/components/collection-view";

// One collection (one post), at its own address so it can be open in its own tab.
export default function CollectionPage() {
  const { id } = useParams<{ id: string }>();
  return <CollectionView key={id} sessionId={id} />;
}
