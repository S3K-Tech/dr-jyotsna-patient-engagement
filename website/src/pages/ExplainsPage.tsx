import { useMemo, useState } from "react";
import {
  Button,
  ConsultationCTA,
  Eyebrow,
  PhotoPlaceholder,
  SectionIntro,
} from "../components/Site";

type Video = {
  title: string;
  topic: string;
  area: "Rhinoplasty" | "ENT";
  summary: string;
};

const videos: Video[] = [
  {
    title: "How nasal shape and breathing are assessed together",
    topic: "Before Surgery",
    area: "Rhinoplasty",
    summary: "A clinical overview of the factors considered before an individualized plan.",
  },
  {
    title: "What preservation rhinoplasty means",
    topic: "Aesthetics",
    area: "Rhinoplasty",
    summary: "Why preservation is a group of techniques rather than a universal solution.",
  },
  {
    title: "Understanding a revision rhinoplasty assessment",
    topic: "Revision",
    area: "Rhinoplasty",
    summary: "The structural and functional questions considered after previous surgery.",
  },
  {
    title: "When persistent nasal blockage needs assessment",
    topic: "Breathing",
    area: "ENT",
    summary: "A symptom-led introduction to specialist sinus and airway evaluation.",
  },
  {
    title: "What happens during an initial vertigo evaluation",
    topic: "FAQs",
    area: "ENT",
    summary: "How symptoms and clinical findings guide a balance assessment.",
  },
  {
    title: "Hearing assessment and rehabilitation pathways",
    topic: "FAQs",
    area: "ENT",
    summary: "An introduction to audiology testing and individualized hearing care.",
  },
];

function EducationCard({ video }: { video: Video }) {
  const [transcriptOpen, setTranscriptOpen] = useState(false);

  return (
    <article className="education-card">
      <div className="education-card__media">
        <PhotoPlaceholder label="Approved educational video thumbnail" />
        <button type="button" aria-label={`Play ${video.title}`}>
          Play
        </button>
        <span>[Duration]</span>
      </div>
      <div className="education-card__content">
        <div className="education-card__meta">
          <span>{video.area} · {video.topic}</span>
          <span>EN · HI · MR</span>
        </div>
        <h2>{video.title}</h2>
        <p>{video.summary}</p>
        <button
          className="transcript-button"
          type="button"
          aria-expanded={transcriptOpen}
          onClick={() => setTranscriptOpen(!transcriptOpen)}
        >
          <span>{transcriptOpen ? "Close transcript" : "View video transcript"}</span>
          <span aria-hidden="true">{transcriptOpen ? "−" : "+"}</span>
        </button>
        {transcriptOpen && (
          <div className="education-card__transcript">
            <strong>Transcript placeholder</strong>
            <p>
              The medically reviewed transcript will appear here after the approved video and
              captions are available.
            </p>
          </div>
        )}
      </div>
    </article>
  );
}

export function ExplainsPage() {
  const [filter, setFilter] = useState("All Topics");
  const filters = ["All Topics", "Rhinoplasty", "ENT", "Before Surgery", "Breathing", "Aesthetics", "Revision", "FAQs"];
  const filtered = useMemo(
    () =>
      videos.filter(
        (video) => filter === "All Topics" || video.area === filter || video.topic === filter,
      ),
    [filter],
  );

  return (
    <main>
      <section className="education-hero">
        <div>
          <Eyebrow>Dr. Jyotsna Explains</Eyebrow>
          <h1>Clear medical guidance, explained calmly.</h1>
          <p>
            Short, specialist-led education about rhinoplasty, breathing, ENT diagnosis, recovery
            and realistic clinical expectations.
          </p>
        </div>
        <PhotoPlaceholder label="Approved educational portrait or filming still" />
      </section>

      <section className="education-toolbar">
        <span>Filter by topic</span>
        <div>
          {filters.map((item) => (
            <button
              type="button"
              key={item}
              className={filter === item ? "active" : ""}
              aria-pressed={filter === item}
              onClick={() => setFilter(item)}
            >
              {item}
            </button>
          ))}
        </div>
      </section>

      <section className="education-library" aria-live="polite">
        <div className="education-library__heading">
          <span>{filtered.length} educational videos</span>
          <span>Approved media required before publication</span>
        </div>
        <div className="education-grid">
          {filtered.map((video) => (
            <EducationCard key={video.title} video={video} />
          ))}
        </div>
      </section>

      <section className="short-answer-section">
        <div>
          <Eyebrow>Concise clinical answers</Eyebrow>
          <h2>What is preservation rhinoplasty?</h2>
          <p className="lead">
            Preservation rhinoplasty describes techniques intended to conserve selected native
            nasal structures while improving shape or function.
          </p>
          <p>
            It is not one procedure and is not appropriate for every anatomy. Specialist assessment
            determines whether preservation, reconstruction or a combination is clinically
            suitable.
          </p>
          <div className="medical-meta">
            <span>Medically reviewed by Dr. Jyotsna Jagtap</span>
            <span>MMC Reg. No. 82635 · Last updated: [Month Year]</span>
          </div>
        </div>
        <div className="short-answer-section__links">
          <span>Continue learning</span>
          {[
            "When is septorhinoplasty required?",
            "What makes revision rhinoplasty different?",
            "When should nasal blockage be assessed?",
            "What happens during a vertigo evaluation?",
          ].map((item) => (
            <button type="button" key={item}>
              <span>{item}</span>
              <span aria-hidden="true">↗</span>
            </button>
          ))}
        </div>
      </section>

      <section className="education-review-policy">
        <div>
          <Eyebrow light>Clinical content governance</Eyebrow>
          <h2>Education is reviewed before publication.</h2>
        </div>
        <p>
          Every video, transcript and answer block supports medical reviewer metadata, update dates,
          subtitles and multilingual caption architecture.
        </p>
      </section>

      <ConsultationCTA
        title="Have a question specific to your anatomy or symptoms?"
        copy="Educational content offers context. Individual recommendations require a clinical assessment."
        action="Start a Private Consultation"
      />
    </main>
  );
}
