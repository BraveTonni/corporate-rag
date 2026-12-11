"use client";

import { useRef, useState } from "react";
import { UploadCloud } from "lucide-react";
import { Button } from "@heroui/react";
import { DEFAULT_ENTERPRISE, GROUP } from "@/lib/config";
import { scopeLabel } from "@/lib/scope";
import { incoming } from "@/lib/ingest";
import { EnterpriseSelect } from "./EnterpriseSelect";

type Props = {
  scope: string;
  onUpload: (files: File[], enterpriseId: string) => void;
};

export function UploadZone({ scope, onUpload }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const [enterprise, setEnterprise] = useState(DEFAULT_ENTERPRISE);

  const target = scope === GROUP ? enterprise : scope;

  const send = (files: FileList | null) => {
    const list = incoming(files);
    if (list.length) onUpload(list, target);
  };

  return (
    <div
      onDragOver={(event) => {
        event.preventDefault();
        setDrag(true);
      }}
      onDragLeave={() => setDrag(false)}
      onDrop={(event) => {
        event.preventDefault();
        setDrag(false);
        send(event.dataTransfer.files);
      }}
      className={`flex flex-col gap-3 rounded-lg border border-dashed p-4 transition-colors sm:flex-row sm:items-center ${
        drag ? "border-accent bg-accent-soft" : "border-line bg-layer-1"
      }`}
    >
      <div className="grid size-10 shrink-0 place-items-center rounded-lg bg-subtle text-muted">
        <UploadCloud className="size-5" />
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium">Перетащите документы или выберите файлы</p>
        <p className="mt-0.5 text-[12px] text-muted">
          PDF, DOCX, XLSX, PPTX, HTML, MD и TXT · текстовые форматы индексируются сразу, бинарные — через MinerU ·
          область: {scopeLabel(scope)}
        </p>
      </div>
      {scope === GROUP ? <EnterpriseSelect value={enterprise} onChange={setEnterprise} /> : null}
      <Button variant="secondary" className="press" onPress={() => input.current?.click()}>
        Выбрать файлы
      </Button>
      <input
        ref={input}
        type="file"
        multiple
        accept=".md,.markdown,.txt,.html,.htm,.pdf,.docx,.xlsx,.pptx"
        className="hidden"
        onChange={(event) => {
          send(event.target.files);
          event.target.value = "";
        }}
      />
    </div>
  );
}
