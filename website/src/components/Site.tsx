import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { clinic } from "../data/clinic";

export type ButtonProps = {
  children: React.ReactNode;
  href?: string;
  variant?: "primary" | "secondary" | "light" | "text";
};

export function Button({ children, href = "#consultation", variant = "primary" }: ButtonProps) {
  return (
    <a className={`button button--${variant}`} href={href}>
      <span>{children}</span>
      <span aria-hidden="true" className="button__arrow">
        ↗
      </span>
    </a>
  );
}

export function Eyebrow({
  children,
  light = false,
}: {
  children: React.ReactNode;
  light?: boolean;
}) {
  return <p className={`eyebrow${light ? " eyebrow--light" : ""}`}>{children}</p>;
}

export function Mark() {
  return (
    <img
      className="brand-logo"
      src={clinic.images.logo}
      alt="Dr. Jyotsna Jagtap's ENT Hospital and Rhinoplasty Center"
    />
  );
}

export function PhotoPlaceholder({
  label,
  className = "",
  src,
}: {
  label: string;
  className?: string;
  src?: string;
}) {
  if (src) {
    return (
      <div className={`real-photo real-photo--filled ${className}`.trim()} role="img" aria-label={label}>
        <img src={src} alt={label} />
      </div>
    );
  }

  return (
    <div className={`real-photo ${className}`.trim()} role="img" aria-label={label}>
      <span>{label}</span>
    </div>
  );
}

export function SectionIntro({
  eyebrow,
  title,
  copy,
  light = false,
}: {
  eyebrow: string;
  title: string;
  copy?: string;
  light?: boolean;
}) {
  return (
    <div className={`page-intro${light ? " page-intro--light" : ""}`}>
      <Eyebrow light={light}>{eyebrow}</Eyebrow>
      <h2>{title}</h2>
      {copy && <p>{copy}</p>}
    </div>
  );
}

const rhinoplastyLinks = [
  ["Overview", "/rhinoplasty"],
  ["Primary Rhinoplasty", "/rhinoplasty#primary"],
  ["Septorhinoplasty", "/rhinoplasty#septorhinoplasty"],
  ["Preservation Rhinoplasty", "/rhinoplasty/preservation"],
  ["Revision Rhinoplasty", "/rhinoplasty/revision"],
  ["Post-Traumatic Correction", "/rhinoplasty#post-traumatic"],
  ["Case Library", "/rhinoplasty/cases"],
  ["Recovery", "/rhinoplasty#recovery"],
  ["Outstation Support", "/outstation"],
];

function Header() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [rhinoplastyOpen, setRhinoplastyOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    setMobileOpen(false);
    setRhinoplastyOpen(false);
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [location.pathname]);

  return (
    <header className="site-header">
      <div className="utility">
        <span>{clinic.locationShort}</span>
        <a href={`tel:${clinic.phonePrimaryTel}`}>Clinic desk · {clinic.phones[0]}</a>
        <a href={`mailto:${clinic.email}`}>{clinic.email}</a>
        <span>EN&nbsp;&nbsp; हिंदी&nbsp;&nbsp; मराठी</span>
      </div>
      <div className="nav-shell">
        <Link className="brand" to="/" aria-label="Dr. Jyotsna Jagtap home">
          <Mark />
        </Link>
        <nav className="desktop-nav" aria-label="Primary navigation">
          <button
            type="button"
            className={location.pathname.startsWith("/rhinoplasty") ? "active" : ""}
            aria-expanded={rhinoplastyOpen}
            aria-controls="rhinoplasty-menu"
            onClick={() => setRhinoplastyOpen(!rhinoplastyOpen)}
          >
            Rhinoplasty <span aria-hidden="true">{rhinoplastyOpen ? "−" : "+"}</span>
          </button>
          <NavLink to="/ent">ENT Care</NavLink>
          <NavLink to="/rhinoplasty/cases">Patient Stories</NavLink>
          <NavLink end to="/about">About Dr. Jyotsna</NavLink>
          <NavLink end to="/learn">Learn</NavLink>
          <NavLink end to="/contact">Contact</NavLink>
        </nav>
        <Link className="header-cta" to="/consultation/rhinoplasty">
          Start Consultation <span aria-hidden="true">↗</span>
        </Link>
        <button
          className="menu-toggle"
          type="button"
          aria-expanded={mobileOpen}
          aria-controls="mobile-menu"
          onClick={() => setMobileOpen(!mobileOpen)}
        >
          <span>{mobileOpen ? "Close" : "Menu"}</span>
          <span className="menu-lines" aria-hidden="true" />
        </button>
      </div>
      {rhinoplastyOpen && (
        <div className="mega-menu" id="rhinoplasty-menu">
          <div>
            <div className="mega-menu__intro">
              <Eyebrow>Rhinoplasty</Eyebrow>
              <p>Form, function and individual anatomy considered together.</p>
            </div>
            <nav aria-label="Rhinoplasty navigation">
              {rhinoplastyLinks.map(([label, href]) => (
                <Link key={label} to={href}>
                  {label} <span aria-hidden="true">↗</span>
                </Link>
              ))}
            </nav>
          </div>
        </div>
      )}
      {mobileOpen && (
        <nav className="mobile-menu" id="mobile-menu" aria-label="Mobile navigation">
          <NavLink end to="/rhinoplasty">Rhinoplasty overview</NavLink>
          <NavLink end to="/rhinoplasty/preservation">Preservation Rhinoplasty</NavLink>
          <NavLink end to="/rhinoplasty/revision">Revision Rhinoplasty</NavLink>
          <NavLink to="/rhinoplasty/cases">Clinical Case Library</NavLink>
          <NavLink to="/ent">ENT Care</NavLink>
          <NavLink end to="/about">About Dr. Jyotsna</NavLink>
          <NavLink end to="/learn">Dr. Jyotsna Explains</NavLink>
          <NavLink end to="/outstation">Outstation Patients</NavLink>
          <NavLink end to="/contact">Contact</NavLink>
          <NavLink end to="/consultation/rhinoplasty">Start Consultation</NavLink>
        </nav>
      )}
    </header>
  );
}

