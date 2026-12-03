import Link from "next/link";
import Image from "next/image";
import { VolumeOffers } from "@/components/home/volume-offers";
import { CoverageChecker } from "@/components/home/coverage-checker";
import { StockImage } from "@/components/site/stock-image";
import { TransformationGallery } from "@/components/site/transformation-gallery";
import { FAQ_ITEMS, HOW_IT_WORKS, SERVICE_CARDS, WHY_RESTORE } from "@/lib/site-content";
import { MEDIA, serviceMedia } from "@/lib/media-assets";


export default function HomePage() {
  return (
    <>
      <Hero />
      <Transformations />
      <Services />
      <VolumeOffers />
      <WhyRestore />
      <HowItWorks />
      <Coverage />
      <FaqSection />
      <FinalCta />
    </>
  );
}

function Hero() {
  return (
    <section className="bg-brand-ink text-white">
      <div className="site-container grid gap-7 py-8 md:gap-12 md:py-16 lg:grid-cols-[1fr_1.05fr] lg:items-center">
        <div>
          <p className="text-sm font-semibold uppercase tracking-[0.16em] text-brand-gold">Driveway restoration across the North West</p>
          <h1 className="mt-5 max-w-xl font-display text-[2.65rem] font-medium leading-[1.06] tracking-tight sm:text-6xl lg:text-7xl">
            Bring your driveway{" "}<span className="text-brand-gold">back to life.</span>
          </h1>
          <p className="mt-6 max-w-lg text-lg leading-relaxed text-white/75">
            Faded tarmac? Tired block paving? Restore the colour and finish of your existing driveway without replacing a sound surface.
          </p>
          <div className="mt-6 flex flex-col gap-3 sm:flex-row">
            <Link href="/quote" className="btn-primary">Get my instant estimate</Link>
            <Link href="#transformations" className="btn-on-dark">See before &amp; after</Link>
          </div>
          <p className="mt-4 text-sm text-white/65">Free online estimate · No contact details needed for your price</p>
          <div className="mt-5 border-t border-white/15 pt-4">
            <Link href="#savings" className="inline-flex min-h-11 items-center gap-3 text-base font-semibold text-brand-gold">
              <span className="flex h-9 w-9 items-center justify-center rounded-full border border-brand-gold/40" aria-hidden="true">%</span>
              Larger driveway? Unlock automatic size-based savings
            </Link>
          </div>
        </div>
        <div className="relative mb-5 lg:mb-0">
          <div className="relative aspect-[4/3] overflow-hidden rounded-2xl sm:aspect-[5/4]">
            <Image src={MEDIA.hero.srcWebp} alt={MEDIA.hero.alt} fill priority className="object-cover" sizes="(max-width: 1024px) 100vw, 50vw" />
          </div>
          <div className="relative mx-4 -mt-14 rounded-xl border border-white/15 bg-[#252723] p-5 shadow-xl sm:mx-6">
            <p className="text-sm uppercase tracking-widest text-brand-gold">A fresh finish for your existing surface</p>
            <p className="mt-2 font-display text-2xl">Restore rather than replace.</p>
            <Link href="/transformations" className="mt-2 inline-flex min-h-11 items-center text-sm font-semibold underline underline-offset-4">Compare restoration finishes</Link>
          </div>
        </div>
      </div>
      <div className="border-t border-white/15">
        <div className="site-container grid grid-cols-1 divide-y divide-white/15 text-sm text-white/80 sm:grid-cols-3 sm:divide-x sm:divide-y-0">
          {["Professional preparation included where required", "Instant estimates for eligible surfaces", "No obligation to request a booking"].map(item => <p key={item} className="py-4 text-center sm:px-4">{item}</p>)}
        </div>
      </div>
    </section>
  );
}

function Transformations() {
  return (
    <section className="site-container py-14 md:py-20" id="transformations">
      <div className="grid gap-8 lg:grid-cols-[0.8fr_1.2fr] lg:items-start">
        <div>
          <p className="section-eyebrow">Transformations</p>
          <h2 className="mt-3 font-display text-3xl font-medium leading-tight md:text-4xl">
            See the difference restoration can make.
          </h2>
          <p className="mt-4 text-sm leading-relaxed text-brand-ink/75">
            Explore our restoration examples. Drag the slider to compare the surface before and after.
          </p>
        </div>
        <TransformationGallery />
      </div>
      <div className="mt-6 flex flex-wrap items-center gap-4"><Link href="/quote" className="btn-primary">Get a price for my driveway</Link><Link href="/transformations" className="inline-flex min-h-11 items-center text-sm font-semibold underline underline-offset-4">More comparisons</Link></div>
    </section>
  );
}

