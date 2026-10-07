import { useMemo, useState } from "react";
import { Link } from "react-router";
import { Button, ConsultationCTA, Eyebrow, SectionIntro } from "../components/Site";
import { clinic, featuredCase } from "../data/clinic";

type Case = {
  id: string;
  category: string;
  concern: string;
  followUp: string;
  patient: "Female" | "Male";
  beforeSrc?: string;
  afterSrc?: string;
};

const cases: Case[] = [
  {
    id: featuredCase.id,
    category: featuredCase.category,
    concern: featuredCase.concern,
    followUp: featuredCase.followUp,
    patient: featuredCase.patient,
    beforeSrc: clinic.images.caseBefore,
    afterSrc: clinic.images.caseAfter,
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
  const hasPhotos = Boolean(item.beforeSrc && item.afterSrc);

  return (
    <article className="archive-card">
      <Link to={`/rhinoplasty/cases/case-${item.id}`} aria-label={`View clinical case ${item.id}`}>
        <div className={`archive-card__visual${hasPhotos ? " archive-card__visual--photos" : ""}`}>
          <div
            style={hasPhotos ? { backgroundImage: `url(${item.beforeSrc})` } : undefined}
          >
            <span>Before</span>
            {!hasPhotos && <small>Approved image</small>}
          </div>
          <div style={hasPhotos ? { backgroundImage: `url(${item.afterSrc})` } : undefined}>
            <span>After</span>
            {!hasPhotos && <small>Approved image</small>}
          </div>
          {!hasPhotos && <span className="archive-card__consent">Patient consent required</span>}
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
          (category === "All Cases" ||
            item.category === category ||
            (category === "Dorsal Hump" && item.concern.toLowerCase().includes("dorsal"))) &&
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
            Explore selected rhinoplasty cases from the clinic. Images are presented with
            consistent clinical views and no outcome-changing retouching.
          </p>
          <span>Additional verified cases will be added as approved patient documentation becomes available</span>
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
          <span>{filteredCases.length} case record{filteredCases.length === 1 ? "" : "s"}</span>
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
