import { DocumentView } from "@/components/document/DocumentView";

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ chunk?: string }>;
};

function decode(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

export default async function Page({ params, searchParams }: Props) {
  const { id } = await params;
  const { chunk } = await searchParams;

  return <DocumentView id={decode(id)} chunkId={chunk ? decode(chunk) : undefined} />;
}
