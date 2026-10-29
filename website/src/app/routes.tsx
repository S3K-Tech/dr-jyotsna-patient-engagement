import { createBrowserRouter } from "react-router";
import { SiteLayout } from "../components/Site";
import { HomePage } from "../pages/HomePage";
import { AboutPage } from "../pages/AboutPage";
import { CaseDetailPage } from "../pages/CaseDetailPage";
import { CaseLibraryPage } from "../pages/CaseLibraryPage";
import { EntCarePage } from "../pages/EntCarePage";
import { EntServicePage } from "../pages/EntServicePage";
import { ExplainsPage } from "../pages/ExplainsPage";
import { OutstationPage } from "../pages/OutstationPage";
import { ContactPage } from "../pages/ContactPage";
import { PrivacyPolicyPage } from "../pages/PrivacyPolicyPage";
import { ConsultationFormPage } from "../pages/ConsultationFormPage";
import { PreservationPage } from "../pages/PreservationPage";
import { RevisionPage } from "../pages/RevisionPage";
import { RhinoplastyPage } from "../pages/RhinoplastyPage";

export const router = createBrowserRouter([
  {
    path: "/",
    Component: SiteLayout,
    children: [
      { index: true, Component: HomePage },
      { path: "rhinoplasty", Component: RhinoplastyPage },
      { path: "rhinoplasty/preservation", Component: PreservationPage },
      { path: "rhinoplasty/revision", Component: RevisionPage },
      { path: "rhinoplasty/cases", Component: CaseLibraryPage },
      { path: "rhinoplasty/cases/:caseId", Component: CaseDetailPage },
      { path: "ent", Component: EntCarePage },
      { path: "ent/sinus-airway", Component: EntServicePage },
      { path: "about", Component: AboutPage },
      { path: "learn", Component: ExplainsPage },
      { path: "outstation", Component: OutstationPage },
      { path: "consultation/rhinoplasty", Component: ConsultationFormPage },
      { path: "contact", Component: ContactPage },
      { path: "privacy", Component: PrivacyPolicyPage },
      { path: "*", Component: HomePage },
    ],
  },
]);
