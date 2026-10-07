import {
  Button,
  ConsultationCTA,
  Eyebrow,
  PhotoPlaceholder,
  SectionIntro,
} from "../components/Site";
import { clinic } from "../data/clinic";

const expertise = [
  "Rhinoplasty",
  "Septorhinoplasty",
  "Preservation Rhinoplasty",
  "Revision Rhinoplasty",
  "Post-traumatic nasal reconstruction",
  "Facial Plastic Surgery",
  "Advanced ENT surgery",
  "Sinus & Airway care",
  "Microscopic Ear Surgery",
  "Audiology & Hearing Rehabilitation",
  "Vertigo care",
  "Allergy diagnosis and treatment",
];

export function AboutPage() {
  return (
    <main>
      <section className="profile-hero">
        <PhotoPlaceholder
          className="real-photo--portrait"
          label="Dr. Jyotsna Jagtap professional portrait"
          src={clinic.images.portrait}
        />
        <div>
          <Eyebrow>Dr. Jyotsna Jagtap · ENT &amp; Rhinoplasty Surgeon</Eyebrow>
          <h1>Experience guided by clinical judgement.</h1>
          <p>
            A specialist surgical practice integrating nasal form, breathing function and advanced
            ENT care with a precise, individualized approach at {clinic.name}.
          </p>
          <div className="profile-hero__credentials">
            <span>{clinic.qualifications}</span>
            <span>{clinic.mmc}</span>
          </div>
          <Button href="/consultation/rhinoplasty">Start a Private Consultation</Button>
        </div>
      </section>

      <section className="profile-background">
        <div>
          <Eyebrow>Professional background</Eyebrow>
          <h2>A career centered on specialist ENT and rhinoplasty care.</h2>
        </div>
        <div>
          <p className="lead">
            Dr. Jyotsna’s clinical work brings together functional nasal surgery, facial proportion
            and advanced ENT diagnosis.
          </p>
          <p>
            The practice is built around careful assessment, appropriate technique selection and
            realistic discussion of what surgery can—and cannot—change.
          </p>
          <dl>
            <div>
              <dt>Medical qualifications</dt>
              <dd>MS (ENT), DNB (ENT), DORL</dd>
            </div>
            <div>
              <dt>Specialist training</dt>
              <dd>Rhinoplasty &amp; Facial Plastic Surgery · Stuttgart, Germany</dd>
            </div>
            <div>
              <dt>Medical registration</dt>
              <dd>MMC Registration No. 82635</dd>
            </div>
            <div>
              <dt>Additional credentials</dt>
              <dd>
                Immediate past president, AOI Thane branch · Founder member, ARSI (Association of
                Rhinoplasty Surgeons of India)
              </dd>
            </div>
          </dl>
        </div>
      </section>

      <section className="about-philosophy">
        <div>
          <Eyebrow light>Clinical philosophy</Eyebrow>
          <blockquote>“Improvement, not perfection.”</blockquote>
        </div>
        <div>
          <p>
            The objective is not to impose a fashionable ideal. It is to understand the anatomy,
            protect or rebuild what provides stability, and seek a result that belongs naturally to
            the patient’s face.
          </p>
          <div className="about-philosophy__principles">
            <span>Identity preserved</span>
            <span>Function considered</span>
            <span>Expectations discussed</span>
          </div>
        </div>
      </section>

      <section className="page-section career-section">
        <SectionIntro
          eyebrow="Professional timeline"
          title="Training, practice and continued medical participation."
          copy="Every milestone shown in production will remain factual, source-linked and audit-ready."
        />
        <div className="career-timeline">
          {[
            [
              "01",
              "Medical education",
              "MS (ENT) · Sion Hospital",
              "Postgraduation completed in 2000 · Dr. S. G. Joshi memorial prize for MS thesis",
            ],
            [
              "02",
              "Specialist practice",
              "ENT Hospital & Rhinoplasty Center, Thane West",
              "Practice established since 2001",
            ],
            [
              "03",
              "Professional leadership",
              "AOI Thane · ARSI",
              "Immediate past president, AOI Thane branch · Founder member, ARSI",
            ],
            [
              "04",
              "Teaching",
              "Rhinoplasty surgical workshops",
              "Teaches and demonstrates rhinoplasty skills for ENT colleagues and junior doctors",
            ],
          ].map(([number, label, title, meta]) => (
            <article key={number}>
              <span>{number}</span>
              <p>{label}</p>
              <h2>{title}</h2>
              <small>{meta}</small>
            </article>
          ))}
        </div>
      </section>

      <section className="page-section page-section--stone expertise-section">
        <SectionIntro
          eyebrow="Areas of expertise"
          title="Specialist care across rhinoplasty and ENT."
        />
        <div className="expertise-list">
          {expertise.map((item, index) => (
            <div key={item}>
              <span>{String(index + 1).padStart(2, "0")}</span>
              <strong>{item}</strong>
            </div>
          ))}
        </div>
      </section>

      <section className="clinical-approach">
        <PhotoPlaceholder
          className="real-photo--consultation"
          label="Dr. Jyotsna Jagtap during clinical consultation"
          src={clinic.images.consultation}
        />
        <div>
          <SectionIntro
            eyebrow="Clinical approach"
            title="Listen. Assess. Explain. Plan."
            copy="Patient care is structured to make complex clinical decisions understandable without simplifying their medical importance."
          />
          <ol>
            <li>
              <span>01</span>
              <p>Understand the concern and its effect on daily function</p>
            </li>
            <li>
              <span>02</span>
              <p>Assess anatomy, breathing and relevant clinical history</p>
            </li>
            <li>
              <span>03</span>
              <p>Explain options, limitations and realistic outcomes</p>
            </li>
            <li>
              <span>04</span>
              <p>Recommend an individualized plan when treatment is appropriate</p>
            </li>
          </ol>
        </div>
      </section>

      <section className="authority-proof">
        <div>
          <Eyebrow light>Recognized by the medical community</Eyebrow>
          <h2>Academic proof remains evidence-led.</h2>
          <p>
            Professional recognition will be shown only with verified conference, faculty,
            publication or association documentation.
          </p>
        </div>
        <div className="authority-proof__grid">
          {[
            "[Approved conference photography]",
            "[Verified faculty role and event]",
            "[Publication citation pending verification]",
            "[Professional membership pending verification]",
          ].map((item, index) => (
            <article key={item}>
              <span>0{index + 1}</span>
              <strong>{item}</strong>
            </article>
          ))}
        </div>
        <p className="authority-proof__note">
          Patient reviews are intentionally presented in a separate patient-experience system and
          are not used as evidence of academic authority.
        </p>
      </section>

      <ConsultationCTA
        title="Begin a considered clinical conversation."
        copy="Share the concern you would like assessed. The clinic team will coordinate the appropriate consultation pathway."
        action="Start a Private Consultation"
      />
    </main>
  );
}