function Subnav() {
  const location = useLocation();
  if (!location.pathname.startsWith("/rhinoplasty")) return null;

  return (
    <nav className="rhinoplasty-subnav" aria-label="Rhinoplasty section navigation">
      <span>Rhinoplasty</span>
      <div>
        <NavLink end to="/rhinoplasty">
          Overview
        </NavLink>
        <NavLink to="/rhinoplasty/preservation">Preservation</NavLink>
        <NavLink to="/rhinoplasty/revision">Revision</NavLink>
        <NavLink to="/rhinoplasty/cases">Cases</NavLink>
        <a href="#consultation">Consultation</a>
      </div>
    </nav>
  );
}

function Footer() {
  return (
    <footer className="site-footer">
      <div className="site-footer__primary">
        <div className="footer__brand">
          <Mark />
        </div>
        <p>
          A specialist practice for rhinoplasty, facial plastic surgery and advanced ENT care in
          Thane West.
        </p>
      </div>
      <div className="site-footer__links">
        <div>
          <strong>Rhinoplasty</strong>
          <Link to="/rhinoplasty">Overview</Link>
          <Link to="/rhinoplasty/preservation">Preservation</Link>
          <Link to="/rhinoplasty/revision">Revision</Link>
          <Link to="/rhinoplasty/cases">Case library</Link>
        </div>
        <div>
          <strong>ENT care</strong>
          <Link to="/ent">ENT overview</Link>
          <Link to="/ent/sinus-airway">Sinus &amp; airway</Link>
          <span>Audiology · Vertigo · Allergy</span>
        </div>
        <div>
          <strong>Dr. Jyotsna</strong>
          <Link to="/about">Professional profile</Link>
          <Link to="/learn">Dr. Jyotsna Explains</Link>
          <a href={clinic.instagram} target="_blank" rel="noreferrer">
            Instagram
          </a>
        </div>
        <div>
          <strong>Patient support</strong>
          <Link to="/consultation/rhinoplasty">Start consultation</Link>
          <Link to="/outstation">Outstation support</Link>
          <Link to="/contact">Contact</Link>
        </div>
        <div>
          <strong>Clinical details</strong>
          <span>{clinic.mmc}</span>
          <a href={`tel:${clinic.phonePrimaryTel}`}>{clinic.phones[0]}</a>
          <span>{clinic.consultationHours}</span>
        </div>
      </div>
      <div className="site-footer__legal">
        <span>Medical outcomes vary with anatomy, healing and clinical variables.</span>
        <span>
          <Link to="/privacy">Privacy</Link>
          {" · Medical disclaimer · Patient consent"}
        </span>
      </div>
    </footer>
  );
}

