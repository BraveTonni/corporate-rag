import { bytes, date } from "@/lib/format";
import { enterpriseName } from "@/lib/scope";
import type { Doc } from "@/lib/types";

export function MetaGrid({ doc }: { doc: Doc }) {
  const rows = [
    { label: "Предприятие", value: enterpriseName(doc.enterpriseId) },
    { label: "Тип", value: doc.kind.toUpperCase() },
    { label: "Размер", value: bytes(doc.size) },
    { label: "Страниц", value: String(doc.pages) },
    { label: "Фрагментов", value: String(doc.chunks.length) },
    { label: "Добавлен", value: date(doc.addedAt) },
    { label: "Статус", value: doc.stage },
    { label: "Прогресс", value: `${Math.round(doc.progress)}%` },
  ];

  return (
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {rows.map((row) => (
        <div key={row.label} className="rounded-xl border border-line bg-layer-1 px-3 py-2">
          <dt className="text-[11px] text-muted">{row.label}</dt>
          <dd className="mt-0.5 truncate text-[13px] font-medium">{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}
