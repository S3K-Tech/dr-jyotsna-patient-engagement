import {
  Button,
  ConsultationCTA,
  Eyebrow,
  PhotoPlaceholder,
  SectionIntro,
} from "../components/Site";
import { clinic } from "../data/clinic";

const journey = [
  ["01", "Initial enquiry", "Share the concern and your current location with the clinic team."],
  ["02", "Record review", "The clinic confirms which existing records may be useful before travel."],
  ["03", "Visit planning", "An in-person evaluation is scheduled before any surgical recommendation."],
  ["04", "Treatment decision", "Options, limitations, timing and recovery are discussed after assessment."],
  ["05", "Follow-up planning", "The required in-person and remote follow-up pattern is clarified."],
];

export function OutstationPage() {
  return (
    <main>
      <section className="outstation-hero">
        <div>
          <Eyebrow>Outstation patients · India &amp; beyond</Eyebrow>
          <h1>Plan specialist care with clarity before you travel.</h1>
          <p>
            A structured enquiry and visit-planning pathway for patients travelling to Thane West
            from outside the Mumbai Metropolitan Region.
          </p>
          <Button>Connect with Our Outstation Support Desk</Button>
        </div>
        <PhotoPlaceholder
          className="real-photo--consultation"
          label="Clinic consultation at Dr. Jyotsna ENT Hospital"
          src={clinic.images.consultation}
        />
      </section>

      <section className="outstation-principle">
        <span>Why patients may travel</span>
        <p>
          Some patients seek a focused opinion for specialized rhinoplasty, revision surgery or
          advanced ENT concerns that benefit from specialist assessment.
        </p>
        <small>
          Travel does not guarantee treatment or surgery. Clinical suitability is determined after
          appropriate assessment.
        </small>
      </section>

      <section className="page-section page-section--ivory">
        <SectionIntro
          eyebrow="Before your visit"
          title="Useful preparation begins with the right information."
          copy="The clinic team can clarify what to bring and whether an initial information review is appropriate before an in-person appointment."
        />
        <div className="planning-grid">
          {[
            ["Your concern", "A concise description of symptoms, goals and relevant previous treatment."],
            ["Clinical records", "Existing reports or operative notes only when requested by the clinic."],
            ["Travel availability", "Dates you may be available for an in-person specialist evaluation."],
            ["Support planning", "A responsible adult or companion where the clinical pathway requires one."],
          ].map(([title, copy], index) => (
            <article key={title}>
              <span>0{index + 1}</span>
              <h2>{title}</h2>
              <p>{copy}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="outstation-journey">
        <div>
          <Eyebrow light>Consultation and visit planning</Eyebrow>
          <h2>A clear pathway, with clinical decisions made in sequence.</h2>
          <p>
            Remote communication may support preparation but does not replace an in-person
            examination where one is clinically required.
          </p>
        </div>
        <ol>
          {journey.map(([number, title, copy]) => (
            <li key={title}>
              <span>{number}</span>
              <div>
                <h3>{title}</h3>
                <p>{copy}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section className="visit-expectations">
        <PhotoPlaceholder label="Approved specialist consultation photography" />
        <div>
          <SectionIntro
            eyebrow="What to expect"
            title="The first visit is an assessment, not a promise of surgery."
          />
          <dl>
            <div>
              <dt>Clinical evaluation</dt>
              <dd>Anatomy, function, history and current concern are assessed together.</dd>
            </div>
            <div>
              <dt>Diagnostic planning</dt>
              <dd>Any appropriate examination or testing is guided by clinical findings.</dd>
            </div>
            <div>
              <dt>Treatment discussion</dt>
              <dd>Options, limitations, timing and realistic expectations are explained.</dd>
            </div>
            <div>
              <dt>Next steps</dt>
              <dd>Further planning occurs only if treatment is considered appropriate.</dd>
            </div>
          </dl>
        </div>
      </section>

      <section className="page-section page-section--stone followup-section">
        <SectionIntro
          eyebrow="Follow-up considerations"
          title="Plan for care after the procedure—not only the journey to it."
          copy="The number and timing of required in-person reviews depend on the procedure, healing and individual clinical needs."
        />
        <div className="followup-grid">
          <article>
            <span>In-person review</span>
            <h2>[Clinical schedule confirmed individually]</h2>
            <p>Do not make fixed return-travel assumptions before the clinic confirms the plan.</p>
          </article>
          <article>
            <span>Remote follow-up</span>
            <h2>Where clinically appropriate</h2>
            <p>
              Availability and suitability are confirmed by the clinic and do not replace required
              examinations.
            </p>
          </article>
          <article>
            <span>Urgent concerns</span>
            <h2>Clear contact instructions</h2>
            <p>The care team provides appropriate guidance for concerns during recovery.</p>
          </article>
        </div>
      </section>

      <section className="outstation-enquiry" id="enquiry">
        <div>
          <Eyebrow>Outstation pre-consultation enquiry</Eyebrow>
          <h2>Start with concise planning information.</h2>
          <p>
            This enquiry coordinates contact only. It does not confirm remote consultation,
            treatment, surgery, travel or accommodation services.
          </p>
        </div>
        <form onSubmit={(event) => event.preventDefault()}>
          <label>
            <span>Full name</span>
            <input type="text" name="name" autoComplete="name" placeholder="Your name" />
          </label>
          <label>
            <span>Current city or region</span>
            <input type="text" name="city" autoComplete="address-level2" placeholder="City or region" />
          </label>
          <label>
            <span>Primary concern</span>
            <select name="concern" defaultValue="">
              <option value="" disabled>Select a concern</option>
              <option>Primary rhinoplasty</option>
              <option>Revision rhinoplasty</option>
              <option>ENT assessment</option>
            </select>
          </label>
          <label>
            <span>Preferred connection</span>
            <select name="contact" defaultValue="">
              <option value="" disabled>Select a preference</option>
              <option>WhatsApp</option>
              <option>Phone call</option>
            </select>
          </label>
          <button className="button button--primary" type="submit">
            <span>Send Planning Enquiry</span>
            <span aria-hidden="true">↗</span>
          </button>
          <small>
            Your information is used only to coordinate your enquiry and is handled with medical
            confidentiality.
          </small>
        </form>
      </section>

      <ConsultationCTA
        title="Plan your first specialist conversation."
        copy="The clinic team can clarify the appropriate starting point before you make travel arrangements."
        action="Connect with Our Outstation Support Desk"
      />
    </main>
  );
}
