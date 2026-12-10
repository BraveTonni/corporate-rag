import type { ReactNode } from "react";

export function Section({ title, description, children }: { title: string; description: string; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-line bg-layer-1 p-4 md:p-5">
      <h2 className="text-sm font-semibold">{title}</h2>
      <p className="mt-0.5 text-[12px] text-muted">{description}</p>
      <div className="mt-4 flex flex-col gap-4">{children}</div>
    </section>
  );
}
