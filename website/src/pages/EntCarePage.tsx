import { Link } from "react-router";
import {
  Button,
  ConsultationCTA,
  Eyebrow,
  PhotoPlaceholder,
  SectionIntro,
} from "../components/Site";
import { clinic } from "../data/clinic";

const services = [
  ["01", "Sinus & Airway", "Nasal obstruction, chronic sinus symptoms and airway evaluation.", "/ent/sinus-airway"],
  ["02", "Ear Surgery", "Microscopic assessment and surgical care for complex ear conditions.", "#consultation"],
  ["03", "Audiology & Hearing", "Audiometry, hearing assessment and individualized rehabilitation.", "#consultation"],
  ["04", "Vertigo Clinic", "Structured investigation of dizziness and balance disorders.", "#consultation"],
  ["05", "Allergy Clinic", "Skin prick testing, diagnosis and appropriate immunotherapy pathways.", "#consultation"],
  ["06", "Pediatric ENT", "Age-appropriate evaluation for childhood ENT concerns.", "#consultation"],
];

export function EntCarePage() {
  return (
    <main>
      <section className="ent-hero">
        <div>
          <Eyebrow>Advanced ENT care</Eyebrow>
          <h1>Specialist diagnosis before treatment.</h1>
          <p>
            Structured assessment for sinus, airway, ear, hearing, balance, allergy and pediatric
            ENT concerns.
          </p>
          <Button>Book ENT Appointment</Button>
        </div>
        <div className="ent-hero__diagnostic">
          <PhotoPlaceholder
            label="ENT and rhinoplasty clinical instruments"
            src={clinic.images.instruments}
          />
          <div>
            <span>Clinical infrastructure</span>
            <strong>Specialist ENT &amp; rhinoplasty instrumentation</strong>
            <p>Assessment pathways for sinus, ear, hearing, balance and allergy concerns.</p>
          </div>
        </div>
      </section>

      <section className="diagnostic-strip">
        <div>
          <span>01</span>
          <strong>Symptom-led entry</strong>
        </div>
        <div>
          <span>02</span>
          <strong>Specialist assessment</strong>
        </div>
        <div>
          <span>03</span>
          <strong>Evidence-led treatment</strong>
        </div>
      </section>

      <section className="page-section page-section--stone">
        <SectionIntro
          eyebrow="Specialist pathways"
          title="Find the right clinical starting point."
          copy="You do not need to know the medical terminology before seeking care. Begin with the symptom or system that concerns you."
        />
        <div className="ent-service-grid">
          {services.map(([number, title, copy, href]) => (
            <article key={title}>
              <div className="ent-service-card__top">
                <span>{number}</span>
                <span aria-hidden="true">↗</span>
              </div>
              <PhotoPlaceholder label={`${title} · Approved clinical photography`} />
              <div>
                <h2>{title}</h2>
                <p>{copy}</p>
                <Link to={href}>View service pathway</Link>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="page-section symptom-system">
        <SectionIntro
          eyebrow="Symptom-led navigation"
          title="What are you experiencing?"
          copy="Symptoms can overlap across ENT conditions. These entry points support navigation, not self-diagnosis."
        />
        <div className="symptom-grid">
          {[
            "Blocked nose or facial pressure",
            "Reduced hearing or ear discharge",
            "Dizziness or imbalance",
            "Recurring allergy symptoms",
            "Snoring or disrupted breathing",
            "Childhood ear, nose or throat concerns",
          ].map((symptom, index) => (
            <button type="button" key={symptom}>
              <span>0{index + 1}</span>
              <strong>{symptom}</strong>
              <span aria-hidden="true">↗</span>
            </button>
          ))}
        </div>
      </section>

      <section className="ent-process">
        <div>
          <Eyebrow light>Reusable ENT care pathway</Eyebrow>
          <h2>Symptoms → Diagnosis → Treatment</h2>
          <p>
            Surgery is discussed only when clinical findings make it appropriate. Non-surgical
            management remains part of the same specialist pathway.
          </p>
        </div>
        <div className="ent-process__steps">
          {["Symptoms", "Diagnosis", "Treatment options", "When surgery is needed", "Follow-up"].map(
            (step, index) => (
              <div key={step}>
                <span>0{index + 1}</span>
                <strong>{step}</strong>
              </div>
            ),
          )}
        </div>
      </section>

      <ConsultationCTA
        title="Begin with a specialist ENT assessment."
        copy="Tell the clinic team the symptom or concern you would like evaluated."
        action="Book ENT Appointment"
      />
    </main>
  );
}
