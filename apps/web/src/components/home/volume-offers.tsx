"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiGet } from "@/lib/api";

type Offer = { service_slug: string; enabled: boolean; tiers: { from_sqm: string; percent: string }[] };
const names: Record<string, string> = {
  "tarmac-driveway-restoration": "Tarmac restoration",
  "block-paving-cleaning-sealing": "Block paving restoration",
};

export function VolumeOffers() {
  const [offers, setOffers] = useState<Offer[]>([]);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [service, setService] = useState("tarmac-driveway-restoration");
  const [area, setArea] = useState(100);
  useEffect(() => {
    let active = true;
    apiGet<{ services: Offer[] }>("/api/v1/volume-discounts/public")
      .then(data => { if (active) { setOffers(data.services); setStatus("ready"); } })
      .catch(() => { if (active) setStatus("error"); });
    return () => { active = false; };
  }, []);
  const offer = offers.find(item => item.service_slug === service);
  const tier = offer?.enabled ? offer.tiers.filter(item => area >= Number(item.from_sqm)).at(-1) : undefined;
  const percent = Number(tier?.percent ?? 0);
  return (
    <section id="savings" className="bg-[#eceee8] py-14 md:py-20" aria-labelledby="savings-heading">
      <div className="site-container grid gap-10 lg:grid-cols-2 lg:items-center">
        <div>
          <p className="section-eyebrow">More space. More value.</p>
          <h2 id="savings-heading" className="mt-4 max-w-lg font-display text-4xl leading-tight md:text-5xl">A bigger driveway.<br />A better rate.</h2>
          <p className="mt-5 max-w-lg text-lg text-brand-ink/75">Larger areas let us work more efficiently. Explore our size-based savings for tarmac and block paving restoration.</p>
          <p className="mt-4 max-w-lg text-base text-brand-ink/70">Your applicable discount is calculated automatically in your estimate. You’ll see the original price, your saving and the discounted total.</p>
          <Link href="/quote" className="btn-primary mt-7">Get my discounted estimate</Link>
          <p className="mt-3 text-sm text-brand-ink/65">No code needed. Your final estimate confirms eligibility and price.</p>
        </div>
        <div className="rounded-2xl border border-brand-ink/10 bg-white p-6 shadow-sm sm:p-8">
          <label htmlFor="offer-service" className="block text-sm font-semibold">Choose your surface</label>
          <select id="offer-service" value={service} onChange={event => setService(event.target.value)} className="mt-2 min-h-12 w-full appearance-none rounded-lg border border-brand-line bg-white px-4 pr-10 text-base" style={{backgroundImage: "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 16 16'%3E%3Cpath d='m4 6 4 4 4-4' fill='none' stroke='%23151515' stroke-width='2'/%3E%3C/svg%3E\")", backgroundRepeat: "no-repeat", backgroundPosition: "right 1rem center"}}>
            {Object.entries(names).map(([slug, name]) => <option value={slug} key={slug}>{name}</option>)}
          </select>
          <div className="mt-7 flex items-baseline justify-between gap-4">
            <label htmlFor="offer-area" className="text-sm font-semibold">Your approximate area</label>
            <span className="text-xl font-semibold">{area.toLocaleString("en-GB")} m²</span>
          </div>
          <input id="offer-area" type="range" min="25" max="1250" step="1" value={area} onChange={event => setArea(Number(event.target.value))} className="mt-4 min-h-11 w-full accent-[#a07816]" aria-valuetext={`${area} square metres`} />
          <div className="mt-5 rounded-xl bg-brand-ink p-6 text-white" aria-live="polite" aria-atomic="true">
            {status === "loading" ? <p>Checking current savings…</p> : status === "error" ? <p>Check your instant estimate for current savings. The savings preview is temporarily unavailable.</p> : percent > 0 ? <><p className="text-sm text-white/75">Size-based discount at {area.toLocaleString("en-GB")} m²</p><p className="mt-2 font-display text-6xl text-brand-gold">{percent}% <span className="text-2xl text-white">off</span></p><p className="mt-3 text-sm text-white/75">Applied once to your eligible restoration estimate.</p></> : <><p className="text-xl font-semibold">Your estimate, tailored to your driveway.</p><p className="mt-3 text-sm text-white/75">No size-based discount applies to this selection. Get your free estimate for the current price.</p></>}
          </div>
          {status === "ready" && offer?.enabled && <div className="mt-5 flex flex-wrap gap-2" aria-label="Current discount tiers">{offer.tiers.filter(t => Number(t.percent) > 0).map(t => <span key={t.from_sqm} className="rounded-full border border-brand-line px-3 py-1.5 text-sm">{Number(t.from_sqm).toLocaleString("en-GB")}m²+: {t.percent}%</span>)}</div>}
          <p className="mt-4 text-sm text-brand-ink/60">This is a discount preview, not a quotation. Choose your surface and measurements again when getting your estimate.</p>
        </div>
      </div>
    </section>
  );
}
