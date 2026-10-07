import {
  BeforeAfter,
  Button,
  ConsultationCTA,
  Eyebrow,
  PhotoPlaceholder,
  PreserveToggle,
  SectionIntro,
} from "../components/Site";

export function PreservationPage() {
  return (
    <main>
      <section className="article-hero">
        <div>
          <Eyebrow>Preservation Rhinoplasty</Eyebrow>
          <h1>Preserve what is stable. Change what is necessary.</h1>
          <p>
            A set of surgical concepts intended to conserve selected native nasal structures where
            individual anatomy makes that appropriate.
          </p>
          <Button>Discuss Your Anatomy</Button>
        </div>
        <PhotoPlaceholder label="Approved clinical profile photography" />
      </section>

      <section className="answer-section">
        <div>
          <Eyebrow>Concise clinical answer</Eyebrow>
          <h2>What is preservation rhinoplasty?</h2>
        </div>
        <div>
          <p className="lead">
            Preservation rhinoplasty is not one operation and it is not a universal solution.
          </p>
          <p>
            The term describes techniques that seek to retain selected native structures rather
            than routinely dismantling and rebuilding them. Suitability depends on the nasal
            framework, airway, skin and the correction required.
          </p>
          <div className="medical-meta">
            <span>Medically reviewed by Dr. Jyotsna Jagtap</span>
            <span>MMC Reg. No. 82635 · Updated [Month Year]</span>
          </div>
        </div>
      </section>

      <section className="page-section page-section--dark philosophy-feature">
        <div>
          <Eyebrow light>Technique selection</Eyebrow>
          <h2>Preservation is a choice made by anatomy.</h2>
          <p>
            When native structures cannot provide the required support or correction, structural
            reconstruction may be the more appropriate path.
          </p>
        </div>
        <PreserveToggle />
      </section>

      <section className="page-section clinical-explainer">
        <PhotoPlaceholder label="Approved medical anatomy diagram" />
        <div>
          <SectionIntro
            eyebrow="Anatomy before terminology"
            title="The assessment considers the whole nasal system."
          />
          <div className="assessment-list">
            {[
              ["01", "External form", "Proportion, alignment, profile and tip support."],
              ["02", "Internal airway", "Septal alignment, valves and functional breathing."],
              ["03", "Structural stability", "Native support and the correction required."],
              ["04", "Tissue characteristics", "Skin, cartilage and healing variables."],
            ].map(([number, title, copy]) => (
              <article key={title}>
                <span>{number}</span>
                <div>
                  <h3>{title}</h3>
                  <p>{copy}</p>
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="page-section page-section--stone" id="cases">
        <div className="case-feature">
          <div>
            <SectionIntro
              eyebrow="Preservation case"
              title="Clinical evidence requires context."
              copy="The case category, technique and follow-up interval will be shown only after review and patient consent."
            />
          </div>
          <BeforeAfter caseLabel="Preservation case · Approved patient consent required" />
        </div>
      </section>

      <ConsultationCTA
        title="Is preservation appropriate for your anatomy?"
        copy="The answer begins with clinical assessment—not a preferred technique."
        action="Discuss Your Rhinoplasty Plan"
      />
    </main>
  );
}
