import { useState } from "react";
import {
  Button,
  ConsultationCTA,
  Eyebrow,
  PhotoPlaceholder,
  SectionIntro,
} from "../components/Site";

const faqs = [
  [
    "When should persistent nasal blockage be assessed?",
    "Assessment is appropriate when obstruction is persistent, affects sleep or daily function, recurs with sinus symptoms, or does not respond as expected to initial care.",
  ],
  [
    "Does every sinus condition require surgery?",
    "No. Treatment depends on the diagnosis and may include medical management, allergy care or surgery when findings and symptoms support it.",
  ],
  [
    "How is the airway evaluated?",
    "A specialist history and examination guide any appropriate diagnostic testing. The exact pathway depends on symptoms and clinical findings.",
  ],
];

export function EntServicePage() {
  const [openFaq, setOpenFaq] = useState(0);

  return (
    <main>
      <section className="ent-detail-hero">
        <div>
          <Eyebrow>ENT Care · Sinus &amp; Airway</Eyebrow>
          <h1>Clear diagnosis for persistent sinus and breathing concerns.</h1>
          <p>
            A specialist pathway for nasal obstruction, recurring sinus symptoms, facial pressure
            and airway concerns.
          </p>
          <Button>Book ENT Appointment</Button>
        </div>
        <PhotoPlaceholder label="Approved sinus and airway diagnostic photography" />
      </section>

      <nav className="service-anchor-nav" aria-label="On this page">
        <span>On this page</span>
        <div>
          <a href="#symptoms">Symptoms</a>
          <a href="#diagnosis">Diagnosis</a>
          <a href="#treatment">Treatment</a>
          <a href="#surgery">When surgery is needed</a>
          <a href="#faq">FAQs</a>
        </div>
      </nav>

      <section className="page-section ent-symptoms" id="symptoms">
        <SectionIntro
          eyebrow="Symptoms"
          title="Start with what you are experiencing."
          copy="Symptoms alone do not confirm a diagnosis, but they help structure the first clinical assessment."
        />
        <div className="ent-check-grid">
          {[
            "Persistent nasal blockage",
            "Recurring facial pressure",
            "Reduced sense of smell",
            "Post-nasal discharge",
            "Recurring sinus infections",
            "Sleep-related breathing concern",
          ].map((item, index) => (
            <article key={item}>
              <span>0{index + 1}</span>
              <h2>{item}</h2>
            </article>
          ))}
        </div>
      </section>

      <section className="diagnosis-section" id="diagnosis">
        <PhotoPlaceholder label="Approved diagnostic examination photography" />
        <div>
          <SectionIntro
            eyebrow="Diagnosis"
            title="Examination determines the next step."
            copy="Testing is selected according to the history and specialist findings rather than applied as a routine package."
          />
          <dl>
            <div>
              <dt>Clinical history</dt>
              <dd>Symptoms, duration, triggers and previous treatment</dd>
            </div>
            <div>
              <dt>Specialist examination</dt>
              <dd>Focused nasal and airway evaluation</dd>
            </div>
            <div>
              <dt>Further diagnostics</dt>
              <dd>[Verified equipment and testing pathway]</dd>
            </div>
          </dl>
        </div>
      </section>

      <section className="page-section page-section--stone" id="treatment">
        <SectionIntro
          eyebrow="Treatment options"
          title="Treatment follows the diagnosis."
          copy="The plan may be medical, procedural or surgical depending on the cause, severity and response to prior care."
        />
        <div className="treatment-grid">
          {[
            ["Medical management", "Appropriate medication and symptom-directed care."],
            ["Allergy evaluation", "Assessment where allergy may contribute to persistent symptoms."],
            ["Functional treatment", "Targeted care for obstruction and airway concerns."],
            ["Surgical pathway", "Considered when clinical findings support operative treatment."],
          ].map(([title, copy], index) => (
            <article key={title}>
              <span>0{index + 1}</span>
              <h2>{title}</h2>
              <p>{copy}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="surgery-decision" id="surgery">
        <div>
          <Eyebrow light>When surgery is needed</Eyebrow>
          <h2>Surgery is a clinical decision, not the starting assumption.</h2>
        </div>
        <div>
          <p>
            Operative treatment may be discussed when symptoms, examination and diagnostic findings
            identify a correctable problem and appropriate non-surgical care has been considered.
          </p>
          <Button variant="light">Discuss Your Symptoms</Button>
        </div>
      </section>

      <section className="page-section ent-faq" id="faq">
        <SectionIntro eyebrow="Patient questions" title="Sinus &amp; airway FAQs" />
        <div className="faq">
          {faqs.map(([question, answer], index) => {
            const isOpen = openFaq === index;
            return (
              <div className="faq-item" key={question}>
                <button
                  type="button"
                  aria-expanded={isOpen}
                  aria-controls={`ent-faq-${index}`}
                  onClick={() => setOpenFaq(isOpen ? -1 : index)}
                >
                  <span>{question}</span>
                  <span aria-hidden="true">{isOpen ? "−" : "+"}</span>
                </button>
                {isOpen && (
                  <div className="faq-answer" id={`ent-faq-${index}`}>
                    <p>{answer}</p>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>

      <ConsultationCTA
        title="Book a sinus and airway assessment."
        copy="Begin with your symptoms. The appropriate diagnostic pathway follows from specialist evaluation."
        action="Book ENT Appointment"
      />
    </main>
  );
}
