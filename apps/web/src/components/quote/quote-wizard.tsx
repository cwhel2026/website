"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import Image from "next/image";
import { MEDIA } from "@/lib/media-assets";
import { useSearchParams } from "next/navigation";
import { ApiError } from "@/lib/api";
import { apiGet, apiPost } from "@/lib/api";
import { trackFunnel, getStoredUtm } from "@/lib/analytics";

const STORAGE_KEY = "rmd_quote_draft";
const STEPS = ["Your surface", "Your driveway", "Your price", "Next steps"];

function publicQuoteError(message: string): string {
  if (message.toLowerCase().includes("not configured")) {
    return "An instant price is not available for this request right now. Please contact us for a personalised estimate.";
  }
  return message;
}

type Section = { label: string; length_m: string; width_m: string; area_sqm: string };

type QuoteState = {
  postcode: string;
  town: string;
  covered: boolean | null;
  territoryName: string;
  service_slug: string;
  surface_type: string;
  surface_condition: string;
  sections: Section[];
  requires_washing: boolean;
  customer_washed_already: boolean;
  visible_damage: string;
  full_name: string;
  email: string;
  phone: string;
  address_line1: string;
  address_line2: string;
  consent_marketing: boolean;
  consent_service_messages: boolean;
  intention: "" | "ready_to_book" | "callback_requested" | "estimate_requested" | "flexible_booking" | "repair_review_requested";
  callback_preferred_time: string;
};

type PackageItem = { title: string; detail: string };

type ProvisionalQuotation = {
  input_fingerprint: string;
  journey_token?: string | null;
  total_gbp: string | number | null;
  original_total_gbp?: string | number | null;
  discount_percent?: string | number;
  discount_saving_gbp?: string | number;
  restoration_discounted_gbp?: string | number | null;
  repair_allowance_gbp?: string | number;
  repair_condition_label?: string | null;
  vat_applied: boolean;
  travel_estimated?: boolean;
  customer_note: string;
  repairs_note: string;
  included: PackageItem[];
  visits: PackageItem[];
  surface_supported: boolean;
  unsupported_reason?: string | null;
  total_area_sqm?: string | number | null;
  requires_review?: boolean;
};

type SuggestedWindow = { label: string; starts: string; kind: string };

type SavedQuotation = {
  reference: string;
  total_gbp: string | number;
  original_total_gbp?: string | number | null;
  discount_percent?: string | number;
  discount_saving_gbp?: string | number;
  restoration_discounted_gbp?: string | number | null;
  repair_allowance_gbp?: string | number;
  repair_condition_label?: string | null;
  vat_applied: boolean;
  travel_estimated?: boolean;
  intention: string;
  appointment_confirmed: boolean;
  email_sent: boolean;
  email_status: string;
  next_steps: string;
  next_step_items?: string[];
  confirmation_heading?: string;
  suggested_windows: SuggestedWindow[];
};

const SURFACE_TYPES = [
  { value: "tarmac", label: "Tarmac", hint: "Smooth or coarse tarmac drives and paths." },
  { value: "block_paving", label: "Block paving", hint: "Clay or concrete blocks." },
  { value: "imprinted_concrete", label: "Imprinted concrete", hint: "Pattern-stamped concrete." },
  { value: "concrete", label: "Concrete", hint: "Plain concrete slabs or drives." },
  { value: "other", label: "Not sure", hint: "We will confirm on site." },
];

function surfaceService(surface: string): string {
  return ({tarmac:"tarmac-driveway-restoration",block_paving:"block-paving-cleaning-sealing",imprinted_concrete:"imprinted-concrete-restoration"} as Record<string,string>)[surface] ?? "";
}
const CONDITION_LABELS: Record<string,string[]> = {
  tarmac:["Good condition: faded tarmac without noticeable damage","Minor damage: a few small cracks or imperfections","Moderate damage: several cracks, small potholes or deterioration","Significant damage: large cracks, potholes or damaged sections"],
  block_paving:["Good: light dirt","Fair: weeds or missing joint sand","Poor: heavy weeds, stains or uneven blocks","Heavily degraded: widespread movement or damage"],
  imprinted_concrete:["Good: light fading","Fair: worn or dull sealer","Poor: peeling sealer, stains or cracks","Heavily degraded: extensive surface damage"],
};
const CONDITIONS = [
  { value: "good", label: "Good — light fading" },
  { value: "fair", label: "Fair — visible wear" },
  { value: "poor", label: "Poor — moss, stains or cracks" },
  { value: "heavily_degraded", label: "Heavily degraded" },
];

function defaultState(postcode = ""): QuoteState {
  return {
    postcode,
    town: "",
    covered: null,
    territoryName: "",
    service_slug: "tarmac-driveway-restoration",
    surface_type: "tarmac",
    surface_condition: "good",
    sections: [{ label: "Main driveway", length_m: "", width_m: "", area_sqm: "" }],
    requires_washing: true,
    customer_washed_already: false,
    visible_damage: "",
    full_name: "",
    email: "",
    phone: "",
    address_line1: "",
    address_line2: "",
    consent_marketing: false,
    consent_service_messages: true,
    intention: "",
    callback_preferred_time: "",
  };
}

const IDEMPOTENCY_KEY = "rmd_quote_idempotency";

