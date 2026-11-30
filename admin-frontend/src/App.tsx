import { Navigate, Outlet, Route, Routes } from "react-router-dom";
import { AccessDenied } from "./components/AccessDenied";
import { Layout, LoadingBlock } from "./components/Layout";
import { useAuth } from "./hooks/useAuth";
import { can, isDoctor } from "./lib/access";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { AppointmentDetailPage } from "./pages/AppointmentDetailPage";
import { AppointmentsPage } from "./pages/AppointmentsPage";
import { ConsultationRequestDetailPage } from "./pages/ConsultationRequestDetailPage";
import { ConsultationRequestsPage } from "./pages/ConsultationRequestsPage";
import { CampaignCreatePage } from "./pages/CampaignCreatePage";
import { CampaignDetailPage } from "./pages/CampaignDetailPage";
import { CampaignsPage } from "./pages/CampaignsPage";
import { ContentPage } from "./pages/ContentPage";
import { FaqPage } from "./pages/FaqPage";
import { FeedbackPage } from "./pages/FeedbackPage";
import { ConversationDetailPage } from "./pages/ConversationDetailPage";
import { ConversationsPage } from "./pages/ConversationsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LoginPage } from "./pages/LoginPage";
import { PatientDetailPage } from "./pages/PatientDetailPage";
import { PatientImportPage } from "./pages/PatientImportPage";
import { PatientsPage } from "./pages/PatientsPage";
import { StaffPage } from "./pages/StaffPage";
import { TemplatesPage } from "./pages/TemplatesPage";

function Private() {
  const { token, admin } = useAuth();
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  if (!admin) {
    return <LoadingBlock label="Checking access…" />;
  }
  return <Layout />;
}

function Permit({
  permission,
  anyOf,
  doctorOnly = false,
}: {
  permission?: string;
  anyOf?: string[];
  doctorOnly?: boolean;
}) {
  const { admin } = useAuth();
  const allowed = doctorOnly
    ? isDoctor(admin)
    : anyOf?.length
      ? anyOf.some((key) => can(admin, key))
      : permission
        ? can(admin, permission)
        : false;
  if (!allowed) return <AccessDenied />;
  return <Outlet />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<Private />}>
        <Route element={<Permit permission="dashboard.view" />}>
          <Route path="/" element={<DashboardPage />} />
        </Route>
        <Route element={<Permit permission="patients.view" />}>
          <Route path="/patients" element={<PatientsPage />} />
          <Route path="/patients/:id" element={<PatientDetailPage />} />
        </Route>
        <Route element={<Permit doctorOnly />}>
          <Route path="/patients/import" element={<PatientImportPage />} />
          <Route path="/staff" element={<StaffPage />} />
        </Route>
        <Route element={<Permit permission="appointments.view" />}>
          <Route path="/appointments" element={<AppointmentsPage />} />
          <Route path="/appointments/:id" element={<AppointmentDetailPage />} />
        </Route>
        <Route element={<Permit permission="consultations.view" />}>
          <Route path="/appointments/requests" element={<ConsultationRequestsPage />} />
          <Route path="/appointments/requests/:id" element={<ConsultationRequestDetailPage />} />
        </Route>
        <Route element={<Permit permission="feedback.view" />}>
          <Route path="/appointments/feedback" element={<FeedbackPage />} />
        </Route>
        <Route element={<Permit permission="campaigns.view" />}>
          <Route path="/campaigns" element={<CampaignsPage />} />
          <Route path="/campaigns/:id" element={<CampaignDetailPage />} />
        </Route>
        <Route element={<Permit permission="campaigns.create" />}>
          <Route path="/campaigns/new" element={<CampaignCreatePage />} />
        </Route>
        <Route element={<Permit permission="conversations.view" />}>
          <Route path="/conversations" element={<ConversationsPage />} />
          <Route path="/conversations/:id" element={<ConversationDetailPage />} />
        </Route>
        <Route element={<Permit anyOf={["chatbot.configure", "campaigns.create"]} />}>
          <Route path="/content" element={<ContentPage />} />
        </Route>
        <Route element={<Permit permission="settings.access" />}>
          <Route path="/templates" element={<TemplatesPage />} />
        </Route>
        <Route element={<Permit permission="faqs.view" />}>
          <Route path="/faqs" element={<FaqPage />} />
        </Route>
        <Route element={<Permit permission="analytics.view" />}>
          <Route path="/analytics" element={<AnalyticsPage />} />
        </Route>
      </Route>
    </Routes>
  );
}
