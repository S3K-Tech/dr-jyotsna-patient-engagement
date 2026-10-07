import {
  BeforeAfter,
  Button,
  ConsultationCTA,
  Eyebrow,
  PhotoPlaceholder,
  SectionIntro,
} from "../components/Site";

export function RevisionPage() {
  return (
    <main>
      <section className="article-hero article-hero--revision">
        <div>
          <Eyebrow light>Revision Rhinoplasty</Eyebrow>
          <h1>A more complex problem deserves a more measured plan.</h1>
          <p>
            Revision surgery begins by understanding what has changed, what remains stable and what
            can be responsibly improved.
          </p>
          <Button variant="light">Request a Revision Case Evaluation</Button>
        </div>
        <PhotoPlaceholder label="Approved revision consultation photography" />
      </section>

      <section className="answer-section">
        <div>
          <Eyebrow>Revision assessment</Eyebrow>
          <h2>Previous surgery changes the clinical starting point.</h2>
        </div>
        <div>
          <p className="lead">
            Scar tissue, altered support, limited cartilage and airway concerns can make revision
            planning fundamentally different.
          </p>
          <p>
            The objective is not to erase surgical history. It is to assess the remaining anatomy,
            understand the patient’s priorities and determine whether further surgery can offer a
            stable, realistic improvement.
          </p>
        </div>
      </section>

      <section className="page-section page-section--stone">
        <SectionIntro
          eyebrow="Common reasons for evaluation"
          title="Form, function and structural support are reassessed together."
        />
        <div className="concern-grid">
          {[
            ["Persistent obstruction", "Breathing that remains limited or changed after surgery."],
            ["Structural instability", "Support concerns affecting long-term form or function."],
            ["Asymmetry or irregularity", "Visible changes requiring careful anatomical assessment."],
            ["Unmet realistic goals", "A measured discussion of what further surgery may achieve."],
          ].map(([title, copy], index) => (
            <article key={title}>
              <span>0{index + 1}</span>
              <h3>{title}</h3>
              <p>{copy}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="page-section revision-process">
        <PhotoPlaceholder label="Approved clinical assessment photography" />
        <div>
          <SectionIntro
            eyebrow="Revision pathway"
            title="Assessment before recommendation."
            copy="A revision evaluation is deliberately structured to reduce assumptions and set realistic expectations."
          />
          <ol>
            <li>
              <span>01</span>
              <p>Review previous surgery, records and current concerns</p>
            </li>
            <li>
              <span>02</span>
              <p>Assess airway, skin, support and available tissue</p>
            </li>
            <li>
              <span>03</span>
              <p>Discuss limitations, timing and realistic improvement</p>
            </li>
            <li>
              <span>04</span>
              <p>Define an individualized reconstructive plan if appropriate</p>
            </li>
          </ol>
        </div>
      </section>

      <section className="page-section page-section--dark dark-case" id="cases">
        <div>
          <SectionIntro
            light
            eyebrow="Revision case documentation"
            title="Complex outcomes need clinical detail."
            copy="Published revision cases will include prior surgical context, diagnosis, technique and follow-up."
          />
        </div>
        <BeforeAfter caseLabel="Revision case · Approved patient consent required" />
      </section>

      <ConsultationCTA
        title="Request a considered revision evaluation."
        copy="Share concise details about your previous procedure and current functional or structural concern."
        action="Request a Revision Case Evaluation"
      />
    </main>
  );
}