export function QuoteWizard() {
  const searchParams = useSearchParams();
  const [step, setStep] = useState(0);
  const [measuringVisit, setMeasuringVisit] = useState(false);
  const [state, setState] = useState<QuoteState>(() => defaultState(searchParams.get("postcode") ?? ""));
  
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [provisional, setProvisional] = useState<ProvisionalQuotation | null>(null);
  const [saved, setSaved] = useState<SavedQuotation | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const pricingInputKey = useMemo(
    () =>
      JSON.stringify({
        postcode: state.postcode,
        town: state.town,
        service_slug: state.service_slug,
        surface_type: state.surface_type,
        surface_condition: state.surface_condition,
        sections: state.sections,
        requires_washing: state.requires_washing,
        customer_washed_already: state.customer_washed_already,
      }),
    [
      state.postcode,
      state.town,
      state.service_slug,
      state.surface_type,
      state.surface_condition,
      state.sections,
      state.requires_washing,
      state.customer_washed_already,
    ],
  );

  useEffect(() => {
    try {
      const raw = sessionStorage.getItem(STORAGE_KEY);
      if (raw) setState({ ...defaultState(), ...JSON.parse(raw) });
    } catch {
      /* ignore */
    }
    const fromUrl = searchParams.get("service");
    const surfaceFromUrl: Record<string, string> = {
      "tarmac-driveway-restoration": "tarmac",
      "block-paving-cleaning-sealing": "block_paving",
      "imprinted-concrete-restoration": "imprinted_concrete",
      "imprinted-concrete-colour-restoration": "imprinted_concrete",
    };
    if (fromUrl && surfaceFromUrl[fromUrl]) {
      setState(previous => ({ ...previous, service_slug: fromUrl, surface_type: surfaceFromUrl[fromUrl] }));
    }
    void trackFunnel("quote_start", 0);
  }, [searchParams]);

  useEffect(() => {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  }, [state]);

  /** Session drafts may keep old marketing slugs (e.g. tarmac-restoration); align with the live catalogue. */
  useEffect(() => {
    const expected = surfaceService(state.surface_type);
    if (state.surface_type === "imprinted_concrete" && state.service_slug === "imprinted-concrete-colour-restoration") return;
    if (state.service_slug !== expected) patch({service_slug:expected});
  }, [state.service_slug, state.surface_type]);

  useEffect(() => {
    setProvisional(null);
    setSaved(null);
    sessionStorage.removeItem(IDEMPOTENCY_KEY);
  }, [pricingInputKey]);

  const totalSqm = useMemo(() => {
    return state.sections.reduce((sum, s) => {
      if (s.area_sqm) return sum + Number(s.area_sqm);
      const l = Number(s.length_m);
      const w = Number(s.width_m);
      if (l > 0 && w > 0) return sum + l * w;
      return sum;
    }, 0);
  }, [state.sections]);

  const patch = useCallback((p: Partial<QuoteState>) => setState((s) => ({ ...s, ...p })), []);

  async function checkCoverage() {
    setLoading(true);
    setError(null);
    try {
      const data = await apiGet<{ covered: boolean; territory_name?: string; message?: string }>(
        `/api/v1/public/coverage?postcode=${encodeURIComponent(state.postcode.trim())}&town=${encodeURIComponent(state.town)}`,
      );
      patch({
        covered: data.covered,
        territoryName: data.territory_name ?? "",
      });
      if (!data.covered) setError(data.message ?? "Outside current territories — we may still review your enquiry.");
    } catch {
      patch({ covered: null });
      setError("Could not verify coverage. You may continue.");
    } finally {
      setLoading(false);
    }
  }

  function buildSectionsPayload() {
    return state.sections.map((s) => ({
      label: s.label,
      length_m: s.length_m ? Number(s.length_m) : null,
      width_m: s.width_m ? Number(s.width_m) : null,
      area_sqm: s.area_sqm ? Number(s.area_sqm) : null,
    }));
  }

  function buildPricingPayload() {
    return {
      postcode: state.postcode,
      town: state.town || null,
      service_slug: state.service_slug,
      surface_type: state.surface_type,
      surface_condition: state.surface_condition,
      requires_washing: state.requires_washing,
      customer_washed_already: state.customer_washed_already,
      sections: buildSectionsPayload(),
    };
  }

  async function calculateProvisional() {
    setLoading(true);
    setError(null);
    try {
      const data = await apiPost<ProvisionalQuotation>("/api/v1/quotations/provisional", buildPricingPayload());
      if (!data.surface_supported) {
        setError(data.unsupported_reason ?? "This surface is not supported for the selected service.");
        setProvisional(null);
        return;
      }
      if (data.total_gbp == null) {
        setError(data.unsupported_reason ?? "Unable to calculate a price for these inputs.");
        setProvisional(null);
        return;
      }
      setProvisional(data);
      void trackFunnel("quote_estimate", 2);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(
          err.status >= 500
            ? "We could not calculate a price right now. Your details are still saved — try again shortly."
            : publicQuoteError(err.message),
        );
      } else {
        setError("Quotation could not be calculated. Your details are still saved.");
      }
    } finally {
      setLoading(false);
    }
  }

  async function submitQuotation() {
    if (!provisional?.input_fingerprint) {
      setError("Calculate your estimate before submitting your details.");
      return;
    }
    setSubmitting(true);
    setError(null);
    const utm = getStoredUtm();
    let idempotencyKey = sessionStorage.getItem(IDEMPOTENCY_KEY);
    if (!idempotencyKey) {
      idempotencyKey = crypto.randomUUID();
      sessionStorage.setItem(IDEMPOTENCY_KEY, idempotencyKey);
    }
    const payload = {
      ...buildPricingPayload(),
      full_name: state.full_name.trim(),
      email: state.email.trim(),
      phone: state.phone?.trim() || null,
      address_line1: state.address_line1.trim(),
      address_line2: state.address_line2?.trim() || null,
      visible_damage: state.visible_damage || null,
      consent_service_messages: true,
      consent_marketing: state.consent_marketing,
      intention: state.intention || "estimate_requested",
      callback_preferred_time: state.callback_preferred_time.trim() || null,
      input_fingerprint: provisional.input_fingerprint,
      journey_token: provisional.journey_token ?? null,
      idempotency_key: idempotencyKey,
      source: utm.source ?? "website",
      campaign: utm.campaign ?? null,
    };
    try {
      const data = await apiPost<SavedQuotation>("/api/v1/quotations/submit", payload);
      setSaved(data);
      sessionStorage.removeItem(STORAGE_KEY);
      void trackFunnel("quote_complete", 3);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save your quotation.");
    } finally {
      setSubmitting(false);
    }
  }

  async function next() {
    setError(null);
    void trackFunnel("quote_step", step);
    if (step === 0) {
      if (!state.postcode.trim() || !surfaceService(state.surface_type)) return;
      await checkCoverage();
      setStep(1);
    } else if (step === 1) {
      const valid = state.sections.every(s => {
        const values = s.area_sqm ? [Number(s.area_sqm)] : [Number(s.length_m), Number(s.width_m)];
        return values.every(v => Number.isFinite(v) && v > 0);
      });
      if (!valid || !Number.isFinite(totalSqm) || totalSqm <= 0) {
        setError("Enter positive measurements for every section, or remove unused sections.");
        return;
      }
      await showEstimate();
    } else if (step === 2 && !provisional) await calculateProvisional();
  }

  function back() {
    setStep((s) => Math.max(s - 1, 0));
  }

  function chooseAction(intention: QuoteState["intention"]) {
    patch({ intention });
    setError(null);
    setStep(3);
  }

  async function showEstimate() {
    setError(null);
    setStep(2);
    await calculateProvisional();
  }

  useEffect(() => { window.scrollTo({ top: 0, behavior: "instant" }); }, [step, saved]);
  if (measuringVisit) return <MeasuringVisitForm state={state} onBack={() => setMeasuringVisit(false)} />;
  return (
    <div className="quote-journey bg-brand-paper pb-8">
      <div className="site-container max-w-2xl py-4 md:py-8">
        {!saved && <><h1 className="font-display text-2xl font-medium text-brand-ink md:text-3xl">Your instant estimate</h1>
        <p className="mt-1 text-xs text-brand-ink/70">Free estimate · No obligation</p>

        <div className="mt-4" aria-label="Progress">
          <div className="flex items-baseline justify-between gap-3 text-xs">
            <p className="font-semibold uppercase tracking-[0.16em] text-brand-ink">
              {step + 1} of {STEPS.length}
            </p>
            <p className="font-semibold text-brand-ink">{STEPS[step]}</p>
          </div>
          <div className="mt-2 grid grid-cols-4 gap-1.5" aria-hidden>{STEPS.map((label,i)=><span key={label} className={`h-1.5 rounded-full ${i<=step ? "bg-brand-gold" : "bg-brand-line"}`}/>)}</div>
          <ol className="mt-3 hidden grid-cols-4 gap-2 sm:grid">
            {STEPS.map((label, i) => (
              <li
                key={label}
                className={`px-1 py-1 text-center text-[11px] leading-tight ${
                  i === step ? "bg-brand-ink text-white" : i < step ? "bg-brand-gold/40 text-brand-ink" : "text-brand-ink/40"
                }`}
              >
                {label}
              </li>
            ))}
          </ol>
        </div>

        </>}
        <div className="mx-auto mt-4 max-w-2xl rounded-2xl border border-brand-line bg-white p-4 shadow-sm md:p-7">
          {step === 0 && (
            <><StepSurface state={state} patch={patch} /><div className="mt-4 border-t border-brand-line pt-4"><StepLocation state={state} patch={patch} loading={loading} /></div></>
          )}
          {step === 1 && (
            <><StepMeasurements state={state} patch={patch} totalSqm={totalSqm} />
            <div className="mt-3"><button type="button" className="text-sm font-semibold underline underline-offset-4" onClick={() => setMeasuringVisit(true)}>Need help? Request a measuring visit</button></div>
            <div className="mt-8 border-t border-brand-line pt-6"><StepCondition state={state} patch={patch} /></div>
            <div className="mt-4 rounded-xl bg-brand-paper p-3"><StepPrep state={state} patch={patch} /></div>
            {state.covered === false && <p className="mt-4 text-sm text-amber-800">Your postcode is outside our current coverage. Our team may need to review your request.</p>}
            {error && <p role="alert" className="mt-4 text-sm text-red-700">{error}</p>}</>
          )}
          {step === 2 && (
            <StepQuote
              result={provisional}
              loading={loading}
              error={error}
              onRecalc={() => void calculateProvisional()}
              onChoose={chooseAction}
            />
          )}
          {step === 3 && (
            <StepContact
              state={state}
              patch={patch}
              provisional={provisional}
              saved={saved}
              submitting={submitting}
              error={error}
              onSubmit={() => void submitQuotation()}
            />
          )}

          <div className="mt-5 flex items-center gap-3 border-t border-stone-line pt-4">
            {saved ? (
              <Link href="/" className="btn-secondary">
                Return to homepage
              </Link>
            ) : step > 0 ? (
              <button type="button" onClick={back} disabled={step === 0 || loading || submitting} className="btn-secondary disabled:opacity-40">
                Back
              </button>
            ) : null}
            {step < 3 && !(step === 2 && provisional) && !saved && (
              <button
                type="button"
                onClick={() => void next()}
                disabled={loading || (step === 0 && (!state.postcode.trim() || !surfaceService(state.surface_type)))}
                className="btn-primary flex-1 rounded-xl"
              >
                {loading ? "Please wait…" : step === 1 || step === 2 ? "Calculate my estimate" : "Continue"}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function StepLocation({state, patch, loading}: {state: QuoteState; patch: (p: Partial<QuoteState>) => void; loading: boolean}) {
  return <div>
    <label className="block text-sm font-semibold">Postcode
      <input value={state.postcode} disabled={loading} onChange={e=>patch({postcode:e.target.value.toUpperCase(),town:"",covered:null,territoryName:""})} placeholder="e.g. PR2 8EL" autoComplete="postal-code" required className="mt-1 w-full rounded-xl border border-stone-line px-4 py-3 text-base"/>
    </label>
    <p className="mt-2 text-xs text-brand-ink/65">We check your coverage automatically when you continue.</p>
  </div>;
}

function StepSurface({state, patch}: {state: QuoteState; patch: (p: Partial<QuoteState>) => void}) {
  const images = [MEDIA.services["tarmac-restoration"], MEDIA.services["block-paving"], MEDIA.services["imprinted-concrete"]];
  return <div>
    <h2 className="font-display text-xl font-semibold">What would you like to restore?</h2>
    <div className="mt-3 grid gap-2">
      {SURFACE_TYPES.slice(0,3).map((s,i) => <button key={s.value} type="button" aria-pressed={state.surface_type === s.value}
        onClick={() => patch({surface_type:s.value, service_slug: surfaceService(s.value), surface_condition:"good", visible_damage:"", requires_washing:true, customer_washed_already:false})}
        className={`flex min-h-[76px] items-center gap-3 rounded-xl border p-2 text-left transition ${state.surface_type === s.value ? "border-brand-gold bg-brand-paper ring-1 ring-brand-gold" : "border-brand-line"}`}>
        <span className="relative h-16 w-20 shrink-0 overflow-hidden rounded-lg"><Image src={images[i].srcWebp} alt="" fill sizes="80px" className="object-cover"/></span>
        <span className="min-w-0 flex-1"><span className="block text-sm font-semibold">{s.label}</span><span className="mt-0.5 block text-xs text-brand-ink/70">{["Restore the deep black finish","Clean, re-sand and seal","Refresh colour and protection"][i]}</span></span>
        <span aria-hidden className={`mr-1 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border text-xs ${state.surface_type === s.value ? "border-brand-gold bg-brand-gold text-brand-ink" : "border-brand-line"}`}>{state.surface_type === s.value ? "✓" : ""}</span>
      </button>)}
    </div>
    <p className="mt-3 text-xs">Plain concrete or not sure? <Link href="/contact" className="font-semibold underline">Ask our team</Link>.</p>
    {state.surface_type === "imprinted_concrete" && <fieldset className="mt-4 space-y-2"><legend className="text-sm font-semibold">Choose your finish</legend>
      { [["imprinted-concrete-restoration","Clear resealing"],["imprinted-concrete-colour-restoration","Colour restoration and resealing"]].map(([slug,label]) => <label key={slug} className="flex gap-3 text-sm"><input type="radio" name="finish" checked={state.service_slug===slug} onChange={()=>patch({service_slug:slug})}/>{label}</label>)}
    </fieldset>}
  </div>;
}

function StepMeasurements({
  state,
  patch,
  totalSqm,
}: {
  state: QuoteState;
  patch: (p: Partial<QuoteState>) => void;
  totalSqm: number;
}) {
  function updateSection(i: number, field: keyof Section, value: string) {
    const sections = [...state.sections];
    sections[i] = { ...sections[i], [field]: value };
    if (field === "area_sqm" && value) { sections[i].length_m = ""; sections[i].width_m = ""; }
    if ((field === "length_m" || field === "width_m") && value) sections[i].area_sqm = "";
    patch({ sections });
  }

  return (
    <div>
      <h2 className="font-display text-xl font-semibold">Measurements</h2>
      <p className="mt-2 text-sm text-asphalt/70">
        Add rectangular sections or enter total m². Area entered:{" "}
        <strong>{totalSqm > 0 ? `${totalSqm.toFixed(1)} m²` : "—"}</strong>
      </p>
      <div className="mt-3 flex items-center gap-4 rounded-xl bg-brand-paper p-3">
        <svg viewBox="0 0 160 100" className="w-32 shrink-0" role="img" aria-label="Rectangular driveway measurement diagram"><rect x="25" y="8" width="125" height="65" rx="4" fill="#454743"/><path d="M25 83H150 M25 79V87 M150 79V87 M15 8V73 M11 8H19 M11 73H19" stroke="#B28B36" strokeWidth="2"/><text x="88" y="96" textAnchor="middle" fontSize="10" fill="currentColor">Length</text><text x="8" y="40" transform="rotate(-90 8 40)" textAnchor="middle" fontSize="10" fill="currentColor">Width</text></svg>
        <p className="text-xs leading-relaxed">Measure in metres. Split irregular drives into rectangles, or enter the total area directly.</p>
      </div>
      {state.sections.map((section, i) => (
        <div key={i} className="mt-3 grid grid-cols-2 gap-2 rounded-xl border border-stone-line p-3">
          <input
            aria-label="Section name"
            value={section.label}
            onChange={(e) => updateSection(i, "label", e.target.value)}
            className="col-span-2 min-w-0 rounded-lg border border-brand-line px-3 py-2 text-sm"
          />
          <input
            aria-label="Length in metres"
            placeholder="Length (m)"
            inputMode="decimal"
            value={section.length_m}
            onChange={(e) => updateSection(i, "length_m", e.target.value)}
            className="min-w-0 rounded-lg border border-brand-line px-3 py-3 text-base"
          />
          <input
            aria-label="Width in metres"
            placeholder="Width (m)"
            inputMode="decimal"
            value={section.width_m}
            onChange={(e) => updateSection(i, "width_m", e.target.value)}
            className="min-w-0 rounded-lg border border-brand-line px-3 py-3 text-base"
          />
          <input
            aria-label="Area in square metres"
            placeholder="Or area (m²)"
            inputMode="decimal"
            value={section.area_sqm}
            onChange={(e) => updateSection(i, "area_sqm", e.target.value)}
            className="col-span-2 min-w-0 rounded-lg border border-brand-line px-3 py-3 text-base"
          />
        </div>
      ))}
      {state.sections.length > 1 && <button type="button" className="mt-3 mr-4 text-sm underline" onClick={() => patch({sections: state.sections.slice(0, -1)})}>Remove last section</button>}
      <button
        type="button"
        className="mt-3 text-sm font-semibold text-restore-dark"
        onClick={() =>
          patch({
            sections: [...state.sections, { label: `Section ${state.sections.length + 1}`, length_m: "", width_m: "", area_sqm: "" }],
          })
        }
      >
        + Add section
      </button>
    </div>
  );
}

function StepCondition({
  state,
  patch,
}: {
  state: QuoteState;
  patch: (p: Partial<QuoteState>) => void;
}) {
  return (
    <div>
      <h2 className="font-display text-xl font-semibold">Surface condition</h2>
      <ConditionRadios state={state} patch={patch} />
      <details className="mt-3 text-sm"><summary className="cursor-pointer font-medium">Add condition notes (optional)</summary><label className="mt-2 block text-sm">
        {state.surface_type === "block_paving" ? "Notes on weeds, loose blocks or missing sand (optional)" : state.surface_type === "imprinted_concrete" ? "Notes on fading, peeling sealer or cracks (optional)" : "Notes on cracks, oil or moss (optional)"}
        <textarea
          value={state.visible_damage}
          onChange={(e) => patch({ visible_damage: e.target.value })}
          rows={2}
          className="mt-1 w-full rounded-md border border-stone-line px-3 py-2"
        />
      </label></details>
    </div>
  );
}

function ConditionRadios({
  state,
  patch,
}: {
  state: QuoteState;
  patch: (p: Partial<QuoteState>) => void;
}) {
  return (
    <div className="mt-4 space-y-2">
      {CONDITIONS.map((c, index) => (
        <label key={c.value} className={`flex cursor-pointer items-center gap-3 rounded-xl border px-3 py-3 text-sm ${state.surface_condition === c.value ? "border-brand-gold bg-brand-paper ring-1 ring-brand-gold" : "border-stone-line"}`}>
          <input
            type="radio"
            name="condition"
            checked={state.surface_condition === c.value}
            onChange={() => patch({ surface_condition: c.value })}
          />
          {CONDITION_LABELS[state.surface_type]?.[index] ?? c.label}
        </label>
      ))}
    </div>
  );
}

function StepPrep({
  state,
  patch,
}: {
  state: QuoteState;
  patch: (p: Partial<QuoteState>) => void;
}) {
  if (["tarmac-driveway-restoration", "block-paving-cleaning-sealing", "imprinted-concrete-restoration", "imprinted-concrete-colour-restoration"].includes(state.service_slug)) {
    return <div><h2 className="font-display text-xl font-semibold">Preparation</h2><p className="mt-3 text-sm">{state.surface_type === "block_paving" ? "We clean the paving first, then return when dry to resand and seal." : state.surface_type === "imprinted_concrete" ? "We clean and prepare the concrete first, then return when dry for your chosen finish." : "We pressure wash and prepare the tarmac first, then return when dry to restore its colour."}</p></div>;
  }
  return (
    <div>
      <h2 className="font-display text-xl font-semibold">Preparation</h2>
      <p className="mt-2 text-sm text-asphalt/70">
        Coatings need a clean surface. Washing is priced through your existing engine when selected.
      </p>
      <label className="mt-4 flex items-center gap-3">
        <input
          type="checkbox"
          checked={state.requires_washing}
          onChange={(e) => patch({ requires_washing: e.target.checked, customer_washed_already: false })}
        />
        Include professional pressure washing
      </label>
      <label className="mt-3 flex items-center gap-3">
        <input
          type="checkbox"
          checked={state.customer_washed_already}
          onChange={(e) =>
            patch({ customer_washed_already: e.target.checked, requires_washing: e.target.checked ? false : state.requires_washing })
          }
        />
        Already suitably washed — coating visit only
      </label>
    </div>
  );
}

function StepQuote({
  result,
  loading,
  error,
  onRecalc,
  onChoose,
}: {
  result: ProvisionalQuotation | null;
  loading: boolean;
  error: string | null;
  onRecalc: () => void;
  onChoose: (intention: QuoteState["intention"]) => void;
}) {
  if (loading) return <p className="text-center py-12 text-asphalt/70">Calculating your estimate…</p>;
  if (error) return (
    <div role="alert">
      <p className="text-sm text-red-700">{error}</p>
      <div className="mt-4 flex flex-wrap gap-3">
        <Link href="/contact" className="btn-primary">Request a personalised quote</Link>
        <button type="button" className="btn-secondary" onClick={onRecalc}>Try again</button>
      </div>
    </div>
  );
  if (!result) return <p className="text-sm text-asphalt/70">Press Calculate estimate to see your price.</p>;
  return <QuoteResultCard result={result} onChoose={onChoose} />;
}

function QuoteResultCard({
  result,
  onChoose,
}: {
  result: ProvisionalQuotation;
  onChoose: (intention: QuoteState["intention"]) => void;
}) {
  const repairs = Number(result.repair_allowance_gbp ?? 0) > 0;
  const money = (value: string | number | null | undefined) => "£" + Number(value ?? 0).toFixed(2);
  const cleanTitle = (title: string) => title.replace(/Marl Coatings |Creteprint /g, "");
  return (
    <div className="mx-auto max-w-md space-y-4 text-brand-ink">
      <div className="rounded-xl bg-brand-ink p-6 text-center text-white">
        <p className="text-sm font-semibold tracking-wide text-brand-gold">Your SurfaceCoat estimate</p>
        <p className="mt-2 font-display text-5xl font-semibold">{money(result.total_gbp)}</p>
        {result.total_area_sqm != null && <p className="mt-1 text-sm text-white/80">{Number(result.total_area_sqm).toFixed(1)} m² surface area</p>}
        {result.vat_applied && <p className="text-xs">Including VAT</p>}
        {Number(result.discount_percent ?? 0) > 0 && <p className="mt-2 text-sm font-semibold text-brand-gold">{Number(result.discount_percent)}% volume discount · You save {money(result.discount_saving_gbp)}</p>}
        {!repairs && <p className="mt-2 text-sm">Restoration estimate based on your supplied measurements.</p>}
      </div>
      {repairs && <dl className="space-y-2 rounded-md border border-brand-line p-3 text-sm">
        <div className="flex justify-between gap-2"><dt>Fixed restoration price</dt><dd>{money(result.restoration_discounted_gbp)}</dd></div>
        <div className="flex justify-between gap-2"><dt>Included repair allowance</dt><dd>{money(result.repair_allowance_gbp)}</dd></div>
      </dl>}
      <div className="rounded-md bg-brand-paper p-3 text-sm">
        <p className="font-semibold">{repairs ? "Let's confirm your repairs" : "Ready to transform your driveway?"}</p>
        <p className="mt-1">{repairs ? "Your quotation includes a repair allowance. Send us your details and photographs so we can confirm whether any additional repair costs are necessary." : "Send us your details and we'll be in touch to arrange your restoration."}</p>
        {result.requires_review && !repairs && <p className="mt-1">Our team will review your quotation before confirming your booking.</p>}
      </div>
      <button type="button" onClick={() => onChoose(repairs ? "repair_review_requested" : "ready_to_book")} className="w-full rounded-md bg-brand-gold px-4 py-4 font-semibold">{repairs ? "Confirm my repair costs" : "Request my booking"}</button>
      <button type="button" onClick={() => onChoose("callback_requested")} className="w-full rounded-md border border-brand-ink bg-white px-4 py-3 font-semibold">Request a callback</button>
      <div className="text-sm">
        <h3 className="font-semibold">Your price includes</h3>
        <ul className="mt-2 space-y-1">{result.included.map(item => <li key={item.title}>✓ {cleanTitle(item.title)}</li>)}</ul>
      </div>
      <details className="border-t border-brand-line pt-3 text-sm">
        <summary className="cursor-pointer font-semibold">View price breakdown</summary>
        <dl className="mt-3 space-y-2">
          <div className="flex justify-between"><dt>Original restoration price</dt><dd>{money(result.original_total_gbp ?? result.total_gbp)}</dd></div>
          <div className="flex justify-between"><dt>Surface area discount</dt><dd>{money(result.discount_saving_gbp)}</dd></div>
          <div className="flex justify-between"><dt>Discounted restoration price</dt><dd>{money(result.restoration_discounted_gbp ?? result.total_gbp)}</dd></div>
          {repairs && <div className="flex justify-between"><dt>Repair allowance (subject to review)</dt><dd>{money(result.repair_allowance_gbp)}</dd></div>}
          <div className="flex justify-between font-semibold"><dt>Total quotation</dt><dd>{money(result.total_gbp)}</dd></div>
        </dl>
      </details>
      <details className="border-t border-brand-line pt-3 text-sm">
        <summary className="cursor-pointer font-semibold">How your restoration works</summary>
        <ul className="mt-3 space-y-2">{result.visits.map(item => <li key={item.title}><p className="font-semibold">{cleanTitle(item.title)}</p><p>{item.detail}</p></li>)}</ul>
      </details>
      {!repairs && <details className="border-t border-brand-line pt-3 text-sm">
        <summary className="cursor-pointer font-semibold">Other options</summary>
        <button type="button" onClick={() => onChoose("flexible_booking")} className="mt-3 w-full rounded-md border border-brand-line p-3">Request a discounted price (flexible dates)</button>
        <button type="button" onClick={() => onChoose("estimate_requested")} className="mt-2 w-full rounded-md border border-brand-line p-3">Email me my quotation</button>
      </details>}
    </div>
  );
}

function StepContact({
  state,
  patch,
  provisional,
  saved,
  submitting,
  error,
  onSubmit,
}: {
  state: QuoteState;
  patch: (p: Partial<QuoteState>) => void;
  provisional: ProvisionalQuotation | null;
  saved: SavedQuotation | null;
  submitting: boolean;
  error: string | null;
  onSubmit: () => void;
}) {
  const needsPhone = ["ready_to_book", "callback_requested", "flexible_booking", "repair_review_requested"].includes(state.intention);
  const phoneDigits = state.phone.replace(/\D/g, "");
  const formValid =
    provisional &&
    state.full_name.trim().length >= 2 &&
    state.email.includes("@") &&
    state.address_line1.trim().length >= 3 &&
    (!needsPhone || phoneDigits.length >= 8) &&
    (state.intention !== "callback_requested" || state.callback_preferred_time.trim().length >= 2);

  if (saved) {
    const repairs = Number(saved.repair_allowance_gbp ?? 0) > 0;
    const photoHandoff = ["ready_to_book", "repair_review_requested", "flexible_booking"].includes(state.intention);
    return (
      <div className="mx-auto max-w-md space-y-4 text-brand-ink">
        <div className="text-center">
          <span aria-hidden className="mx-auto flex h-10 w-10 items-center justify-center rounded-full border border-brand-gold text-2xl">✓</span>
          <h2 className="mt-2 font-display text-2xl font-semibold">Thank you for choosing SurfaceCoat</h2>
          <p className="mt-1 text-sm">Your request has been received.</p>
          <p className="mt-3 font-display text-4xl">£{Number(saved.total_gbp).toFixed(2)}</p>
          <p className="text-sm">{repairs ? "Quotation including repair allowance" : "Your restoration quotation"}{saved.vat_applied ? " including VAT" : ""}</p>
          {Number(saved.discount_percent ?? 0) > 0 && <p className="text-sm font-semibold text-restore-dark">{Number(saved.discount_percent)}% volume discount · You saved £{Number(saved.discount_saving_gbp).toFixed(2)}</p>}
          <p className="mt-2 text-xs">Reference: {saved.reference}</p>
        </div>
        {photoHandoff && <MessagingHandoff reference={saved.reference} total={saved.total_gbp} repairs={repairs} />}
        <div className="text-sm">
          <h3 className="font-semibold">What happens next?</h3>
          {state.intention === "estimate_requested" ? <p className="mt-2">Keep your quotation for your records and contact us when you are ready.</p> : state.intention === "callback_requested" ? <p className="mt-2">Our team will contact you to discuss your quotation.</p> : <ol className="mt-2 list-decimal space-y-1 pl-5">
            {repairs && <><li>We review your photographs.</li><li>We confirm whether any additional repair costs are necessary.</li></>}
            {state.intention === "flexible_booking" && <li>We discuss available dates and any additional saving.</li>}
            <li>We contact you to arrange your restoration.</li>
          </ol>}
        </div>
        <p className="text-xs text-brand-ink/75">{saved.email_status === "sent" ? "Your quotation has been emailed to you." : saved.email_status === "queued" ? "Your quotation will also be sent by email." : "Our team can help if you need a copy of your quotation."}</p>
        {state.intention !== "estimate_requested" && <p className="text-xs text-brand-ink/75">No appointment is confirmed until we agree a date with you.</p>}
      </div>
    );
  }

  const title =
    state.intention === "repair_review_requested" ? "Confirm your repair costs" : state.intention === "ready_to_book"
      ? "Send a booking request"
      : state.intention === "callback_requested"
        ? "Request a callback"
        : state.intention === "flexible_booking" ? "Request a discounted price" : "Email me my estimate";
  const submitLabel =
    state.intention === "repair_review_requested" ? "Send my repair review request" : state.intention === "ready_to_book"
      ? "Send my enquiry"
      : state.intention === "callback_requested"
        ? "Request my callback"
        : state.intention === "flexible_booking" ? "Send my flexible booking request" : "Email my estimate";

  return (
    <div>
      <h2 className="font-display text-xl font-semibold text-brand-ink">{title}</h2>
      <p className="mt-3 rounded-md bg-stone-wash px-3 py-2 text-sm text-brand-ink/80">
        {[state.address_line1, state.town, state.postcode].filter(Boolean).join(", ") || state.postcode}
      </p>
      {state.intention === "repair_review_requested" && (
        <p className="mt-4 rounded-md border border-brand-gold bg-brand-paper p-4 text-sm">Your quotation includes a repair allowance. We will review photographs to confirm whether any additional repair costs are necessary.</p>
      )}
      <div className="mt-6 grid gap-4">
        <label className="text-sm font-medium">
          Your name
          <input
            required
            autoComplete="name"
            value={state.full_name}
            onChange={(e) => patch({ full_name: e.target.value })}
            className="mt-1 w-full rounded-xl border border-stone-line px-4 py-3 text-base"
          />
        </label>
        <label className="text-sm font-medium">
          Email
          <input
            type="email"
            required
            autoComplete="email"
            value={state.email}
            onChange={(e) => patch({ email: e.target.value })}
            className="mt-1 w-full rounded-md border border-stone-line px-4 py-3"
          />
        </label>
        {needsPhone && (
          <label className="text-sm font-medium">
            Telephone
            <input
              required
              type="tel"
              autoComplete="tel"
              value={state.phone}
              onChange={(e) => patch({ phone: e.target.value })}
              className="mt-1 w-full rounded-md border border-stone-line px-4 py-3"
            />
          </label>
        )}
        {state.intention === "callback_requested" && (
          <label className="text-sm font-medium">
            Best time to call
            <input
              required
              value={state.callback_preferred_time}
              onChange={(e) => patch({ callback_preferred_time: e.target.value })}
              placeholder="Weekday mornings"
              className="mt-1 w-full rounded-md border border-stone-line px-4 py-3"
            />
          </label>
        )}
        <label className="text-sm font-medium">
          Property address
          <input
            required
            autoComplete="street-address"
            value={state.address_line1}
            onChange={(e) => patch({ address_line1: e.target.value })}
            className="mt-1 w-full rounded-md border border-stone-line px-4 py-3"
          />
        </label>
      </div>
      <p className="mt-4 text-sm text-brand-ink/75">
        We use these details to respond to this request.{" "}
        <a href="/privacy" className="underline">
          Privacy notice
        </a>
      </p>
      <label className="mt-3 flex items-start gap-2 text-sm text-brand-ink/80">
        <input
          type="checkbox"
          className="mt-1"
          checked={state.consent_marketing}
          onChange={(e) => patch({ consent_marketing: e.target.checked })}
        />
        Send me occasional news from SurfaceCoat. This is optional.
      </label>
      {error && <p className="mt-4 text-sm text-red-700">{error}</p>}
      {provisional && (
        <button
          type="button"
          className={
            state.intention === "ready_to_book"
              ? "mt-6 w-full rounded-md bg-brand-gold px-6 py-4 text-base font-semibold text-brand-ink disabled:opacity-50"
              : "btn-primary mt-6 w-full disabled:opacity-50"
          }
          disabled={!formValid || submitting}
          onClick={onSubmit}
        >
          {submitting ? "Sending…" : submitLabel}
        </button>
      )}
    </div>
  );
}

function MessagingHandoff({ reference, total, repairs }: { reference: string; total: string | number; repairs: boolean }) {
  const rawPhone = (process.env.NEXT_PUBLIC_BUSINESS_MOBILE ?? "").replace(/[\s()-]/g, "");
  const phone = rawPhone.startsWith("07") ? "+44" + rawPhone.slice(1) : rawPhone;
  const valid = /^\+447\d{9}$/.test(phone);
  const message = "Hi SurfaceCoat, I'd like to discuss my quotation. Reference: " + reference +
    ". Quotation: £" + Number(total).toFixed(2) +
    ". I'd like to discuss booking and send photos of my driveway.";
  return <section className="rounded-md border border-brand-gold bg-white p-3">
    <h3 className="font-display text-xl font-semibold">{repairs ? "Let’s confirm your repairs" : "Send us your driveway photos"}</h3>
    <p className="mt-2 text-sm">{repairs ? "Your quotation already includes an allowance for repairs. Please send a photo of the whole driveway and close-ups of any damage." : "Please send a photo of your whole driveway so we can prepare for your restoration."}</p>
    {valid ? <div className="mt-4 grid gap-3">
      <a className="rounded-md bg-green-700 px-4 py-3 text-center font-semibold text-white" href={"https://wa.me/" + phone.slice(1) + "?text=" + encodeURIComponent(message)}>Send photos via WhatsApp</a>
      <a className="rounded-md bg-blue-700 px-4 py-3 text-center font-semibold text-white" href={"sms:" + phone + "?body=" + encodeURIComponent(message)}>Send photos via text message</a>
      <p className="text-xs">If your messaging app does not prefill the message, include reference {reference}. Attach your photos before sending.</p>
    </div> : <p className="mt-3 text-sm">Our team will contact you to arrange photo review.</p>}

  </section>;
}


function MeasuringVisitForm({state, onBack}: {state: QuoteState; onBack: () => void}) {
  const [details, setDetails] = useState({full_name: state.full_name, email: state.email, phone: state.phone, address_line1: state.address_line1, town: state.town, postcode: state.postcode});
  const [busy, setBusy] = useState(false);
  const [received, setReceived] = useState(false);
  const [error, setError] = useState("");
  async function submit() {
    if (busy) return;
    setBusy(true); setError("");
    try {
      await apiPost("/api/v1/crm/measuring-visits", {...details, surface_type: state.surface_type});
      setReceived(true);
    } catch (err) { setError(err instanceof Error ? err.message : "Please try again."); }
    finally { setBusy(false); }
  }
  return <div className="site-container py-8"><div className="mx-auto max-w-md rounded-md border border-brand-line bg-white p-5">
    {received ? <><h2 className="font-display text-2xl">Measuring visit requested</h2><p className="mt-3">Thank you. Our team will contact you to arrange a suitable date. No visit is booked yet.</p><Link href="/" className="btn-secondary mt-4">Return to homepage</Link></> :
    <form onSubmit={e => {e.preventDefault(); void submit();}} className="space-y-4">
      <h2 className="font-display text-2xl">Request a measuring visit</h2>
      <p className="text-sm">Send us your details and we will contact you to arrange a visit.</p>
      {([["full_name","Your name","text"],["email","Email","email"],["phone","Telephone","tel"],["address_line1","Property address","text"],["town","Town","text"],["postcode","Postcode","text"]] as const).map(([key,label,type]) => <label key={key} className="block text-sm font-medium">{label}<input required={key !== "town"} type={type} value={details[key]} onChange={e => setDetails(prev => ({...prev,[key]:e.target.value}))} className="mt-1 w-full rounded-md border border-brand-line px-3 py-3"/></label>)}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      <button type="submit" disabled={busy} className="btn-primary w-full">{busy ? "Sending…" : "Send my visit request"}</button>
      <button type="button" onClick={onBack} disabled={busy} className="btn-secondary w-full">Back to measurements</button>
    </form>}
  </div></div>;
}
