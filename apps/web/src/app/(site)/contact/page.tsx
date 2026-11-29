import Link from "next/link";

export const metadata = {
  title: "Contact",
  description: "Talk to SurfaceCoat about your driveway, get a free restoration estimate or discuss a commercial project.",
};

export default function ContactPage() {
  return (
    <>
      <header className="bg-brand-ink text-white">
        <div className="site-container py-14 md:py-20">
          <p className="section-eyebrow text-brand-gold">Let’s talk about your surface</p>
          <h1 className="mt-4 max-w-2xl font-display text-5xl leading-tight md:text-6xl">A fresh start for your driveway.</h1>
          <p className="mt-5 max-w-xl text-lg text-white/75">Ready for an estimate, or just have a question? Choose the easiest way to get started.</p>
        </div>
      </header>
      <div className="site-container grid gap-6 py-14 md:grid-cols-3 md:py-20">
        <article className="rounded-xl border border-brand-line bg-white p-7">
          <h2 className="font-display text-3xl">Get a price</h2>
          <p className="mt-4 text-base text-brand-ink/75">Tell us about your surface and its size. See your estimate and any applicable larger-area saving before requesting a booking.</p>
          <Link href="/quote" className="btn-primary mt-6">Get my instant estimate</Link>
        </article>
        <article className="rounded-xl border border-brand-line bg-white p-7">
          <h2 className="font-display text-3xl">Ask a question</h2>
          <p className="mt-4 text-base text-brand-ink/75">Unsure which treatment you need? Email your postcode, a description and, if you have them, a few photographs.</p>
          <a href="mailto:bookings@surfacecoat.co.uk" className="mt-6 inline-flex min-h-12 max-w-full items-center break-all font-semibold underline underline-offset-4">bookings@surfacecoat.co.uk</a>
        </article>
        <article className="rounded-xl bg-brand-ink p-7 text-white">
          <h2 className="font-display text-3xl">A bigger project?</h2>
          <p className="mt-4 text-base text-white/75">Car parks, forecourts, yards and commercial spaces. Tell us about the site so we can discuss the scope and access.</p>
          <Link href="/commercial" className="btn-on-dark mt-6">Discuss a commercial project</Link>
        </article>
        <p className="text-sm text-brand-ink/65 md:col-span-3">Estimates are free. Your appointment is confirmed separately once the work, access and timing are agreed.</p>
      </div>
    </>
  );
}
