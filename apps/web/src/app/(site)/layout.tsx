import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { BusinessJsonLd } from "@/components/site/json-ld";
import { PrelaunchBanner } from "@/components/site/prelaunch-banner";
import { StickyQuote } from "@/components/site/sticky-quote";
import { SiteFrame } from "@/components/site/site-frame";

export default function SiteLayout({ children }: { children: React.ReactNode }) {
  return (
    <SiteFrame>
      <BusinessJsonLd />
      <PrelaunchBanner />
      <a href="#main-content" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:bg-white focus:p-4 focus:text-black">Skip to content</a>
      <SiteHeader />
      <main id="main-content" tabIndex={-1}>{children}</main>
      <SiteFooter />
      <StickyQuote />
    </SiteFrame>
  );
}
