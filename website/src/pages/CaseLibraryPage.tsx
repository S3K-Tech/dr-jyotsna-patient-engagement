import { useMemo, useState } from "react";
import { Link } from "react-router";
import { Button, ConsultationCTA, Eyebrow, SectionIntro } from "../components/Site";

type Case = {
  id: string;
  category: string;
  concern: string;
  followUp: string;
  patient: "Female" | "Male";
};

const cases: Case[] = [
  {
    id: "07",
    category: "Revision Rhinoplasty",
    concern: "Structural asymmetry",
    followUp: "6 months post-op",
    patient: "Female",
  },
  {
    id: "12",
    category: "Primary Rhinoplasty",
    concern: "Dorsal profile concern",
    followUp: "[Follow-up to verify]",
    patient: "Female",
  },
  {
    id: "18",
    category: "Crooked Nose",
    concern: "Post-traumatic deviation",
    followUp: "[Follow-up to verify]",
    patient: "Male",
  },
  {
    id: "23",
    category: "Septorhinoplasty",
    concern: "Form and airway assessment",
    followUp: "[Follow-up to verify]",
    patient: "Male",
  },
  {
    id: "31",
    category: "Revision Rhinoplasty",
    concern: "Support and breathing concern",
    followUp: "[Follow-up to verify]",
    patient: "Female",
  },
  {
    id: "36",
    category: "Post-Traumatic Deformity",
    concern: "Alignment after injury",
    followUp: "[Follow-up to verify]",
    patient: "Male",
  },
];

const primaryFilters = [
  "All Cases",
  "Primary Rhinoplasty",
  "Revision Rhinoplasty",
  "Crooked Nose",
  "Dorsal Hump",
  "Post-Traumatic Deformity",
  "Septorhinoplasty",
];

function CaseCard({ item }: { item: Case }) {
  return (
    <article className="archive-card">
      <Link to={`/rhinoplasty/cases/case-${item.id}`} aria-label={`View clinical case ${item.id}`}>
        <div className="archive-card__visual">
          <div>
            <span>Before</span>
            <small>Approved image</small>
          </div>
          <div>
            <span>After</span>
            <small>Approved image</small>
          </div>
          <span className="archive-card__consent">Patient consent required</span>
        </div>
        <div className="archive-card__body">
          <div className="archive-card__heading">
            <span>Case {item.id}</span>
            <span>{item.patient}</span>
          </div>
          <h2>{item.category}</h2>
          <dl>
            <div>
              <dt>Concern</dt>
              <dd>{item.concern}</dd>
            </div>
            <div>
              <dt>Follow-up</dt>
              <dd>{item.followUp}</dd>
            </div>
          </dl>
          <span className="archive-card__link">
            View Clinical Case <span aria-hidden="true">↗</span>
          </span>
        </div>
      </Link>
    </article>
  );
}

export function CaseLibraryPage() {
  const [category, setCategory] = useState("All Cases");
  const [patient, setPatient] = useState("All");

  const filteredCases = useMemo(
    () =>
      cases.filter(
        (item) =>
          (category === "All Cases" || item.category === category) &&
          (patient === "All" || item.patient === patient),
      ),
    [category, patient],
  );

  return (
    <main>
      <section className="archive-hero">
        <div>
          <Eyebrow>Clinical Case Library</Eyebrow>
          <h1>Real cases. Documented with clinical restraint.</h1>
        </div>
        <div>
          <p>
            Explore rhinoplasty cases by clinical category. Images are presented with consistent
            views, factual follow-up details and no outcome-changing retouching.
          </p>
          <span>
            Prototype archive · All images and case details require medical review and patient
            consent
          </span>
        </div>
      </section>

      <section className="archive-toolbar" aria-label="Case filters">
        <div className="filter-group">
          <span>Clinical category</span>
          <div>
            {primaryFilters.map((filter) => (
              <button
                type="button"
                key={filter}
                className={category === filter ? "active" : ""}
                aria-pressed={category === filter}
                onClick={() => setCategory(filter)}
              >
                {filter}
              </button>
            ))}
          </div>
        </div>
        <div className="filter-group filter-group--secondary">
          <span>Patient</span>
          <div>
            {["All", "Female", "Male"].map((filter) => (
              <button
                type="button"
                key={filter}
                className={patient === filter ? "active" : ""}
                aria-pressed={patient === filter}
                onClick={() => setPatient(filter)}
              >
                {filter}
              </button>
            ))}
          </div>
        </div>
      </section>

      <section className="archive-results" aria-live="polite">
        <div className="archive-results__meta">
          <span>{filteredCases.length} case records</span>
          <span>Sorted by case number</span>
        </div>
        {filteredCases.length > 0 ? (
          <div className="archive-grid">
            {filteredCases.map((item) => (
              <CaseCard item={item} key={item.id} />
            ))}
          </div>
        ) : (
          <div className="archive-empty">
            <SectionIntro
              eyebrow="No matching records"
              title="No approved cases match these filters."
              copy="Adjust the category or patient filter to review another section of the archive."
            />
            <Button variant="secondary" href="/rhinoplasty/cases">
              Reset Case Filters
            </Button>
          </div>
        )}
      </section>

      <section className="clinical-policy">
        <span>Clinical image policy</span>
        <p>
          Before-and-after photographs represent genuine surgical results. Images are never
          digitally altered or retouched to modify surgical outcomes.
        </p>
      </section>

      <ConsultationCTA
        title="Discuss a similar structural concern."
        copy="A published case cannot predict an individual result. Consultation begins with your own anatomy and functional assessment."
        action="Start Your Rhinoplasty Consultation"
      />
    </main>
  );
}
