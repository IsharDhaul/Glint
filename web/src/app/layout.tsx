import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import "@fontsource/atkinson-hyperlegible-next/400.css";
import "@fontsource/atkinson-hyperlegible-next/500.css";
import "@fontsource/atkinson-hyperlegible-next/600.css";
import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/500.css";
import "@fontsource/ibm-plex-sans/600.css";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource-variable/schibsted-grotesk/wght.css";
import "@fontsource/cormorant-garamond/500.css";
import "@fontsource/cormorant-garamond/700.css";
import { InlineScript } from "@/components/InlineScript";
import { TabBar } from "@/components/layout/TabBar";
import { AppFooter, TopBar } from "@/components/layout/TopBar";
import { Sky } from "@/components/sky/Sky";
import { SKY_SCRIPT } from "@/components/sky/script";
import { SkyPage } from "@/components/sky/SkyPage";
import { SkyProvider } from "@/components/sky/SkyProvider";
import { SyntheticBanner } from "@/components/SyntheticBanner";
import { SyntheticBuildBanner } from "@/components/SyntheticBuildBanner";
import { isMockMode } from "@/lib/api/config";
import { MOTION_CSS } from "@/lib/motion/tokens";
import { PREFS_SCRIPT } from "@/lib/prefs";
import "./globals.css";
import "@/components/sky/sky.css";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "Glint",
  description: "Your own analyst. Nebula screens SEC filers, writes the research and builds the pitch; every figure links to its source.",
};

// Phones (WT-74): the page runs under the notch and the home indicator (padded back with
// env(safe-area-inset-*)), and the keyboard shrinks the layout, so the composer and sticky bars sit
// on top of it. Zoom is never disabled. The theme colour is not here: PREFS_SCRIPT adds its <meta>
// in the stored theme's ground before first paint (lib/prefs.ts).
export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  interactiveWidget: "resizes-content",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html
      lang="en"
      data-density="compact"
      data-theme="night"
      // PREFS_SCRIPT rewrites data-density and data-theme (and sets data-motion) before hydration;
      // SKY_SCRIPT sets data-sky.
      suppressHydrationWarning
    >
      <head>
        <InlineScript html={PREFS_SCRIPT} />
        <InlineScript html={SKY_SCRIPT} />
        {/* The motion tokens as CSS custom properties (docs/design/MOTION.md §2), from the same file Motion reads. */}
        <style dangerouslySetInnerHTML={{ __html: MOTION_CSS }} />
      </head>
      <body className="flex min-h-dvh flex-col antialiased">
        {isMockMode() && <SyntheticBanner />}
        <Providers>
          {/* The sky is mounted once, here, and survives route changes (docs/design/MOTION.md §4). */}
          <SkyProvider>
            <Sky />
            {!isMockMode() && <SyntheticBuildBanner />}
            <TopBar />
            {/* The page shell: display type is sized in cqw against it (DUNE.md §4). SkyPage crossfades it on a route change. */}
            <SkyPage>
              <div className="@container min-w-0 flex-1">{children}</div>
            </SkyPage>
            <AppFooter />
            <TabBar />
          </SkyProvider>
        </Providers>
      </body>
    </html>
  );
}
