import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Citewise", template: "%s · Citewise" },
  description: "How AI answer engines talk about your brand, why, and how to fix it.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full">{children}</body>
    </html>
  );
}
