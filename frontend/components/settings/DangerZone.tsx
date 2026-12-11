"use client";

import { useState } from "react";
import { AlertDialog, Button } from "@heroui/react";
import { useStore } from "@/lib/store";

export function DangerZone() {
  const { clearHistory, clearDocs, threads } = useStore();
  const [action, setAction] = useState<null | "history" | "docs">(null);

  return (
    <section className="rounded-xl border border-danger/40 bg-danger-soft/30 p-4 md:p-5">
      <h2 className="text-sm font-semibold text-danger">Опасная зона</h2>
      <p className="mt-0.5 text-[12px] text-muted">
        Действия необратимы. Удаляются документы выбранной области и все их фрагменты на сервере.
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button variant="danger-soft" isDisabled={!threads.length} onPress={() => setAction("history")}>
          Очистить историю
        </Button>
        <Button variant="danger-soft" onPress={() => setAction("docs")}>
          Удалить загруженные документы
        </Button>
      </div>

      <AlertDialog
        isOpen={action !== null}
        onOpenChange={(open) => {
          if (!open) setAction(null);
        }}
      >
        <AlertDialog.Backdrop>
          <AlertDialog.Container>
            <AlertDialog.Dialog className="sm:max-w-[420px]">
              <AlertDialog.Header>
                <AlertDialog.Icon status="danger" />
                <AlertDialog.Heading>
                  {action === "history" ? "Очистить историю?" : "Удалить загруженные документы?"}
                </AlertDialog.Heading>
              </AlertDialog.Header>
              <AlertDialog.Body>
                {action === "history"
                  ? "Все диалоги и цитаты будут удалены. Документы базы знаний останутся."
                  : "Будут удалены все документы выбранной области: источники, фрагменты и результаты обработки."}
              </AlertDialog.Body>
              <AlertDialog.Footer>
                <Button slot="close" variant="tertiary">
                  Отмена
                </Button>
                <Button
                  slot="close"
                  variant="danger"
                  onPress={() => {
                    if (action === "history") clearHistory();
                    if (action === "docs") clearDocs();
                  }}
                >
                  Удалить
                </Button>
              </AlertDialog.Footer>
            </AlertDialog.Dialog>
          </AlertDialog.Container>
        </AlertDialog.Backdrop>
      </AlertDialog>
    </section>
  );
}
