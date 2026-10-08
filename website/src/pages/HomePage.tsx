import {
  BeforeAfter,
  Button,
  ConsultationCTA,
  Eyebrow,
  PhotoPlaceholder,
  SectionIntro,
} from "../components/Site";
import { clinic, featuredCase } from "../data/clinic";

export function HomePage() {
  return (
    <main>
      <section className="flagship-hero">
        <div className="flagship-hero__copy">
          <Eyebrow>Rhinoplasty · Facial Plastic Surgery · ENT</Eyebrow>
          <h1>Rhinoplasty by Dr. Jyotsna Jagtap</h1>
          <p className="flagship-hero__philosophy">Where Form and Function Work Together</p>
          <p className="flagship-hero__body">
            An individualized surgical approach shaped by anatomy, natural facial harmony and
            functional breathing at {clinic.name}, {clinic.locationShort}.
          </p>
          <div className="button-row">
            <Button href="/consultation/rhinoplasty">Start Your Rhinoplasty Consultation</Button>
            <Button variant="text" href="/rhinoplasty">
              Explore the Clinical Approach
            </Button>
          </div>
          <div className="flagship-hero__credentials">
            <span>{clinic.qualifications}</span>
            <span>{clinic.mmc}</span>
          </div>
        </div>
        <div className="flagship-hero__media">
          <PhotoPlaceholder
            className="real-photo--portrait real-photo--hero"
            label="Dr. Jyotsna Jagtap in clinic"
            src={clinic.images.portrait}
          />
        </div>
      </section>

      <section className="proof-strip proof-strip--contact" aria-label="Clinic contact">
        <article>
          <strong>Thane West</strong>
          <span>Kapurbawdi · Krishna Tower · Above Sanman Hotel</span>
        </article>
        <article>
          <strong>
            <a href={`tel:${clinic.phonePrimaryTel}`}>+91 91674 31556</a>
          </strong>
          <span>
            Clinic desk · <a href={`mailto:${clinic.email}`}>{clinic.email}</a>
          </span>
        </article>
        <article>
          <strong>Mon–Sat</strong>
          <span>11:00 AM–2:00 PM · 6:30 PM–9:00 PM · Sunday closed</span>
        </article>
      </section>

      <section className="page-section page-section--ivory integrated-practice-section">
        <SectionIntro
          eyebrow="An integrated specialist practice"
          title="Appearance and breathing are one clinical system."
          copy="Care begins with individual anatomy—not a trend, template or predetermined technique."
        />
        <div className="pathway-grid">
          <article className="pathway-card pathway-card--editorial">
            <span>01 · Rhinoplasty</span>
            <img
              className="pathway-card__image"
              src="/images/rhinoplasty-illustration.jpg"
              alt="Illustration of rhinoplasty planning"
            />
            <div>
              <h3>Natural form. Stable structure. Functional breathing.</h3>
              <p>
                Primary, preservation, revision and post-traumatic approaches selected according
                to clinical need.
              </p>
              <Button href="/rhinoplasty" variant="secondary">
                Explore Rhinoplasty
              </Button>
            </div>
          </article>
          <article className="pathway-card pathway-card--diagnostic" id="ent">
            <span>02 · Specialist ENT care</span>
            <img
              className="pathway-card__image"
              src="/images/ent-care-illustration.jpg"
              alt="Illustration of ENT care for the nose, throat and ear"
            />
            <div>
              <h3>Advanced diagnosis for airway, ear, hearing and balance.</h3>
              <p>
                Structured pathways for sinus care, microscopic ear surgery, audiology, vertigo,
                allergy and pediatric ENT.
              </p>
              <Button href="/ent" variant="secondary">
                Explore ENT Care
              </Button>
            </div>
          </article>
        </div>
      </section>

      <section className="page-section page-section--dark philosophy-feature">
        <div>
          <Eyebrow light>Clinical philosophy</Eyebrow>
          <h2>“Your nose should belong to your face.”</h2>
          <p>
            The aim is considered improvement: respecting identity, balancing proportion and
            protecting the foundations required for long-term function.
          </p>
        </div>
        <div className="home-approach-summary">
          <article>
            <span>Preserve</span>
            <p>Conserve stable native structures where anatomy makes that clinically appropriate.</p>
          </article>
          <article>
            <span>Reconstruct</span>
            <p>Reconstruct foundations where necessary to support function and form.</p>
          </article>
        </div>
      </section>

      <section className="page-section page-section--stone homepage-case-section" id="cases">
        <div className="case-feature">
          <div>
            <SectionIntro
              eyebrow="Real outcomes · Clinical documentation"
              title="Every result begins with different anatomy."
              copy="Before-and-after imagery is presented with matched views and no outcome-changing retouching. Individual results vary."
            />
            <Button href="/rhinoplasty/cases" variant="secondary">
              View Clinical Case Library
            </Button>
          </div>
          <BeforeAfter
            caseLabel={featuredCase.label}
            beforeSrc={clinic.images.caseBefore}
            afterSrc={clinic.images.caseAfter}
          />
        </div>
      </section>

      <section className="doctor-feature" id="doctor">
        <PhotoPlaceholder
          className="real-photo--consultation"
          label="Dr. Jyotsna Jagtap during patient consultation"
          src={clinic.images.consultation}
        />
        <div>
          <Eyebrow>Dr. Jyotsna Jagtap</Eyebrow>
          <h2>Clinical judgement before technique.</h2>
          <p>
            Surgical planning considers facial proportion, breathing, structural support, tissue
            characteristics and what can realistically be improved.
          </p>
          <dl>
            <div>
              <dt>Qualifications</dt>
              <dd>{clinic.qualifications}</dd>
            </div>
            <div>
              <dt>Registration</dt>
              <dd>{clinic.mmc}</dd>
            </div>
            <div>
              <dt>Clinic</dt>
              <dd>{clinic.locationShort}</dd>
            </div>
          </dl>
        </div>
      </section>

      <ConsultationCTA />
    </main>
  );
}
