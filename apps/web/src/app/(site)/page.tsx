import Link from "next/link";
import { BeforeAfterSlider } from "@/components/site/before-after-slider";
import { VolumeOffers } from "@/components/home/volume-offers";
import { CoverageChecker } from "@/components/home/coverage-checker";
import { StockImage } from "@/components/site/stock-image";
import { TransformationGallery } from "@/components/site/transformation-gallery";
import { FAQ_ITEMS, HOW_IT_WORKS, SERVICE_CARDS, WHY_RESTORE } from "@/lib/site-content";
import { RESTORATION_PAIRS, serviceMedia } from "@/lib/media-assets";


export default function HomePage() {
  return (
    <>
      <Hero />
      <Services />
      <VolumeOffers />
      <Transformations />
      <WhyRestore />
      <HowItWorks />
      <Coverage />
      <FaqSection />
      <FinalCta />
    </>
  );
}

function Hero() {
  const example = RESTORATION_PAIRS[0];
  return (
    <section className="bg-brand-ink text-white">
      <div className="site-container grid gap-4 py-5 sm:gap-6 lg:grid-cols-2 lg:items-center lg:gap-x-12 lg:py-14">
        <div className="lg:col-start-1 lg:row-start-1">
          <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-brand-gold sm:text-sm">North West driveway restoration</p>
          <h1 className="mt-2 max-w-xl font-display text-[2rem] font-medium leading-[1.08] tracking-tight sm:text-5xl lg:text-6xl">
            Bring your driveway{" "}<span className="text-brand-gold">back to life.</span>
          </h1>
        </div>
        <div className="min-w-0 lg:col-start-2 lg:row-span-2 lg:row-start-1" data-testid="hero-comparison">
          <BeforeAfterSlider before={example.before} after={example.after} caption="Drag to reveal the difference · Tarmac restoration example" priority dark />
        </div>
        <div className="lg:col-start-1 lg:row-start-2">
          <p className="max-w-lg text-sm leading-relaxed text-white/80 sm:text-lg">Restore faded tarmac, block paving and patterned concrete without replacing a sound driveway.</p>
          <Link href="/quote" className="btn-primary mt-3 w-full sm:w-auto">Get my instant estimate</Link>
          <p className="mt-2 text-xs text-white/75">Free estimate · No contact details needed for your price</p>
          <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm">
            <Link href="#savings" className="inline-flex min-h-11 items-center font-semibold text-brand-gold">Explore size-based savings →</Link>
            <Link href="#transformations" className="inline-flex min-h-11 items-center text-white underline underline-offset-4">More transformations</Link>
          </div>
        </div>
      </div>
      <div className="border-t border-white/15">
        <div className="site-container grid grid-cols-3 divide-x divide-white/15 text-center text-[11px] leading-snug text-white/80 sm:text-sm">
          {["Professional preparation", "Instant online estimates", "No obligation to book"].map(item => <p key={item} className="px-2 py-3">{item}</p>)}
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
