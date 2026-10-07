import {
  BeforeAfter,
  Button,
  ConsultationCTA,
  Eyebrow,
  PhotoPlaceholder,
  PreserveToggle,
  SectionIntro,
} from "../components/Site";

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
            functional breathing.
          </p>
          <div className="button-row">
            <Button>Start Your Rhinoplasty Consultation</Button>
            <Button variant="text" href="/rhinoplasty">
              Explore the Clinical Approach
            </Button>
          </div>
          <div className="flagship-hero__credentials">
            <span>MS (ENT), DNB (ENT), DORL</span>
            <span>MMC Reg. No. 82635</span>
          </div>
        </div>
        <div className="flagship-hero__media">
          <PhotoPlaceholder
            className="real-photo--portrait"
            label="Approved authority portrait of Dr. Jyotsna"
          />
          <span className="photo-direction">Direct · calm · assured · natural light</span>
        </div>
      </section>

      <section className="proof-strip" aria-label="Clinical experience">
        <article>
          <strong>25+</strong>
          <span>Years of surgical experience</span>
        </article>
        <article>
          <strong>1,000+</strong>
          <span>Rhinoplasty surgeries</span>
        </article>
        <article>
          <strong>Stuttgart</strong>
          <span>Specialist training in Germany</span>
        </article>
      </section>

      <section className="page-section page-section--ivory">
        <SectionIntro
          eyebrow="An integrated specialist practice"
          title="Appearance and breathing are one clinical system."
          copy="Care begins with individual anatomy—not a trend, template or predetermined technique."
        />
        <div className="pathway-grid">
          <article className="pathway-card pathway-card--editorial">
            <span>01 · Rhinoplasty</span>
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
            <div>
              <h3>Advanced diagnosis for airway, ear, hearing and balance.</h3>
              <p>
                Structured pathways for sinus care, microscopic ear surgery, audiology, vertigo,
                allergy and pediatric ENT.
              </p>
              <Button variant="secondary">Explore ENT Care</Button>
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
        <PreserveToggle />
      </section>

      <section className="page-section page-section--stone" id="cases">
        <div className="case-feature">
          <div>
            <SectionIntro
              eyebrow="Real outcomes · Clinical documentation"
              title="Every result begins with different anatomy."
              copy="Before-and-after imagery is presented with matched views, patient consent and no outcome-changing retouching."
            />
            <Button href="/rhinoplasty#cases" variant="secondary">
              View Clinical Case Library
            </Button>
          </div>
          <BeforeAfter />
        </div>
      </section>

      <section className="doctor-feature" id="doctor">
        <PhotoPlaceholder label="Approved consultation photography" />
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
              <dd>MS (ENT), DNB (ENT), DORL</dd>
            </div>
            <div>
              <dt>Registration</dt>
              <dd>MMC Reg. No. 82635</dd>
            </div>
            <div>
              <dt>International training</dt>
              <dd>Rhinoplasty &amp; Facial Plastic Surgery · Stuttgart, Germany</dd>
            </div>
          </dl>
        </div>
      </section>

      <ConsultationCTA />
    </main>
  );
}
