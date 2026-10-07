import { useState } from "react";
import { Link } from "react-router";
import { Button, Eyebrow, SectionIntro } from "../components/Site";
import { clinic } from "../data/clinic";

const contactFaqs = [
  [
    "Which consultation pathway should I choose?",
    "Choose Rhinoplasty for concerns about nasal form, structure, previous nasal surgery or combined appearance and breathing goals. Choose ENT for symptom-led ear, nose, throat, hearing or balance assessment.",
  ],
  [
    "Does an enquiry confirm an appointment?",
    "No. The clinic team reviews each enquiry and contacts you to coordinate the appropriate next step.",
  ],
  [
    "Can outstation patients contact the clinic before travelling?",
    "Yes. The outstation enquiry can help clarify the appropriate starting point before travel plans are made. Remote consultation availability is not guaranteed.",
  ],
];

export function ContactPage() {
  const [openFaq, setOpenFaq] = useState(0);

  return (
    <main>
      <section className="contact-hero">
        <div>
          <Eyebrow>Contact · Plan Your Consultation</Eyebrow>
          <h1>Choose the right clinical starting point.</h1>
        </div>
        <div>
          <p>
            Rhinoplasty and general ENT patients follow different consultation pathways. Select
            the journey that best reflects your concern.
          </p>
          <span>Submitting an enquiry does not confirm appointment availability or treatment.</span>
        </div>
      </section>

      <section className="contact-pathways">
        <article className="contact-pathway">
          <div className="contact-pathway__number">01 · Rhinoplasty</div>
          <div>
            <Eyebrow>Private surgical consultation</Eyebrow>
            <h2>Plan Your Rhinoplasty Consultation</h2>
            <p>
              For primary, preservation, revision, post-traumatic or combined functional and
              aesthetic nasal concerns.
            </p>
            <ul>
              <li>Short three-step enquiry</li>
              <li>No detailed medical history required</li>
              <li>No patient image upload</li>
            </ul>
          </div>
          <div className="contact-pathway__actions">
            <Link className="button button--primary" to="/consultation/rhinoplasty">
              <span>Start Rhinoplasty Enquiry</span>
              <span aria-hidden="true">↗</span>
            </Link>
            <Button variant="secondary" href="/rhinoplasty">
              Explore Rhinoplasty
            </Button>
          </div>
        </article>

        <article className="contact-pathway contact-pathway--ent">
          <div className="contact-pathway__number">02 · ENT Care</div>
          <div>
            <Eyebrow>Specialist ENT assessment</Eyebrow>
            <h2>Book an ENT Appointment</h2>
            <p>
              For sinus, airway, ear, hearing, vertigo, allergy or pediatric ENT concerns.
            </p>
            <ul>
              <li>Begin with the symptom or concern</li>
              <li>Specialist pathway selected after assessment</li>
              <li>Diagnostic testing only where appropriate</li>
            </ul>
          </div>
          <div className="contact-pathway__actions">
            <a className="button button--primary" href="#clinic-contact">
              <span>Contact the Clinic Team</span>
              <span aria-hidden="true">↗</span>
            </a>
            <Button variant="secondary" href="/ent">
              Explore ENT Care
            </Button>
          </div>
        </article>
      </section>

      <section className="clinic-contact" id="clinic-contact">
        <div>
          <Eyebrow light>Clinic contact</Eyebrow>
          <h2>Dr. Jyotsna Jagtap’s ENT Hospital &amp; Rhinoplasty Center</h2>
          <p>
            Reach the clinic desk for rhinoplasty and ENT appointment coordination in Thane West.
          </p>
        </div>
        <dl>
          <div>
            <dt>Location</dt>
            <dd>{clinic.region}</dd>
          </div>
          <div>
            <dt>Clinic address</dt>
            <dd>{clinic.address}</dd>
          </div>
          <div>
            <dt>Primary phone</dt>
            <dd>
              <a href={`tel:${clinic.phonePrimaryTel}`}>{clinic.phones[0]}</a>
              <br />
              <a href={`tel:${clinic.phoneSecondaryTel}`}>{clinic.phones[1]}</a>
            </dd>
          </div>
          <div>
            <dt>Email</dt>
            <dd>
              <a href={`mailto:${clinic.email}`}>{clinic.email}</a>
            </dd>
          </div>
          <div>
            <dt>WhatsApp</dt>
            <dd>
              <a href={clinic.whatsappUrl} target="_blank" rel="noreferrer">
                {clinic.phones[0]}
              </a>
              <br />
              <small>Clinic mobile published for patient contact</small>
            </dd>
          </div>
          <div>
            <dt>Appointment hours</dt>
            <dd>
              Hospital: {clinic.hospitalHours}
              <br />
              Consultation: {clinic.consultationHours}
              <br />
              {clinic.sundayNote}
            </dd>
          </div>
        </dl>
      </section>

      <section className="page-section contact-guidance">
        <SectionIntro
          eyebrow="Contact guidance"
          title="Questions before you enquire?"
          copy="These answers clarify the pathway without making assumptions about appointment availability."
        />
        <div className="faq">
          {contactFaqs.map(([question, answer], index) => {
            const isOpen = openFaq === index;
            return (
              <div className="faq-item" key={question}>
                <button
                  type="button"
                  aria-expanded={isOpen}
                  aria-controls={`contact-faq-${index}`}
                  onClick={() => setOpenFaq(isOpen ? -1 : index)}
                >
                  <span>{question}</span>
                  <span aria-hidden="true">{isOpen ? "−" : "+"}</span>
                </button>
                {isOpen && (
                  <div className="faq-answer" id={`contact-faq-${index}`}>
                    <p>{answer}</p>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>
    </main>
  );
}