function MobileActions() {
  return (
    <nav className="mobile-actions" aria-label="Quick actions">
      <a href={`tel:${clinic.phonePrimaryTel}`}>Call</a>
      <a href={clinic.whatsappUrl} target="_blank" rel="noreferrer">
        WhatsApp
      </a>
      <Link to="/consultation/rhinoplasty">Start Consultation</Link>
    </nav>
  );
}

export function BeforeAfter({
  caseLabel = "Case 01 · Clinical documentation",
  beforeSrc,
  afterSrc,
}: {
  caseLabel?: string;
  beforeSrc?: string;
  afterSrc?: string;
}) {
  const [position, setPosition] = useState(52);
  const hasImages = Boolean(beforeSrc && afterSrc);

  return (
    <div className="case-comparison">
      <div
        className={`before-after${hasImages ? " before-after--photos" : ""}`}
        style={{ "--position": `${position}%` } as React.CSSProperties}
      >
        {hasImages ? (
          <>
            <img className="before-after__photo" src={beforeSrc} alt="" />
            <div className="before-after__panel before-after__after">
              <img className="before-after__photo" src={afterSrc} alt="" />
              <span>After</span>
            </div>
            <span className="before-after__label before-after__label--before">Before</span>
          </>
        ) : (
          <>
            <div className="before-after__panel before-after__before">
              <span>Before</span>
              <p>Approved patient image</p>
            </div>
            <div className="before-after__panel before-after__after">
              <span>After</span>
            </div>
          </>
        )}
        <div className="before-after__divider" aria-hidden="true">
          <span>↔</span>
        </div>
        <label>
          <span className="sr-only">Compare before and after clinical images</span>
          <input
            type="range"
            min="0"
            max="100"
            value={position}
            onChange={(event) => setPosition(Number(event.target.value))}
          />
        </label>
      </div>
      <div className="case-comparison__meta">
        <span>{caseLabel}</span>
        <span>Real patient result · Individual anatomy and healing vary</span>
      </div>
    </div>
  );
}

export function PreserveToggle() {
  const [mode, setMode] = useState<"preserve" | "reconstruct">("preserve");
  const copy = {
    preserve: [
      "Preserve",
      "Conserve stable native structures where anatomy makes that clinically appropriate.",
    ],
    reconstruct: [
      "Reconstruct",
      "Restore structural foundations where support, alignment or stability requires correction.",
    ],
  };

  return (
    <div className="approach-toggle">
      <div className="segmented-control" role="group" aria-label="Surgical approach">
        <button
          type="button"
          className={mode === "preserve" ? "active" : ""}
          aria-pressed={mode === "preserve"}
          onClick={() => setMode("preserve")}
        >
          Preserve
        </button>
        <button
          type="button"
          className={mode === "reconstruct" ? "active" : ""}
          aria-pressed={mode === "reconstruct"}
          onClick={() => setMode("reconstruct")}
        >
          Reconstruct
        </button>
      </div>
      <div className="approach-toggle__content" aria-live="polite">
        <span>{mode === "preserve" ? "A" : "B"}</span>
        <h3>{copy[mode][0]}</h3>
        <p>{copy[mode][1]}</p>
      </div>
      <p className="approach-toggle__principle">
        Preserve structure where possible. Reconstruct foundations where necessary.
      </p>
    </div>
  );
}

export function ConsultationCTA({
  title = "Begin a private rhinoplasty consultation.",
  copy = "A considered first conversation about your anatomy, breathing, concerns and realistic goals.",
  action = "Start Your Rhinoplasty Consultation",
}: {
  title?: string;
  copy?: string;
  action?: string;
}) {
  return (
    <section className="consultation-cta" id="consultation">
      <div>
        <Eyebrow light>Private consultation</Eyebrow>
        <h2>{title}</h2>
      </div>
      <div>
        <p>{copy}</p>
        <div className="button-row">
          <Button href="/consultation/rhinoplasty" variant="light">
            {action}
          </Button>
          <Button href={clinic.whatsappUrl} variant="text">
            WhatsApp Our Team
          </Button>
        </div>
      </div>
    </section>
  );
}

export function SiteLayout() {
  return (
    <>
      <Header />
      <Subnav />
      <Outlet />
      <Footer />
      <MobileActions />
    </>
  );
}
