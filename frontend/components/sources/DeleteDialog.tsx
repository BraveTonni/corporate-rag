"use client";

import { AlertDialog, Button } from "@heroui/react";
import type { Doc } from "@/lib/types";

type Props = {
  doc: Doc | null;
  onClose: () => void;
  onConfirm: (doc: Doc) => void;
};

export function DeleteDialog({ doc, onClose, onConfirm }: Props) {
  return (
    <AlertDialog
      isOpen={Boolean(doc)}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <AlertDialog.Backdrop>
        <AlertDialog.Container>
          <AlertDialog.Dialog className="sm:max-w-[420px]">
            <AlertDialog.Header>
              <AlertDialog.Icon status="danger" />
              <AlertDialog.Heading>Удалить документ?</AlertDialog.Heading>
            </AlertDialog.Header>
            <AlertDialog.Body>
              «{doc?.name}» исчезнет из базы знаний, ответы перестанут ссылаться на него. Цитаты в старых диалогах
              останутся, но откроются как удалённый источник.
            </AlertDialog.Body>
            <AlertDialog.Footer>
              <Button slot="close" variant="tertiary">
                Отмена
              </Button>
              <Button
                slot="close"
                variant="danger"
                onPress={() => {
                  if (doc) onConfirm(doc);
                }}
              >
                Удалить
              </Button>
            </AlertDialog.Footer>
          </AlertDialog.Dialog>
        </AlertDialog.Container>
      </AlertDialog.Backdrop>
    </AlertDialog>
  );
}
