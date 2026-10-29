import { useEffect } from "react";
import { Link } from "react-router";
import { Eyebrow } from "../components/Site";
import { clinic } from "../data/clinic";

const defaultTitle = "Dr. Jyotsna Jagtap · ENT Hospital & Rhinoplasty Center, Thane";

function Confirm({ children }: { children: React.ReactNode }) {
  return (
    <p className="privacy-confirm">
      <strong>Clinic to confirm.</strong> {children}
    </p>
  );
}

export function PrivacyPolicyPage() {
  useEffect(() => {
    document.title = `Privacy Policy · ${clinic.name}`;
    return () => {
      document.title = defaultTitle;
    };
  }, []);

  return (
    <main className="privacy-page">
      <section className="privacy-hero">
        <div>
          <Eyebrow>Privacy · Patient information</Eyebrow>
          <h1>How this clinic handles information you share.</h1>
        </div>
        <div>
          <p>
            This notice explains what {clinic.name} asks for on this website, and how WhatsApp
            messages to the clinic number published here are handled. It uses the contact details
            already shown on the Contact page.
          </p>
          <p className="privacy-meta">
            Last updated 29 October 2026. Paragraphs marked “Clinic to confirm” are not current
            practice until the hospital verifies them.
          </p>
        </div>
      </section>

      <nav className="privacy-toc" aria-label="On this page">
        <a href="#enquiries">Enquiries and appointments</a>
        <a href="#personal-information">Personal information</a>
        <a href="#whatsapp">WhatsApp</a>
        <a href="#retention">Data retention</a>
        <a href="#security">Security</a>
        <a href="#rights">Privacy rights</a>
        <a href="#opt-outs">Opt-outs</a>
        <a href="#contact">Clinic contact</a>
      </nav>

      <div className="privacy-body">
        <section className="privacy-section" id="enquiries">
          <h2>Patient enquiries and appointment requests</h2>
          <div>
            <p>
              The rhinoplasty enquiry asks for your name, phone number, email address, preferred
              way to be contacted, the concern you want assessed, an optional short message, and
              a preferred consultation timing. The outstation planning form asks for your name,
              city or region, primary concern, and whether you prefer WhatsApp or a phone call.
            </p>
            <p>
              Those forms stay in your browser for that visit. This website does not send them to
              the clinic, and it does not store them on a clinic server. A confirmation screen
              after the rhinoplasty enquiry is shown on your device only.
            </p>
            <p>
              An enquiry, phone call, email, or WhatsApp message is a request for the clinic team
              to contact you. It does not confirm an appointment, surgery, or treatment. The
              rhinoplasty enquiry does not ask for photographs or a detailed medical history.
            </p>
            <p>
              You can also reach the clinic directly by phone, email, or the WhatsApp link on the{" "}
              <Link to="/contact">Contact</Link> page.
            </p>
            <Confirm>
              Confirm how website enquiries will be received and where appointment requests made
              by phone, email, or WhatsApp are written down before this notice says that an online
              form delivers information to the hospital.
            </Confirm>
          </div>
        </section>

        <section className="privacy-section" id="personal-information">
          <h2>Personal information</h2>
          <div>
            <p>Depending on how you get in touch, the information can include:</p>
            <ul>
              <li>Your name, phone number, and email address</li>
              <li>Your city or region, if you use the outstation planning form</li>
              <li>The concern, timing, and short message you choose to share</li>
              <li>The contents of a WhatsApp message you send to the clinic number</li>
            </ul>
            <p>
              This website does not run advertising or analytics tools, and the site code does not
              set cookies.
            </p>
            <Confirm>
              Confirm that the published website has no extra analytics, chat, or booking tools,
              and how information about children is handled when a parent or guardian enquires
              about pediatric ENT care.
            </Confirm>
          </div>
        </section>

        <section className="privacy-section" id="whatsapp">
          <h2>WhatsApp communications</h2>
          <div>
            <p>
              The WhatsApp button opens a chat with {clinic.phones[0]} on WhatsApp (
              <a href={clinic.whatsappUrl}>wa.me/919167431556</a>
              ). WhatsApp carries that conversation. This website does not read it.
            </p>
            <p>
              A separate clinic desk can record WhatsApp messages so staff can reply. In that
              desk, a phone number is contact information. Promotional or update messages require
              a separate opt-in, recorded by staff or by the patient replying START. An ordinary
              reply does not opt the number into those messages. Staff can send a free-form reply
              only within WhatsApp’s 24-hour window after the patient’s last message. Outside that
              window, the desk uses an approved template, and only while the number remains opted
              in.
            </p>
            <Confirm>
              Confirm that {clinic.phones[0]} is the number connected to that clinic desk before
              this section is treated as the current practice for messages patients send from this
              website.
            </Confirm>
          </div>
        </section>

        <section className="privacy-section" id="retention">
          <h2>Data retention</h2>
          <div>
            <p>
              Form entries on this website are not kept, because the forms are not submitted to a
              server. If you message the clinic on WhatsApp, WhatsApp keeps that chat under
              WhatsApp’s own settings.
            </p>
            <p>
              Where the clinic desk stores a patient contact, a WhatsApp conversation, or an
              opt-in record, it keeps them so staff can continue the conversation and honour a
              later opt-out. The software does not delete those records after a set number of days.
            </p>
            <Confirm>
              Confirm how long enquiry notes, WhatsApp messages, appointment details, and consent
              history are kept, and who is allowed to delete them.
            </Confirm>
          </div>
        </section>

        <section className="privacy-section" id="security">
          <h2>Security</h2>
          <div>
            <p>
              This public website does not store patient form submissions. The clinic desk, when
              staff use it, requires a staff sign-in. Incoming WhatsApp delivery updates are
              accepted only after WhatsApp’s signature is checked. Files shared in that desk are
              stored as files on the server that runs the desk.
            </p>
            <p>
              Use the clinic’s published https address when you open this website. Phone calls and
              email use your own phone and email providers. WhatsApp messages use WhatsApp.
            </p>
            <Confirm>
              Confirm where the clinic desk is hosted, who can sign in, and whether stored records
              and backups are encrypted. This notice does not claim encryption, certifications, or
              a security audit that the hospital has not documented.
            </Confirm>
          </div>
        </section>

        <section className="privacy-section" id="rights">
          <h2>Patient privacy rights</h2>
          <div>
            <p>
              You can ask the clinic what contact information it holds about you, ask for a
              correction, or ask it to stop using your details for WhatsApp messages. This website
              has no patient account and no page for downloading or deleting a record.
            </p>
            <p>
              Write to <a href={`mailto:${clinic.email}`}>{clinic.email}</a> or call{" "}
              <a href={`tel:${clinic.phonePrimaryTel}`}>{clinic.phones[0]}</a>. Say that the
              request is about your privacy, and include the phone number or email address the
              clinic would have on file.
            </p>
            <Confirm>
              Confirm who answers privacy requests, how quickly the clinic aims to reply, and
              whether a grievance contact has been named for the Digital Personal Data Protection
              Act, 2023. No grievance officer is named here.
            </Confirm>
          </div>
        </section>

        <section className="privacy-section" id="opt-outs">
          <h2>Opt-outs</h2>
          <div>
            <p>
              To stop further WhatsApp messages from the clinic desk, reply STOP. The words
              unsubscribe, opt out, opt-out, and stop all are treated the same way. A STOP on a
              shared phone number also stops WhatsApp messages to other records that use that
              number. Reply START if you want to opt in again. Staff can also record a new opt-in
              at the clinic.
            </p>
            <p>
              This website does not send email newsletters, so it has no email unsubscribe link.
              To stop phone or email contact, tell the clinic using the details below.
            </p>
            <Confirm>
              Confirm how opt-outs received by phone or email are recorded. The website itself
              does not store that preference.
            </Confirm>
          </div>
        </section>
      </div>

      <section className="clinic-contact" id="contact">
        <div>
          <Eyebrow light>Clinic contact</Eyebrow>
          <h2>Questions about this notice</h2>
          <p>
            Contact {clinic.name} about a privacy request or about information you have already
            shared. These are the details published on this website.
          </p>
        </div>
        <dl>
          <div>
            <dt>Clinic</dt>
            <dd>
              {clinic.doctorName}
              <br />
              {clinic.mmc}
            </dd>
          </div>
          <div>
            <dt>Address</dt>
            <dd>{clinic.address}</dd>
          </div>
          <div>
            <dt>Phone</dt>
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
            </dd>
          </div>
          <div>
            <dt>Hours</dt>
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
    </main>
  );
}
