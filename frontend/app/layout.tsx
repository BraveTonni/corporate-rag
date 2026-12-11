import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { IBM_Plex_Sans, JetBrains_Mono } from "next/font/google";
import { Providers } from "./providers";
import "./globals.css";

const sans = IBM_Plex_Sans({
  subsets: ["latin", "cyrillic"],
  weight: ["400", "500", "600"],
  variable: "--font-plex",
  display: "swap",
});

const mono = JetBrains_Mono({
  subsets: ["latin", "cyrillic"],
  weight: ["400", "500"],
  variable: "--font-jet",
  display: "swap",
});

export const metadata: Metadata = {
  applicationName: "RAG Studio",
  metadataBase: new URL(process.env["NEXT_PUBLIC_SITE_URL"] ?? "http://localhost:3000"),
  title: "RAG Studio — ответы по документам Миэлты, СмартАгро и Агродинамики",
  description: "Вопросы на естественном языке по документам предприятий и группы компаний с цитатами на источники",
  manifest: "/manifest.json",
  appleWebApp: { capable: true, title: "RAG Studio", statusBarStyle: "black-translucent" },
  openGraph: {
    type: "website",
    locale: "ru_RU",
    siteName: "RAG Studio",
    title: "RAG Studio — ответы по документам группы компаний",
    description: "Ответы по документам предприятий и группы компаний с цитатами на фрагменты",
  },
  twitter: {
    card: "summary_large_image",
    title: "RAG Studio",
    description: "Ответы по документам предприятий и группы компаний с цитатами на фрагменты",
  },
};

export const viewport: Viewport = {
  colorScheme: "dark light",
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#0c0f12" },
    { media: "(prefers-color-scheme: light)", color: "#f4f6f8" },
  ],
};

const theme = `
(function () {
  try {
    var value = localStorage.getItem("rag-studio:theme") || "dark";
    var dark = value === "dark" || (value === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
    var mode = dark ? "dark" : "light";
    document.documentElement.classList.add(mode);
    document.documentElement.dataset.theme = mode;
  } catch (error) {
    document.documentElement.classList.add("dark");
    document.documentElement.dataset.theme = "dark";
  }
})();
`;

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="ru" suppressHydrationWarning className={`${sans.variable} ${mono.variable}`}>
      <head>
        <script dangerouslySetInnerHTML={{ __html: theme }} />
      </head>
      <body className="bg-canvas text-ink antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
