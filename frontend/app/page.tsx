import { Button } from "@heroui/react";
import { Sparkles } from "lucide-react";

export default function Page() {
  return (
    <main className="flex min-h-dvh items-center justify-center gap-4">
      <Button variant="primary">
        <Sparkles />
        Проверка стека
      </Button>
    </main>
  );
}
