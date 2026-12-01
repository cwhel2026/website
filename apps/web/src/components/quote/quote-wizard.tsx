"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ApiError } from "@/lib/api";
import { apiGet, apiPost } from "@/lib/api";
import { trackFunnel, getStoredUtm } from "@/lib/analytics";

const STORAGE_KEY = "rmd_quote_draft";
const STEPS = ["Location", "Surface", "Measurements", "Condition", "Preparation", "Quote", "Contact"];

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
      void trackFunnel("quote_estimate", 5);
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
      idempotency_key: idempotencyKey,
      source: utm.source ?? "website",
      campaign: utm.campaign ?? null,
    };
    try {
      const data = await apiPost<SavedQuotation>("/api/v1/quotations/submit", payload);
      setSaved(data);
      sessionStorage.removeItem(STORAGE_KEY);
      void trackFunnel("quote_complete", 6);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save your quotation.");
    } finally {
      setSubmitting(false);
    }
  }

  function next() {
    void trackFunnel("quote_step", step);
    if (step === 1 && !surfaceService(state.surface_type)) return;
    if (step === 2 && totalSqm <= 0) {
      setError("Enter at least one measurement section before continuing.");
      return;
    }
    if (step === 4) void showEstimate();
    else if (step === 5 && !provisional) void calculateProvisional();
    else setStep((s) => Math.min(s + 1, STEPS.length - 1));
  }

  function back() {
    setStep((s) => Math.max(s - 1, 0));
  }

  function chooseAction(intention: QuoteState["intention"]) {
    patch({ intention });
    setError(null);
    setStep(6);
  }

  async function showEstimate() {
    setError(null);
    setStep(5);
    await calculateProvisional();
  }

  return (
    <div className="quote-journey bg-brand-paper pb-16">
      <div className="site-container py-8 md:py-14">
        <p className="section-eyebrow">Instant estimate</p>
        <h1 className="mt-2 font-display text-3xl font-medium text-brand-ink md:text-4xl">Your instant estimate</h1>
        <p className="mt-3 max-w-xl text-sm leading-relaxed text-brand-ink/70">
          Get an instant provisional price. If repairs are needed, we'll confirm the final price with you before booking.
        </p>

        <div className="mt-6" aria-label="Progress">
          <div className="flex items-baseline justify-between gap-3 text-xs">
            <p className="font-semibold uppercase tracking-[0.16em] text-brand-ink">
              {step + 1} of {STEPS.length}
            </p>
            <p className="font-semibold text-brand-ink">{STEPS[step]}</p>
          </div>
          <div className="mt-2 h-1 bg-brand-line" aria-hidden>
            <div className="h-full bg-brand-gold" style={{ width: `${((step + 1) / STEPS.length) * 100}%` }} />
          </div>
          <ol className="mt-3 hidden grid-cols-7 gap-2 sm:grid">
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

        <div className="mt-6 border border-brand-line bg-white p-5 md:p-10">
          {step === 0 && (
            <StepLocation
              state={state}
              patch={patch}
              loading={loading}
              error={error}
              onCheck={checkCoverage}
            />
          )}
          {step === 1 && <StepSurface state={state} patch={patch} />}
          {step === 2 && (
            <StepMeasurements state={state} patch={patch} totalSqm={totalSqm} />
          )}
          {step === 3 && <StepCondition state={state} patch={patch} />}
          {step === 4 && <StepPrep state={state} patch={patch} />}
          {step === 5 && (
            <StepQuote
              result={provisional}
              loading={loading}
              error={error}
              onRecalc={() => void calculateProvisional()}
              onChoose={chooseAction}
            />
          )}
          {step === 6 && (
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

          <div className="mt-10 flex flex-wrap justify-between gap-3 border-t border-stone-line pt-6">
            {saved ? (
              <Link href="/" className="btn-secondary">
                Return to homepage
              </Link>
            ) : (
              <button type="button" onClick={back} disabled={step === 0} className="btn-secondary disabled:opacity-40">
                Back
              </button>
            )}
            {step < 6 && !(step === 5 && provisional) && !saved && (
              <button
                type="button"
                onClick={next}
                disabled={step === 0 && !state.postcode.trim()}
                className="btn-primary"
              >
                {step === 5 ? "Calculate estimate" : "Continue"}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function StepLocation({
  state,
  patch,
  loading,
  error,
  onCheck,
}: {
  state: QuoteState;
  patch: (p: Partial<QuoteState>) => void;
  loading: boolean;
  error: string | null;
  onCheck: () => void;
}) {
  return (
    <div>
      <h2 className="font-display text-xl font-semibold">Where is the property?</h2>
      <p className="mt-2 text-sm text-asphalt/70">Enter the property postcode so we can check we cover the area.</p>
      <label className="mt-6 block text-sm font-medium">
        Postcode
        <input
          value={state.postcode}
          onChange={(e) => patch({ postcode: e.target.value.toUpperCase() })}
          className="mt-1 w-full rounded-md border border-stone-line px-4 py-3"
          autoComplete="postal-code"
          required
        />
      </label>
      <label className="mt-4 block text-sm font-medium">
        Town (optional)
        <input
          value={state.town}
          onChange={(e) => patch({ town: e.target.value })}
          className="mt-1 w-full rounded-md border border-stone-line px-4 py-3"
        />
      </label>
      <button type="button" className="btn-secondary mt-4" onClick={onCheck} disabled={loading || !state.postcode.trim()}>
        {loading ? "Checking…" : "Check coverage"}
      </button>
      {state.covered === true && (
        <p className="mt-3 text-sm text-restore-dark">Covered — {state.territoryName}</p>
      )}
      {error && <p className="mt-3 text-sm text-amber-800">{error}</p>}
    </div>
  );
}

function StepSurface({state, patch}: {state: QuoteState; patch: (p: Partial<QuoteState>) => void}) {
  return <div>
    <h2 className="font-display text-xl font-semibold">Choose your surface</h2>
    <div className="mt-6 grid gap-3 sm:grid-cols-2">
      {SURFACE_TYPES.map(s => <button key={s.value} type="button" aria-pressed={state.surface_type === s.value}
        onClick={() => patch({surface_type:s.value, service_slug: surfaceService(s.value), surface_condition:"good", visible_damage:"", requires_washing:true, customer_washed_already:false})}
        className={`min-h-12 border p-4 text-left transition ${state.surface_type === s.value ? "border-brand-ink bg-brand-paper" : "border-brand-line"}`}>
        <span className="font-semibold">{s.label}</span><span className="mt-1 block text-xs text-asphalt/65">{s.hint}</span>
      </button>)}
    </div>
    {state.surface_type === "imprinted_concrete" && <fieldset className="mt-6 space-y-3"><legend className="font-semibold">Choose your finish</legend>
      { [["imprinted-concrete-restoration","Clear resealing"],["imprinted-concrete-colour-restoration","Colour restoration and resealing"]].map(([slug,label]) => <label key={slug} className="flex gap-3"><input type="radio" name="finish" checked={state.service_slug===slug} onChange={()=>patch({service_slug:slug})}/>{label}</label>)}
    </fieldset>}
    {["other","concrete"].includes(state.surface_type) ? <p className="mt-4 text-sm">Please <Link href="/contact" className="underline">contact us for an assessment</Link>. An instant price is not available for this surface.</p> : <p className="mt-4 text-sm">Professional preparation and restoration are included. Continuing does not confirm a booking.</p>}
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
    patch({ sections });
  }

  return (
    <div>
      <h2 className="font-display text-xl font-semibold">Measurements</h2>
      <p className="mt-2 text-sm text-asphalt/70">
        Add rectangular sections or enter total m². Area entered:{" "}
        <strong>{totalSqm > 0 ? `${totalSqm.toFixed(1)} m²` : "—"}</strong>
      </p>
      <div className="mt-4 rounded-lg border border-stone-line bg-stone-wash p-4 text-sm text-asphalt/75">
        <p className="font-semibold text-asphalt">Measurement guide</p>
        <p className="mt-1">
          Measure in metres along the longest edges. For L-shaped drives, split into separate rectangles.
          Final pricing may be adjusted after on-site verification.
        </p>
        <div className="mt-3 max-w-xs rounded border border-dashed border-asphalt/30 bg-white px-4 py-6 text-center text-xs text-asphalt/60">
          Length (m) × width (m) = area (m²)
        </div>
      </div>
      {state.sections.map((section, i) => (
        <div key={i} className="mt-4 grid gap-2 rounded-lg border border-stone-line p-4 md:grid-cols-4">
          <input
            aria-label="Section name"
            value={section.label}
            onChange={(e) => updateSection(i, "label", e.target.value)}
            className="rounded border px-3 py-2 md:col-span-2"
          />
          <input
            placeholder="Length (m)"
            inputMode="decimal"
            value={section.length_m}
            onChange={(e) => updateSection(i, "length_m", e.target.value)}
            className="rounded border px-3 py-2"
          />
          <input
            placeholder="Width (m)"
            inputMode="decimal"
            value={section.width_m}
            onChange={(e) => updateSection(i, "width_m", e.target.value)}
            className="rounded border px-3 py-2"
          />
          <input
            placeholder="Or area (m²)"
            inputMode="decimal"
            value={section.area_sqm}
            onChange={(e) => updateSection(i, "area_sqm", e.target.value)}
            className="rounded border px-3 py-2 md:col-span-4"
          />
        </div>
      ))}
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
      <label className="mt-6 block text-sm">
        {state.surface_type === "block_paving" ? "Notes on weeds, loose blocks or missing sand (optional)" : state.surface_type === "imprinted_concrete" ? "Notes on fading, peeling sealer or cracks (optional)" : "Notes on cracks, oil or moss (optional)"}
        <textarea
          value={state.visible_damage}
          onChange={(e) => patch({ visible_damage: e.target.value })}
          rows={3}
          className="mt-1 w-full rounded-md border border-stone-line px-3 py-2"
        />
      </label>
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
        <label key={c.value} className="flex cursor-pointer items-center gap-3 rounded-lg border border-stone-line px-4 py-3">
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
  return (
    <div className="text-center text-brand-ink">
      <p className="text-sm tracking-wide text-brand-ink/70">Your estimated quotation</p>

      <p className="mt-2 font-display text-4xl font-semibold">
        £{Number(result.total_gbp).toFixed(2)}
        {result.vat_applied ? (
          <span className="text-base font-normal text-brand-ink/60"> including VAT</span>
        ) : null}
      </p>
      <dl className="mx-auto mt-5 max-w-md space-y-2 rounded-md border border-brand-line bg-white p-4 text-left text-sm">
        <div className="flex justify-between gap-2"><dt>Original restoration price</dt><dd className="font-semibold">£{Number(result.original_total_gbp ?? result.total_gbp).toFixed(2)}</dd></div>
        <div className="flex justify-between gap-2"><dt>Surface area discount ({Number(result.discount_percent ?? 0)}%)</dt><dd className="font-semibold text-restore-dark">−£{Number(result.discount_saving_gbp ?? 0).toFixed(2)}</dd></div>
        <div className="flex justify-between gap-2"><dt>Discounted restoration price</dt><dd className="font-semibold">£{Number(result.restoration_discounted_gbp ?? result.total_gbp).toFixed(2)}</dd></div>
        {result.repair_condition_label && (
          <div className="flex justify-between gap-2"><dt>Provisional repair allowance{result.repair_allowance_gbp && Number(result.repair_allowance_gbp) > 0 ? " (subject to assessment)" : ""}</dt><dd className="font-semibold">£{Number(result.repair_allowance_gbp ?? 0).toFixed(2)}</dd></div>
        )}
        <div className="flex justify-between gap-2 border-t border-brand-line pt-2 font-semibold"><dt>Total estimated quotation</dt><dd>£{Number(result.total_gbp).toFixed(2)}</dd></div>
      </dl>
      {Number(result.repair_allowance_gbp ?? 0) > 0 && (
        <p className="mx-auto mt-4 max-w-md rounded-md bg-brand-paper p-4 text-left text-sm leading-relaxed">
          <strong>Happy with your estimated quotation?</strong> Simply send us your details and a member of our team will be in touch.
          We’ll discuss any necessary repairs and may request a few photographs of your driveway to assess the damage and
          confirm your final price before arranging your booking. All repair costs are provisional until assessed.
        </p>
      )}
      <div className="mx-auto mt-6 h-1 w-16 rounded-full bg-brand-gold" />
      <ul className="mx-auto mt-6 max-w-md space-y-3 text-left text-sm">
        {result.included.map((item) => (
          <li key={item.title}>
            <p className="font-semibold">{item.title}</p>
            <p className="text-brand-ink/70">{item.detail}</p>
          </li>
        ))}
      </ul>
      <ul className="mx-auto mt-6 max-w-md space-y-3 text-left text-sm">
        {result.visits.map((item) => (
          <li key={item.title} className="rounded-md border border-brand-gold/50 bg-white px-3 py-2">
            <p className="font-semibold">{item.title}</p>
            <p className="text-brand-ink/70">{item.detail}</p>
          </li>
        ))}
      </ul>
      {result.requires_review && (
        <div className="mx-auto mt-6 max-w-md rounded-md border border-amber-500 bg-amber-50 p-4 text-left text-sm text-amber-950">
          <p className="font-semibold">Quotation review</p>
          <p className="mt-1">Any proposed repair allowance must be reviewed before we confirm a fixed quotation or booking.</p>
        </div>
      )}
      <p className="mx-auto mt-6 max-w-md text-sm leading-relaxed text-brand-ink/75">{result.repairs_note}</p>
      <p className="mx-auto mt-3 max-w-md text-sm leading-relaxed text-brand-ink/75">{result.customer_note}</p>
      <div className="mx-auto mt-8 flex max-w-md flex-col gap-3 text-left">
        {Number(result.repair_allowance_gbp ?? 0) > 0 ? (
          <>
            <button type="button" onClick={() => onChoose("repair_review_requested")} className="w-full rounded-md bg-brand-gold px-6 py-4 text-base font-semibold text-brand-ink hover:brightness-95">Happy with my estimated price</button>
            <button type="button" onClick={() => onChoose("callback_requested")} className="w-full rounded-md border border-brand-ink bg-white px-6 py-4 text-base font-semibold text-brand-ink">Request a callback</button>
          </>
        ) : (
          <>
        <button
          type="button"
          onClick={() => onChoose("ready_to_book")}
          className="w-full rounded-md bg-brand-gold px-6 py-4 text-base font-semibold text-brand-ink hover:brightness-95"
        >
          Happy with my price
        </button>
        <div className="rounded-md border border-brand-gold bg-brand-paper p-4">
          <h3 className="font-display text-xl font-semibold">Flexible on dates? Save on your restoration.</h3>
          <p className="mt-2 text-sm">If you're happy to arrange your restoration for when we're already working in your area, we'll offer you a discounted price.</p>
          <p className="mt-2 text-sm">Our team will contact you personally to discuss available dates and your reduced price.</p>
          <button type="button" onClick={() => onChoose("flexible_booking")} className="mt-4 w-full rounded-md bg-brand-gold px-4 py-3 font-semibold">Request a discounted price</button>
          <p className="mt-2 text-xs">No obligation to book.</p>
        </div>
        <button
          type="button"
          onClick={() => onChoose("callback_requested")}
          className="w-full rounded-md border border-brand-ink bg-white px-6 py-4 text-base font-semibold text-brand-ink"
        >
          Request a callback
        </button>
        <button
          type="button"
          onClick={() => onChoose("estimate_requested")}
          className="w-full rounded-md border border-brand-ink bg-white px-6 py-4 text-base font-semibold text-brand-ink"
        >
          Email me my estimate
        </button>
          </>
        )}
      </div>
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
    const steps =
      saved.next_step_items && saved.next_step_items.length > 0
        ? saved.next_step_items
        : [
            "Our team reviews your enquiry and may request photographs of any damage.",
            "We contact you to agree a visit.",
            "Nothing is booked until we confirm it with you.",
          ];
    return (
      <div className="border border-brand-line bg-brand-paper p-5 sm:p-8">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-ink/70">SurfaceCoat</p>
        <h2 className="mt-3 font-display text-3xl font-medium leading-tight text-brand-ink">
          {saved.confirmation_heading || "Thank you for choosing SurfaceCoat"}
        </h2>
        <p className="mt-4 text-base leading-relaxed text-brand-ink/80">{saved.next_steps}</p>
        <dl className="mt-6 grid gap-3 border-y border-brand-line py-4 sm:grid-cols-2">
          <div>
            <dt className="text-xs font-semibold uppercase tracking-[0.14em] text-brand-ink/60">Estimated price</dt>
            {Number(saved.discount_percent ?? 0) > 0 && (
              <div className="mt-1 text-sm text-brand-ink/60 line-through">£{Number(saved.original_total_gbp).toFixed(2)}</div>
            )}
            <dd className="mt-1 font-display text-2xl text-brand-ink">£{Number(saved.total_gbp).toFixed(2)}</dd>
            {Number(saved.discount_percent ?? 0) > 0 && (
              <p className="mt-1 text-sm font-semibold text-restore-dark">{Number(saved.discount_percent)}% volume discount · You saved £{Number(saved.discount_saving_gbp).toFixed(2)}</p>
            )}
          </div>
          <div>
            <dt className="text-xs font-semibold uppercase tracking-[0.14em] text-brand-ink/60">Quotation reference</dt>
            <dd className="mt-1 font-semibold text-brand-ink">{saved.reference}</dd>
          </div>
        </dl>
        {["ready_to_book", "repair_review_requested", "flexible_booking"].includes(state.intention) && (
          <MessagingHandoff reference={saved.reference} total={saved.total_gbp} />
        )}
        <h3 className="mt-6 text-sm font-semibold uppercase tracking-[0.14em] text-brand-ink">What happens next</h3>
        <ol className="mt-3 space-y-2">
          {steps.map((item, index) => (
            <li key={item} className="flex gap-3 text-sm leading-relaxed text-brand-ink/80">
              <span className="mt-0.5 inline-flex h-6 w-6 shrink-0 items-center justify-center bg-brand-gold text-xs font-semibold text-brand-ink">
                {index + 1}
              </span>
              {item}
            </li>
          ))}
        </ol>
        <p className="mt-6 text-sm text-brand-ink/75">
          <p className="mt-3 text-sm">{saved.email_status === "sent" ? "We've emailed your request details to you." : saved.email_status === "queued" ? "An email with your estimate and next steps is queued for delivery. Your request is saved." : "Your request is saved. If an email does not arrive, our team can check it for you."}</p>
          {state.intention === "repair_review_requested"
            ? "This is an estimated quotation request, not a confirmed booking. We'll agree your final price before arranging any visit."
            : "This is a booking request. Your visit is not booked until we agree it with you."}
        </p>
      </div>
    );
  }

  const title =
    state.intention === "repair_review_requested" ? "Request your quotation" : state.intention === "ready_to_book"
      ? "Send a booking request"
      : state.intention === "callback_requested"
        ? "Request a callback"
        : state.intention === "flexible_booking" ? "Request a discounted price" : "Email me my estimate";
  const submitLabel =
    state.intention === "repair_review_requested" ? "Request my quotation" : state.intention === "ready_to_book"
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
        <p className="mt-4 rounded-md border border-brand-gold bg-brand-paper p-4 text-sm">Our team will review your enquiry, discuss any repairs and may ask for photographs to confirm your final price. No booking or fixed price is confirmed yet.</p>
      )}
      <div className="mt-6 grid gap-4">
        <label className="text-sm font-medium">
          Your name
          <input
            required
            autoComplete="name"
            value={state.full_name}
            onChange={(e) => patch({ full_name: e.target.value })}
            className="mt-1 w-full rounded-md border border-stone-line px-4 py-3"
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

function MessagingHandoff({ reference, total }: { reference: string; total: string | number }) {
  const rawPhone = (process.env.NEXT_PUBLIC_BUSINESS_MOBILE ?? "").replace(/[\s()-]/g, "");
  const phone = rawPhone.startsWith("07") ? "+44" + rawPhone.slice(1) : rawPhone;
  const valid = /^\+447\d{9}$/.test(phone);
  const message = "Hi SurfaceCoat, I'd like to discuss my estimated quotation. Reference: " + reference +
    ". Estimated price: £" + Number(total).toFixed(2) +
    ". I'd like to discuss booking and send photos of my driveway.";
  return <section className="mt-6 rounded-md border border-brand-gold bg-white p-4">
    <h3 className="font-display text-xl font-semibold">Send us your driveway photos</h3>
    <p className="mt-2 text-sm">Please include a photo of the whole surface and close-ups of any cracks, potholes or other damage. We will review them and confirm your final price before booking.</p>
    {valid ? <div className="mt-4 grid gap-3">
      <a className="rounded-md bg-green-700 px-4 py-3 text-center font-semibold text-white" href={"https://wa.me/" + phone.slice(1) + "?text=" + encodeURIComponent(message)}>Continue on WhatsApp</a>
      <a className="rounded-md bg-blue-700 px-4 py-3 text-center font-semibold text-white" href={"sms:" + phone + "?body=" + encodeURIComponent(message)}>Continue in Messages</a>
      <p className="text-xs">If your messaging app does not prefill the message, include reference {reference}. Attach your photos before sending.</p>
    </div> : <p className="mt-3 text-sm">Your enquiry is saved. Our team will contact you to arrange photo review.</p>}
    <p className="mt-3 text-xs">No payment or booking is confirmed at this stage.</p>
  </section>;
}
