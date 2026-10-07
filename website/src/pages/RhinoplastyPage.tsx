import {
  BeforeAfter,
  Button,
  ConsultationCTA,
  Eyebrow,
  PhotoPlaceholder,
  PreserveToggle,
  SectionIntro,
} from "../components/Site";

const approaches = [
  ["01", "Primary Rhinoplasty", "An individualized first-time procedure addressing form, function or both."],
  ["02", "Preservation Rhinoplasty", "Conserving selected native structures where the anatomy is appropriate."],
  ["03", "Revision Rhinoplasty", "Reassessment and reconstruction after previous nasal surgery."],
  ["04", "Septorhinoplasty", "Integrating external form with septal alignment and airway function."],
];

export function RhinoplastyPage() {
  return (
    <main>
      <section className="inner-hero">
        <div>
          <Eyebrow>Rhinoplasty · Overview</Eyebrow>
          <h1>One face. One airway. One individualized plan.</h1>
          <p>
            Rhinoplasty is considered as both structural surgery and facial surgery—guided by
            anatomy, breathing and natural proportion.
          </p>
          <div className="button-row">
            <Button>Start Your Rhinoplasty Consultation</Button>
            <Button variant="text" href="#approaches">
              Understand the Approaches
            </Button>
          </div>
        </div>
        <PhotoPlaceholder label="Approved rhinoplasty consultation photography" />
      </section>

      <section className="principle-banner">
        <span>The governing principle</span>
        <p>Improvement, not perfection.</p>
        <span>Identity preserved · Expectations discussed</span>
      </section>

      <section className="page-section page-section--ivory" id="approaches">
        <SectionIntro
          eyebrow="Clinical pathways"
          title="The technique follows the anatomy."
          copy="No single approach is universally superior. The appropriate plan depends on structure, function, previous surgery and tissue characteristics."
        />
        <div className="approach-grid">
          {approaches.map(([number, title, copy]) => (
            <article key={title}>
              <span>{number}</span>
              <h3>{title}</h3>
              <p>{copy}</p>
              <a href={title.includes("Preservation") ? "/rhinoplasty/preservation" : title.includes("Revision") ? "/rhinoplasty/revision" : "#consultation"}>
                Explore pathway <span aria-hidden="true">↗</span>
              </a>
            </article>
          ))}
        </div>
      </section>

      <section className="page-section page-section--dark philosophy-feature">
        <div>
          <Eyebrow light>Preservation and reconstruction</Eyebrow>
          <h2>Two valid approaches. One clinical objective.</h2>
          <p>
            Stable, proportionate improvement requires a plan matched to the patient—not loyalty to
            a fashionable technique.
          </p>
        </div>
        <PreserveToggle />
      </section>

      <section className="page-section page-section--stone" id="cases">
        <div className="case-feature">
          <SectionIntro
            eyebrow="Clinical case system"
            title="Outcomes documented with restraint."
            copy="Cases use consistent views and factual follow-up details. Approved patient photography is required before publication."
          />
          <BeforeAfter caseLabel="Case placeholder · Category and follow-up to verify" />
        </div>
      </section>

      <section className="page-section patient-journey">
        <SectionIntro
          eyebrow="Your pathway"
          title="A measured process from assessment to follow-up."
        />
        <div className="process-row">
          {["Consultation", "Clinical assessment", "Individualized plan", "Surgery & recovery", "Structured follow-up"].map(
            (step, index) => (
              <article key={step}>
                <span>0{index + 1}</span>
                <h3>{step}</h3>
              </article>
            ),
          )}
        </div>
      </section>

      <ConsultationCTA />
    </main>
  );
}
