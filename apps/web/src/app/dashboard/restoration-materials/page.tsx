"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { apiGet, apiPut } from "@/lib/api";
import { getToken } from "@/lib/auth-client";

type Product = {
  service_slug: string;
  component: string;
  product_name: string;
  supplier: string;
  unit: string;
  coverage_sqm_per_unit: string;
  pack_size: string;
  pack_price_gbp: string;
  coats: number;
  waste_percent: string;
};
type Component = { component: string; suggested_product_name: string; configured: boolean; product: Product | null };
type Service = { service_slug: string; configured: boolean; components: Component[] };
type Catalogue = { services: Service[]; note: string };
type EstimateLine = { component: string; unit: string; quantity: string; packs: number; consumed_cost_gbp: string; purchase_cost_gbp: string };
type Estimate = { lines: EstimateLine[]; consumed_cost_gbp: string; purchase_cost_gbp: string };
type FormFields = Omit<Product, "service_slug" | "component">;
type Labour = { hours_per_sqm: string; fixed_hours: string; hourly_cost_gbp: string; crew_size: number };
type LabourEntry = { service_slug: string; configured: boolean; labour: Labour | null };
type LabourList = { services: LabourEntry[]; note: string };
const defaultLabour: Labour = { hours_per_sqm: "", fixed_hours: "", hourly_cost_gbp: "", crew_size: 1 };

const labelFor: Record<string, string> = {
  "tarmac-driveway-restoration": "Tarmac recolouring",
  "block-paving-cleaning-sealing": "Block paving cleaning & sealing",
  "imprinted-concrete-restoration": "Imprinted concrete: clear",
  "imprinted-concrete-colour-restoration": "Imprinted concrete: colour",
};
const blank: FormFields = {
  product_name: "", supplier: "", unit: "litre", coverage_sqm_per_unit: "",
  pack_size: "", pack_price_gbp: "", coats: 1, waste_percent: "0",
};

function humanError(error: unknown): string {
  if (error instanceof Error) return error.message;
  return "Could not complete the request.";
}
function money(value: string): string {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP" }).format(parsed) : "—";
}

