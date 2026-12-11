import { DocumentView } from "@/components/document/DocumentView";

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ chunk?: string }>;
};

export default async function Page({ params, searchParams }: Props) {
  const { id } = await params;
  const { chunk } = await searchParams;

  return <DocumentView id={id} chunkId={chunk} />;
}
