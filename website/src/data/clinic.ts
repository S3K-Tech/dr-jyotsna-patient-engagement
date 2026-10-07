/** Verified from https://www.drjyotsna-enthospital.com/ — do not invent missing fields. */
export const clinic = {
  name: "Dr. Jyotsna Jagtap's ENT Hospital & Rhinoplasty Center",
  doctorName: "Dr. Jyotsna Jagtap",
  locationShort: "Kapurbawdi, Thane West",
  region: "Thane West · Mumbai Metropolitan Region",
  address:
    "1st Floor, Krishna Tower, 110-A, above Sanman Hotel, Kapurbawdi, Thane West, Maharashtra 400607",
  email: "info@drjyotsna-enthospital.com",
  phones: ["+91 91674 31556", "+91 91670 33444"] as const,
  phonePrimaryTel: "+919167431556",
  phoneSecondaryTel: "+919167033444",
  /** Primary clinic mobile used for patient messaging (same number published on clinic site). */
  whatsappUrl: "https://wa.me/919167431556",
  hospitalHours: "09:00 AM – 10:00 PM",
  consultationHours: "Mon–Sat 11:00 AM–2:00 PM · 6:30 PM–9:00 PM",
  sundayNote: "Sunday closed",
  instagram: "https://www.instagram.com/drjyotsna.jagtap.rhinoplasty/",
  mmc: "MMC Reg. No. 82635",
  qualifications: "MS (ENT), DNB (ENT), DORL",
  images: {
    logo: "/images/dr-jyotsna-logo.png",
    portrait: "/images/doctor-jyotsna-portrait.jpg",
    consultation: "/images/doctor-jyotsna-consultation.jpg",
    surgery: "/images/rhinoplasty-surgery.jpg",
    instruments: "/images/rhinoplasty-instruments.jpg",
    caseBefore: "/images/case-dorsal-hump-before.jpg",
    caseAfter: "/images/case-dorsal-hump-after.jpg",
  },
} as const;

export const featuredCase = {
  id: "01",
  slug: "case-01",
  category: "Primary Rhinoplasty",
  concern: "Dorsal hump / profile refinement",
  followUp: "Documented clinical result",
  patient: "Female" as const,
  label: "Case 01 · Primary Rhinoplasty · Dorsal hump",
};
