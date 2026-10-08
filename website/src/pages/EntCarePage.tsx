import { Link } from "react-router";
import {
  Button,
  ConsultationCTA,
  Eyebrow,
  PhotoPlaceholder,
  SectionIntro,
} from "../components/Site";
import { clinic } from "../data/clinic";

type ServiceCard = {
  number: string;
  title: string;
  copy: string;
  href: string;
  action: string;
};

const services: ServiceCard[] = [
  {
    number: "01",
    title: "Sinus & Airway",
    copy: "Nasal obstruction, chronic sinus symptoms and airway evaluation.",
    href: "/ent/sinus-airway",
    action: "View service pathway",
  },
  {
    number: "02",
    title: "Ear & Ear Surgery",
    copy: "Microscopic assessment and surgical care for complex ear conditions.",
    href: "#ear",
    action: "View service pathway",
  },
  {
    number: "03",
    title: "Hearing & Audiology",
    copy: "Audiometry, hearing assessment and individualized rehabilitation.",
    href: "#hearing",
    action: "View service pathway",
  },
  {
    number: "04",
    title: "Allergy",
    copy: "Skin prick testing, diagnosis and appropriate immunotherapy pathways.",
    href: "#allergy",
    action: "View service pathway",
  },
  {
    number: "05",
    title: "Vertigo",
    copy: "Structured investigation of dizziness and balance disorders.",
    href: "#vertigo",
    action: "View service pathway",
  },
  {
    number: "06",
    title: "Pediatric ENT",
    copy: "Age-appropriate evaluation for childhood ENT concerns.",
    href: "#pediatric",
    action: "View service pathway",
  },
  {
    number: "07",
    title: "Snoring & Sleep Apnea",
    copy: "Assessment of snoring and sleep-related breathing concerns.",
    href: "#snoring",
    action: "View service pathway",
  },
  {
    number: "08",
    title: "Head & Neck",
    copy: "Specialist assessment for selected head and neck concerns within ENT care.",
    href: "#head-neck",
    action: "View service pathway",
  },
  {
    number: "09",
    title: "Speech Therapy",
    copy: "Assessment and therapy for speech and communication concerns.",
    href: "#speech",
    action: "View service pathway",
  },
];

const pathways = [
  {
    id: "ear",
    number: "02",
    title: "Ear & Ear Surgery",
    copy: "Specialist assessment for ear symptoms and microscopic ear surgery when clinical findings support operative care.",
    focus: [
      "Reduced hearing or ear discharge",
      "Microscopic ear assessment",
      "Surgical care when appropriate",
    ],
  },
  {
    id: "hearing",
    number: "03",
    title: "Hearing & Audiology",
    copy: "Hearing evaluation through audiometry, with rehabilitation planned according to the individual finding.",
    focus: [
      "Audiometry and hearing assessment",
      "Individualized rehabilitation",
      "Coordination with ENT care",
    ],
  },
  {
    id: "allergy",
    number: "04",
    title: "Allergy",
    copy: "Clear diagnosis of allergy-related ENT symptoms, including skin prick testing and immunotherapy when appropriate.",
    focus: [
      "Skin prick testing",
      "Diagnosis and medical management",
      "Immunotherapy pathways where suitable",
    ],
  },
  {
    id: "vertigo",
    number: "05",
    title: "Vertigo",
    copy: "Structured investigation of dizziness, imbalance and related balance symptoms before treatment is planned.",
    focus: [
      "Dizziness or imbalance",
      "Specialist balance assessment",
      "Cause-led treatment planning",
    ],
  },
  {
    id: "pediatric",
    number: "06",
    title: "Pediatric ENT",
    copy: "Age-appropriate evaluation for childhood ear, nose and throat concerns within the same specialist practice.",
    focus: [
      "Childhood ENT concerns",
      "Symptom-led assessment",
      "Family-centred care planning",
    ],
  },
  {
    id: "snoring",
    number: "07",
    title: "Snoring & Sleep Apnea",
    copy: "Evaluation of snoring and disrupted breathing during sleep as part of a specialist ENT assessment.",
    focus: [
      "Snoring or disrupted breathing",
      "Airway-focused evaluation",
      "Treatment discussion after assessment",
    ],
  },
  {
    id: "head-neck",
    number: "08",
    title: "Head & Neck",
    copy: "Specialist evaluation for selected head and neck concerns managed within the ENT practice.",
    focus: [
      "Specialist clinical assessment",
      "Diagnosis before treatment",
      "Surgical discussion only when indicated",
    ],
  },
  {
    id: "speech",
    number: "09",
    title: "Speech Therapy",
    copy: "Assessment and therapy support for speech and communication concerns as part of clinic ENT care.",
    focus: [
      "Speech and communication concerns",
      "Specialist assessment",
      "Therapy planned to the finding",
    ],
  },
];

const symptoms = [
  { label: "Blocked nose or facial pressure", href: "/ent/sinus-airway" },
  { label: "Reduced hearing or ear discharge", href: "#ear" },
  { label: "Dizziness or imbalance", href: "#vertigo" },
  { label: "Recurring allergy symptoms", href: "#allergy" },
  { label: "Snoring or disrupted breathing", href: "#snoring" },
  { label: "Childhood ear, nose or throat concerns", href: "#pediatric" },
];

export function EntCarePage() {
  return (
    <main>
      <section className="ent-hero">
        <div>
          <Eyebrow>Advanced ENT care</Eyebrow>
          <h1>Specialist diagnosis before treatment.</h1>
          <p>
            Structured assessment for sinus, airway, ear, hearing, balance, allergy, pediatric ENT,
            snoring, head and neck, and speech concerns.
          </p>
          <Button href="#consultation">Book ENT Appointment</Button>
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
          {services.map((service) => (
            <article key={service.title}>
              <div className="ent-service-card__top">
                <span>{service.number}</span>
                <span aria-hidden="true">↗</span>
              </div>
              <PhotoPlaceholder label={`${service.title} · Approved clinical photography`} />
              <div>
                <h2>{service.title}</h2>
                <p>{service.copy}</p>
                {service.href.startsWith("/") ? (
                  <Link to={service.href}>{service.action}</Link>
                ) : (
                  <a href={service.href}>{service.action}</a>
                )}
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
          {symptoms.map((symptom, index) =>
            symptom.href.startsWith("/") ? (
              <Link to={symptom.href} key={symptom.label}>
                <span>0{index + 1}</span>
                <strong>{symptom.label}</strong>
                <span aria-hidden="true">↗</span>
              </Link>
            ) : (
              <a href={symptom.href} key={symptom.label}>
                <span>0{index + 1}</span>
                <strong>{symptom.label}</strong>
                <span aria-hidden="true">↗</span>
              </a>
            ),
          )}
        </div>
      </section>

      <section className="page-section page-section--ivory ent-pathways">
        <SectionIntro
          eyebrow="Service pathways"
          title="Clear starting points for each ENT concern."
          copy="Each pathway outlines how assessment begins. Detailed sinus and airway care continues on its dedicated page."
        />
        <div className="ent-pathway-list">
          {pathways.map((pathway) => (
            <article className="ent-pathway" id={pathway.id} key={pathway.id}>
              <div className="ent-pathway__header">
                <span>{pathway.number}</span>
                <h2>{pathway.title}</h2>
              </div>
              <p>{pathway.copy}</p>
              <div className="ent-pathway__aside">
                <ul className="ent-pathway__focus">
                  {pathway.focus.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
                <a className="ent-pathway__cta" href="#consultation">
                  Discuss with the clinic <span aria-hidden="true">↗</span>
                </a>
              </div>
            </article>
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
