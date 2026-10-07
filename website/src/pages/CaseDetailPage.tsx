import { BeforeAfter, ConsultationCTA, Eyebrow, PhotoPlaceholder } from "../components/Site";

const caseFields = [
  ["Primary Concern", "Structural asymmetry after previous nasal surgery"],
  ["Functional Status", "[Clinical breathing status to verify]"],
  ["Surgical Diagnosis", "[Approved diagnosis required]"],
  ["Surgical Technique", "[Technique details require medical review]"],
  ["Follow-up Interval", "6 months post-op"],
  ["Anatomical Outcome", "[Approved clinical outcome summary required]"],
];

export function CaseDetailPage() {
  return (
    <main>
      <section className="case-detail-hero">
        <div>
          <Eyebrow>Clinical Case 07 · Revision Rhinoplasty</Eyebrow>
          <h1>Structural reassessment after previous surgery.</h1>
        </div>
        <div className="case-detail-hero__facts">
          <div>
            <span>Category</span>
            <strong>Revision Rhinoplasty</strong>
          </div>
          <div>
            <span>Follow-up</span>
            <strong>6 months post-op</strong>
          </div>
          <div>
            <span>Record status</span>
            <strong>Prototype · Medical review required</strong>
          </div>
        </div>
      </section>

      <section className="case-detail-comparison" id="comparison">
        <BeforeAfter caseLabel="Case 07 · Revision Rhinoplasty · 6 months post-op" />
        <p>
          Real patient result. Individual anatomy and healing vary. Images shown in this prototype
          are placeholders pending approved patient consent.
        </p>
      </section>

      <section className="case-record">
        <div className="case-record__intro">
          <Eyebrow>Structured clinical record</Eyebrow>
          <h2>Case summary</h2>
          <p>
            This format separates patient concern, diagnosis, technique and outcome so the case can
            be reviewed as clinical documentation rather than promotional content.
          </p>
        </div>
        <dl>
          {caseFields.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="case-gallery">
        <div className="case-gallery__heading">
          <Eyebrow>Matched clinical views</Eyebrow>
          <h2>Standardized documentation</h2>
          <p>Consistent camera distance, lighting and neutral background across each view.</p>
        </div>
        <div className="case-gallery__grid">
          {["Front view", "Profile view", "Three-quarter view", "Base view"].map((view) => (
            <PhotoPlaceholder key={view} label={`${view} · Approved patient imagery required`} />
          ))}
        </div>
      </section>

      <section className="recovery-record">
        <div>
          <Eyebrow light>Recovery timeline</Eyebrow>
          <h2>Follow-up is part of the outcome.</h2>
        </div>
        <ol>
          {[
            ["Early recovery", "[Approved clinical recovery notes]"],
            ["Initial follow-up", "[Verified examination details]"],
            ["Intermediate review", "[Healing assessment to verify]"],
            ["6 months", "[Approved outcome summary]"],
          ].map(([stage, detail], index) => (
            <li key={stage}>
              <span>0{index + 1}</span>
              <h3>{stage}</h3>
              <p>{detail}</p>
            </li>
          ))}
        </ol>
      </section>

      <ConsultationCTA
        title="Discuss a similar structural concern."
        copy="Case examples offer context, not a promise of outcome. Your evaluation will consider previous surgery, current support, breathing and tissue characteristics."
        action="Request a Revision Case Evaluation"
      />
    </main>
  );
}
