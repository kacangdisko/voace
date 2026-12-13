import "@fontsource/montserrat/400.css";
import "@fontsource/montserrat/400-italic.css";
import "@fontsource/montserrat/500.css";
import "@fontsource/montserrat/500-italic.css";
import "@fontsource/montserrat/600.css";
import "@fontsource/montserrat/700.css";
import type { Metadata } from "next";
import { Navbar } from "@/components/Navbar";
import { VoaceProvider } from "@/lib/store";
import "./globals.css";

export const metadata: Metadata = {
  title: "Voace | Live Presentation Coach",
  description: "Real-time, local speech coaching for oral presentations.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[var(--surface-page)] text-[var(--text-primary)] antialiased">
        <VoaceProvider>
          <Navbar />
          <main>{children}</main>
        </VoaceProvider>
      </body>
    </html>
  );
}
