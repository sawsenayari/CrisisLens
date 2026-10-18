import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "@/layouts/app-layout";
import { OverviewPage } from "@/pages/overview-page";
import { IncidentsPage } from "@/pages/incidents-page";
import { IncidentDetailPage } from "@/pages/incident-detail-page";
import { HumanReviewPage } from "@/pages/human-review-page";
import { NewReportPage } from "@/pages/new-report-page";
import { AlertsPage } from "@/pages/alerts-page";
import { AnalyticsPage } from "@/pages/analytics-page";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppLayout />}>
          <Route index element={<OverviewPage />} />
          <Route path="incidents" element={<IncidentsPage />} />
          <Route path="incidents/:id" element={<IncidentDetailPage />} />
          <Route path="review" element={<HumanReviewPage />} />
          <Route path="new" element={<NewReportPage />} />
          <Route path="alerts" element={<AlertsPage />} />
          <Route path="analytics" element={<AnalyticsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
