import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";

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
    <span className="mark" aria-hidden="true">
      <span>J</span>
    </span>
  );
}

export function PhotoPlaceholder({
  label,
  className = "",
}: {
  label: string;
  className?: string;
}) {
  return (
    <div className={`real-photo ${className}`} role="img" aria-label={label}>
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
        <span>Thane West · Mumbai Metropolitan Region</span>
        <span>Clinic desk · [Verified phone number]</span>
        <span>EN&nbsp;&nbsp; हिंदी&nbsp;&nbsp; मराठी</span>
      </div>
      <div className="nav-shell">
        <Link className="brand" to="/" aria-label="Dr. Jyotsna Jagtap home">
          <Mark />
          <span>
            <strong>Dr. Jyotsna Jagtap</strong>
            <small>ENT Hospital &amp; Rhinoplasty Center</small>
          </span>
        </Link>
        <nav className="desktop-nav" aria-label="Primary navigation">
          <button
            type="button"
            aria-expanded={rhinoplastyOpen}
            aria-controls="rhinoplasty-menu"
            onClick={() => setRhinoplastyOpen(!rhinoplastyOpen)}
          >
            Rhinoplasty <span aria-hidden="true">{rhinoplastyOpen ? "−" : "+"}</span>
          </button>
          <Link to="/ent">ENT Care</Link>
          <Link to="/rhinoplasty/cases">Patient Stories</Link>
          <Link to="/about">About Dr. Jyotsna</Link>
          <Link to="/learn">Learn</Link>
          <Link to="/contact">Contact</Link>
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
          <Link to="/rhinoplasty">Rhinoplasty overview</Link>
          <Link to="/rhinoplasty/preservation">Preservation Rhinoplasty</Link>
          <Link to="/rhinoplasty/revision">Revision Rhinoplasty</Link>
          <Link to="/rhinoplasty/cases">Clinical Case Library</Link>
          <Link to="/ent">ENT Care</Link>
          <Link to="/about">About Dr. Jyotsna</Link>
          <Link to="/learn">Dr. Jyotsna Explains</Link>
          <Link to="/outstation">Outstation Patients</Link>
          <Link to="/contact">Contact</Link>
          <Link to="/consultation/rhinoplasty">Start Consultation</Link>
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
          <div>
            <strong>Dr. Jyotsna Jagtap</strong>
            <span>ENT Hospital &amp; Rhinoplasty Center</span>
          </div>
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
          <span>[Publications pending verification]</span>
        </div>
        <div>
          <strong>Patient support</strong>
          <Link to="/consultation/rhinoplasty">Start consultation</Link>
          <Link to="/outstation">Outstation support</Link>
          <Link to="/contact">Contact</Link>
        </div>
        <div>
          <strong>Clinical details</strong>
          <span>MMC Reg. No. 82635</span>
          <span>[Verified clinic phone]</span>
          <span>[Verified appointment hours]</span>
        </div>
      </div>
      <div className="site-footer__legal">
        <span>Medical outcomes vary with anatomy, healing and clinical variables.</span>
        <span>Privacy · Medical disclaimer · Patient consent</span>
      </div>
    </footer>
  );
}

function MobileActions() {
  return (
    <nav className="mobile-actions" aria-label="Quick actions">
      <a href="tel:+910000000000">Call</a>
      <Link to="/contact">WhatsApp</Link>
      <Link to="/consultation/rhinoplasty">Start Consultation</Link>
    </nav>
  );
}

export function BeforeAfter({ caseLabel = "Case 07 · Clinical documentation" }) {
  const [position, setPosition] = useState(52);

  return (
    <div className="case-comparison">
      <div
        className="before-after"
        style={{ "--position": `${position}%` } as React.CSSProperties}
      >
        <div className="before-after__panel before-after__before">
          <span>Before</span>
          <p>Approved patient image</p>
        </div>
        <div className="before-after__panel before-after__after">
          <span>After</span>
        </div>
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
          <Button variant="light">{action}</Button>
          <Button variant="text">WhatsApp Our Team</Button>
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