function Services() {
  return (
    <section className="border-y border-brand-line bg-white py-14 md:py-20" id="services">
      <div className="site-container">
        <p className="section-eyebrow">Our services</p>
        <h2 className="mt-3 max-w-xl font-display text-3xl font-medium md:text-4xl">
          Choose your surface.
        </h2>
        <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {SERVICE_CARDS.map((service) => {
            const quoteSlug = ({ "tarmac-restoration": "tarmac-driveway-restoration", "block-paving": "block-paving-cleaning-sealing", "imprinted-concrete": "imprinted-concrete-restoration" } as Record<string, string>)[service.slug];
            const image = serviceMedia(service.slug);
            return (
              <article key={service.slug} className="group flex flex-col overflow-hidden rounded-xl border border-brand-line bg-white transition-shadow hover:shadow-lg">
                {image ? (
                  <StockImage asset={image} aspect="aspect-[16/10]" sizes="(max-width: 1024px) 100vw, 33vw" />
                ) : (
                  <p
                    className="flex aspect-[16/10] items-end bg-brand-ink p-4 text-xs uppercase tracking-[0.14em] text-white/70"
                    role="img"
                    aria-label={`${service.name}. Verified photography is not approved yet.`}
                  >
                    Photograph pending approval
                  </p>
                )}
                <div className="flex flex-1 flex-col p-5">
                  <h3 className="font-display text-2xl font-medium">{service.name}</h3>
                  <p className="mt-2 flex-1 text-sm leading-relaxed text-brand-ink/70">{service.blurb}</p>
                  <div className="mt-5 flex flex-wrap items-center gap-3">
                    {quoteSlug && <Link href={`/quote?service=${quoteSlug}`} className="btn-primary">Get estimate</Link>}
                    <Link href={service.href} className="inline-flex min-h-11 items-center text-sm font-semibold underline underline-offset-4">{quoteSlug ? "Learn more" : "Explore service"}</Link>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
}

function WhyRestore() {
  return (
    <section className="site-container py-14 md:py-20">
      <p className="section-eyebrow">Why restore rather than replace?</p>
      <h2 className="mt-3 max-w-2xl font-display text-3xl font-medium md:text-4xl">
        Keep a sound driveway. Refresh what people see.
      </h2>
      <p className="mt-4 max-w-2xl text-sm leading-relaxed text-brand-ink/75">
        Restoration can suit a driveway whose construction is still sound. We assess the condition first and recommend the right treatment for your surface.
      </p>
      <ul className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {WHY_RESTORE.map((point) => (
          <li key={point} className="border-t-2 border-brand-gold pt-4 text-sm font-medium leading-relaxed">
            {point}
          </li>
        ))}
      </ul>
    </section>
  );
}

function HowItWorks() {
  return (
    <section className="bg-brand-ink py-14 text-white md:py-20" id="how-it-works">
      <div className="site-container">
        <p className="section-eyebrow text-brand-gold">How it works</p>
        <h2 className="mt-3 font-display text-3xl font-medium md:text-4xl">From instant estimate to a fresh finish.</h2>
        <ol className="mt-10 grid gap-8 md:grid-cols-4">
          {HOW_IT_WORKS.map((step, index) => (
            <li key={step.title}>
              <p className="font-display text-3xl text-brand-gold">0{index + 1}</p>
              <p className="mt-3 font-semibold">{step.title}</p>
              <p className="mt-2 text-sm leading-relaxed text-white/70">{step.detail}</p>
            </li>
          ))}
        </ol>
        <p className="mt-8 max-w-2xl text-sm leading-relaxed text-white/70">
          Coating appointments depend on suitable weather and surface conditions.
        </p>
        <Link href="/how-it-works" className="btn-on-dark mt-6">
          Read the process
        </Link>
      </div>
    </section>
  );
}

function Coverage() {
  return (
    <section className="site-container py-14 md:py-20" id="coverage">
      <p className="section-eyebrow">Areas we cover</p>
      <h2 className="mt-3 max-w-2xl font-display text-3xl font-medium md:text-4xl">
        Your local driveway restoration team.
      </h2>
      <p className="mt-4 max-w-2xl text-sm leading-relaxed text-brand-ink/75">
        Find out if we cover your property, then get an estimate tailored to your surface.
      </p>
      <div className="mt-8">
        <CoverageChecker />
      </div>
    </section>
  );
}

function FaqSection() {
  return (
    <section className="border-t border-brand-line bg-white py-14 md:py-20" id="faq">
      <div className="site-container">
        <p className="section-eyebrow">Questions</p>
        <h2 className="mt-3 font-display text-3xl font-medium md:text-4xl">A few things you might be wondering.</h2>
        <div className="mt-8 divide-y divide-brand-line border-y border-brand-line">
          {FAQ_ITEMS.map((item) => (
            <details key={item.q} className="group py-5">
              <summary className="cursor-pointer py-1 font-semibold">{item.q}</summary>
              <p className="mt-3 max-w-3xl text-base leading-relaxed text-brand-ink/75">{item.a}</p>
            </details>
          ))}
        </div>
        <Link href="/faq" className="mt-6 inline-flex min-h-11 items-center text-sm font-semibold">
          All questions
        </Link>
      </div>
    </section>
  );
}

function FinalCta() {
  return (
    <section className="bg-brand-gold text-brand-ink">
      <div className="site-container py-16 md:py-20">
        <h2 className="max-w-xl font-display text-4xl font-medium leading-[1.02] md:text-5xl">
          Give your driveway a second life.
        </h2>
        <p className="mt-4 text-lg">Get your free instant estimate today.</p>
        <Link href="/quote" className="mt-8 inline-flex min-h-12 items-center bg-brand-ink px-6 py-3.5 text-sm font-semibold text-white">
          Get my instant estimate
        </Link>
      </div>
    </section>
  );
}