export default function RestorationMaterialsPage() {
  const [catalogue, setCatalogue] = useState<Catalogue | null>(null);
  const [selected, setSelected] = useState("");
  const [fields, setFields] = useState<FormFields>(blank);
  const [area, setArea] = useState("84");
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [loading, setLoading] = useState(true);
  const [labourList, setLabourList] = useState<LabourList | null>(null);
  const [labourService, setLabourService] = useState("block-paving-cleaning-sealing");
  const [labour, setLabour] = useState<Labour>(defaultLabour);
  const [labourBusy, setLabourBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [estimating, setEstimating] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    const token = getToken();
    if (!token) { setLoading(false); setError("Sign in to manage supplier materials."); return; }
    try {
      const data = await apiGet<Catalogue>("/api/v1/restoration-products", token);
      setCatalogue(data);
      const labourData = await apiGet<LabourList>("/api/v1/restoration-products/labour", token);
      setLabourList(labourData);
    } catch (err) {
      setError(humanError(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const services = catalogue?.services ?? [];
  const chosen = services.flatMap(service => service.components.map(component => ({
    id: service.service_slug + ":" + component.component,
    service, component,
  }))).find(item => item.id === selected);

  function selectProduct(id: string) {
    const item = services.flatMap(service => service.components.map(component => ({
      id: service.service_slug + ":" + component.component, component,
    }))).find(entry => entry.id === id);
    setSelected(id);
    setFields(item ? {
      ...blank,
      product_name: item.component.product?.product_name ?? item.component.suggested_product_name,
      supplier: item.component.product?.supplier ?? "",
      unit: item.component.product?.unit ?? (item.component.component === "joint_sand" ? "kg" : "litre"),
      coverage_sqm_per_unit: item.component.product?.coverage_sqm_per_unit ?? "",
      pack_size: item.component.product?.pack_size ?? "",
      pack_price_gbp: item.component.product?.pack_price_gbp ?? "",
      coats: item.component.product?.coats ?? 1,
      waste_percent: item.component.product?.waste_percent ?? "0",
    } : blank);
    setEstimate(null);
    setMessage("");
    setError("");
  }

  function update<K extends keyof FormFields>(key: K, value: FormFields[K]) {
    setFields(previous => ({ ...previous, [key]: value }));
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!chosen || saving) return;
    setError(""); setMessage(""); setSaving(true);
    try {
      const token = getToken();
      if (!token) throw new Error("Sign in before editing supplier materials.");
      const payload = {
        ...fields,
        coverage_sqm_per_unit: fields.coverage_sqm_per_unit.trim(),
        pack_size: fields.pack_size.trim(),
        pack_price_gbp: fields.pack_price_gbp.trim(),
        waste_percent: fields.waste_percent.trim(),
      };
      if (!payload.coverage_sqm_per_unit || !payload.pack_size || !payload.pack_price_gbp) {
        throw new Error("Enter verified coverage, pack size and price before saving.");
      }
      await apiPut<Product>(
        "/api/v1/restoration-products/" + encodeURIComponent(chosen.service.service_slug)
          + "/" + encodeURIComponent(chosen.component.component),
        payload, token,
      );
      setMessage("Saved supplier specification. Future quotations will use the configured product cost.");
      setEstimate(null);
      await load();
    } catch (err) {
      setError(humanError(err));
    } finally {
      setSaving(false);
    }
  }

  async function preview(serviceSlug: string) {
    setMessage(""); setError(""); setEstimate(null);
    const size = Number(area);
    if (!Number.isFinite(size) || size <= 0 || size > 100000) {
      setError("Enter a valid driveway area in square metres.");
      return;
    }
    setEstimating(true);
    try {
      const token = getToken();
      if (!token) throw new Error("Sign in to preview materials.");
      const result = await apiGet<Estimate>(
        "/api/v1/restoration-products/" + encodeURIComponent(serviceSlug)
          + "/estimate?area_sqm=" + encodeURIComponent(area), token,
      );
      setEstimate(result);
    } catch (err) {
      setError(humanError(err));
    } finally {
      setEstimating(false);
    }
  }

  function selectLabour(serviceSlug: string) {
    setLabourService(serviceSlug);
    const entry = labourList?.services.find(s => s.service_slug === serviceSlug);
    setLabour(entry?.labour ?? defaultLabour);
    setError(""); setMessage("");
  }

  async function saveLabour(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (labourBusy) return;
    setError(""); setMessage(""); setLabourBusy(true);
    try {
      if (!labour.hours_per_sqm.trim() || !labour.fixed_hours.trim() || !labour.hourly_cost_gbp.trim()) {
        throw new Error("Enter verified labour timings and hourly cost.");
      }
      const token = getToken();
      if (!token) throw new Error("Sign in to change labour assumptions.");
      await apiPut("/api/v1/restoration-products/labour/" + encodeURIComponent(labourService), labour, token);
      const data = await apiGet<LabourList>("/api/v1/restoration-products/labour", token);
      setLabourList(data);
      setMessage("Internal labour settings saved for " + (labelFor[labourService] ?? labourService) + ". Customer selling prices are unchanged.");
    } catch (err) { setError(humanError(err)); }
    finally { setLabourBusy(false); }
  }

  const field = (label: string, key: keyof FormFields, options?: { step?: string; min?: string; type?: string }) => (
    <label className="block text-sm font-medium text-slate-700" key={key}>
      {label}
      <input required type={options?.type ?? "text"} step={options?.step} min={options?.min}
        value={fields[key]} onChange={event => {
          const value = key === "coats" ? Number(event.target.value) : event.target.value;
          update(key, value as never);
        }}
        className="mt-1 w-full min-h-11 rounded-lg border border-slate-300 bg-white px-3 py-2 text-base text-slate-900"
      />
    </label>
  );

  return (
    <div className="mx-auto max-w-5xl pb-12">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-emerald-950">Materials & supplier settings</h1>
          <p className="mt-1 text-sm text-slate-600">Configure actual products used by SurfaceCoat before trusting internal job-cost estimates.</p>
        </div>
        <Link href="/dashboard/inventory" className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-emerald-900">
          Inventory
        </Link>
      </div>
      {loading ? <p className="mt-6 text-sm">Loading supplier settings…</p> : null}
      {error ? <p role="alert" className="mt-4 rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-800">{error}</p> : null}
      {message ? <p role="status" className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">{message}</p> : null}
      {catalogue ? (
        <>
          <div className="mt-5 grid gap-3 sm:grid-cols-2">
            {services.map(service => (
              <section key={service.service_slug} className="rounded-xl border border-slate-200 bg-white p-4">
                <h2 className="font-semibold text-slate-900">{labelFor[service.service_slug] ?? service.service_slug}</h2>
                <p className={service.configured ? "mt-1 text-xs text-emerald-700" : "mt-1 text-xs text-amber-800"}>
                  {service.configured ? "All material specifications configured" : "Some materials are unconfigured. Estimates use provisional allowances."}
                </p>
                <div className="mt-3 space-y-2">
                  {service.components.map(component => {
                    const id = service.service_slug + ":" + component.component;
                    return (
                      <button key={id} type="button" onClick={() => selectProduct(id)}
                        aria-pressed={selected === id}
                        className={"w-full rounded-lg border px-3 py-3 text-left text-sm " +
                          (selected === id ? "border-emerald-600 bg-emerald-50" : "border-slate-200 bg-slate-50")}>
                        <span className="block font-medium">{component.product?.product_name ?? component.suggested_product_name}</span>
                        <span className="text-xs text-slate-600">
                          {component.configured ? "Configured · " + money(component.product?.pack_price_gbp ?? "0") + " per pack" : "Setup required"}
                        </span>
                      </button>
                    );
                  })}
                </div>
                <button type="button" disabled={!service.configured || estimating}
                  onClick={() => void preview(service.service_slug)}
                  className="mt-3 w-full min-h-11 rounded-lg bg-emerald-800 px-3 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50">
                  Preview materials for {area || "0"} m²
                </button>
              </section>
            ))}
          </div>

          <div className="mt-5 rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
            <label className="block max-w-xs text-sm font-medium text-slate-700">
              Driveway area (m²)
              <input type="number" min="0.01" max="100000" step="0.01" value={area}
                onChange={event => { setArea(event.target.value); setEstimate(null); }}
                className="mt-1 w-full min-h-11 rounded-lg border border-slate-300 px-3 py-2 text-base" />
            </label>
            {estimate ? (
              <section className="mt-5" aria-label="Material estimate">
                <h2 className="font-semibold text-slate-900">Material estimate</h2>
                <div className="mt-3 grid gap-2 sm:grid-cols-2">
                  {estimate.lines.map(line => (
                    <div key={line.component} className="rounded-lg border border-slate-200 p-3 text-sm">
                      <p className="font-semibold">{line.component.replaceAll("_", " ")}</p>
                      <p>Required: {line.quantity} {line.unit}</p>
                      <p>Full packs: {line.packs}</p>
                      <p>Materials consumed: {money(line.consumed_cost_gbp)}</p>
                      <p>Purchase cost: {money(line.purchase_cost_gbp)}</p>
                    </div>
                  ))}
                </div>
                <p className="mt-3 font-semibold">Consumed: {money(estimate.consumed_cost_gbp)} · Full packs: {money(estimate.purchase_cost_gbp)}</p>
                <p className="mt-1 text-xs text-slate-600">Planning estimates only. Actual site conditions, coverage and stock affect purchase requirements.</p>
              </section>
            ) : null}
          </div>

          <section className="mt-5 rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
            <h2 className="font-semibold text-slate-900">Labour cost settings</h2>
            <p className="mt-1 text-xs text-slate-600">Person-hours per m², fixed setup hours and crew size. These affect internal estimates and approval margins only, not customer quote rates.</p>
            <div className="mt-4 flex flex-wrap gap-2">
              {(labourList?.services ?? []).map(entry => (
                <button key={entry.service_slug} type="button" onClick={() => selectLabour(entry.service_slug)}
                  aria-pressed={labourService === entry.service_slug}
                  className={"rounded-lg border px-3 py-2 text-xs font-medium " +
                    (labourService === entry.service_slug ? "border-emerald-700 bg-emerald-50 text-emerald-900" : "border-slate-200 text-slate-700")}>
                  {labelFor[entry.service_slug] ?? entry.service_slug}{entry.configured ? " ✓" : " (provisional)"}
                </button>
              ))}
            </div>
            {labourList ? <form onSubmit={event => void saveLabour(event)} className="mt-4 grid gap-3 sm:grid-cols-2">
              {([
                ["hours_per_sqm", "Person-hours per m²", "0.0001"],
                ["fixed_hours", "Fixed setup hours per person", "0.01"],
                ["hourly_cost_gbp", "Cost per person-hour (£)", "0.01"],
                ["crew_size", "Crew size", "1"],
              ] as const).map(([key, label, step]) => (
                <label key={key} className="text-sm font-medium text-slate-700">
                  {label}
                  <input required type="number" min={key === "hours_per_sqm" ? "0.0001" : key === "crew_size" ? "1" : "0"}
                    step={step} value={labour[key]} onChange={event => setLabour(previous => ({
                      ...previous, [key]: key === "crew_size" ? Number(event.target.value) : event.target.value,
                    }))} className="mt-1 block min-h-11 w-full rounded-lg border border-slate-300 px-3 py-2 text-base" />
                </label>
              ))}
              <button type="submit" disabled={labourBusy}
                className="min-h-12 rounded-lg bg-emerald-800 px-4 py-3 text-sm font-semibold text-white disabled:opacity-50 sm:col-span-2 sm:w-fit">
                {labourBusy ? "Saving…" : "Save internal labour settings"}
              </button>
            </form> : <p className="mt-2 text-sm text-slate-600">Labour settings unavailable.</p>}
          </section>

          {chosen ? (
            <form onSubmit={event => void save(event)} className="mt-5 rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
              <h2 className="font-semibold text-slate-900">Edit: {labelFor[chosen.service.service_slug]} · {chosen.component.component.replaceAll("_", " ")}</h2>
              <p className="mt-1 text-xs text-amber-800">Only enter verified supplier figures. Saving changes estimated costs on future quotations, not the approved customer selling rate.</p>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                {field("Product name", "product_name")}
                {field("Supplier", "supplier")}
                <label className="block text-sm font-medium text-slate-700">
                  Unit
                  <select value={fields.unit} onChange={event => update("unit", event.target.value)}
                    className="mt-1 w-full min-h-11 rounded-lg border border-slate-300 bg-white px-3 py-2 text-base">
                    <option value="litre">Litre</option><option value="kg">Kilogram</option>
                  </select>
                </label>
                {field("Coverage (m² per litre/kg)", "coverage_sqm_per_unit", { type: "number", step: "0.0001", min: "0.0001" })}
                {field("Pack size (litres/kg)", "pack_size", { type: "number", step: "0.0001", min: "0.0001" })}
                {field("Price per pack (£)", "pack_price_gbp", { type: "number", step: "0.01", min: "0" })}
                {field("Coats", "coats", { type: "number", step: "1", min: "1" })}
                {field("Waste allowance (%)", "waste_percent", { type: "number", step: "0.01", min: "0" })}
              </div>
              <button type="submit" disabled={saving}
                className="mt-5 w-full min-h-12 rounded-lg bg-emerald-800 px-4 py-3 font-semibold text-white disabled:opacity-50 sm:w-auto">
                {saving ? "Saving…" : "Save supplier specification"}
              </button>
            </form>
          ) : null}
          <p className="mt-4 text-xs text-slate-600">{catalogue.note}</p>
        </>
      ) : null}
    </div>
  );
}
