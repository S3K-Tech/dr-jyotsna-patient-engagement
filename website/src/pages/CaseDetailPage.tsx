import { BeforeAfter, ConsultationCTA, Eyebrow, PhotoPlaceholder } from "../components/Site";
import { clinic, featuredCase } from "../data/clinic";

const caseFields = [
  ["Primary Concern", "Dorsal hump with profile contour concern"],
  ["Functional Status", "[Clinical breathing status to verify]"],
  ["Surgical Diagnosis", "Primary rhinoplasty · Dorsal profile refinement"],
  ["Surgical Technique", "[Technique details require medical review]"],
  ["Follow-up Interval", featuredCase.followUp],
  ["Anatomical Outcome", "Straighter dorsal profile after hump reduction"],
];

export function CaseDetailPage() {
  return (
    <main>
      <section className="case-detail-hero">
        <div>
          <Eyebrow>
            Clinical Case {featuredCase.id} · {featuredCase.category}
          </Eyebrow>
          <h1>Dorsal profile refinement with matched clinical views.</h1>
        </div>
        <div className="case-detail-hero__facts">
          <div>
            <span>Category</span>
            <strong>{featuredCase.category}</strong>
          </div>
          <div>
            <span>Concern</span>
            <strong>{featuredCase.concern}</strong>
          </div>
          <div>
            <span>Record status</span>
            <strong>Published clinic documentation</strong>
          </div>
        </div>
      </section>

      <section className="case-detail-comparison" id="comparison">
        <BeforeAfter
          caseLabel={featuredCase.label}
          beforeSrc={clinic.images.caseBefore}
          afterSrc={clinic.images.caseAfter}
        />
        <p>
          Real patient result from Dr. Jyotsna Jagtap’s clinic documentation. Individual anatomy
          and healing vary.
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
          <p>
            Additional front, three-quarter and base views will appear here when approved matched
            sets are available. Profile before/after is shown above.
          </p>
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
            ["Documented result", "Profile result published from clinic documentation"],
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
        copy="Case examples offer context, not a promise of outcome. Your evaluation will consider anatomy, breathing and tissue characteristics."
        action="Start Your Rhinoplasty Consultation"
      />
    </main>
  );
}
