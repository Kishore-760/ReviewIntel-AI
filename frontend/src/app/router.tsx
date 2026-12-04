import { lazy, Suspense } from "react";
import { createBrowserRouter, Navigate } from "react-router-dom";
import { AppLayout } from "../layouts/AppLayout";
import { NewAnalysisPage } from "../features/analysis/NewAnalysisPage";
import { AnalysisStatusPage } from "../features/analysis/AnalysisStatusPage";
import { OverviewPage } from "../features/analytics/OverviewPage";
import { SentimentAnalysisPage } from "../features/analytics/SentimentAnalysisPage";
import { InsightsPage } from "../features/insights/InsightsPage";
import { PlaceholderPage } from "../features/PlaceholderPage";
import { ReviewExplorerPage } from "../features/reviews/ReviewExplorerPage";
import { ReportsPage } from "../features/reports/ReportsPage";
import { AnalysisHistoryPage } from "../features/history/AnalysisHistoryPage";
import { CompareProductsPage } from "../features/comparison/CompareProductsPage";
import { ProtectedRoute } from "../auth/ProtectedRoute";
import { LoginPage } from "../features/auth/LoginPage";

const AnalyticsDashboardPage = lazy(() =>
  import("../features/analytics/AnalyticsDashboardPage").then((module) => ({
    default: module.AnalyticsDashboardPage,
  })),
);

export const router = createBrowserRouter([
  { path: "/login", element: <LoginPage /> },
  {
    path: "/",
    element: <ProtectedRoute><AppLayout /></ProtectedRoute>,
    children: [
      { index: true, element: <Navigate to="/overview" replace /> },
      { path: "overview", element: <OverviewPage /> },
      { path: "analysis/new", element: <NewAnalysisPage /> },
      { path: "analysis/:analysisId", element: <AnalysisStatusPage /> },
      { path: "analysis/:analysisId/sentiment", element: <SentimentAnalysisPage /> },
      {
        path: "reviews",
        element: <ReviewExplorerPage />,
      },
      {
        path: "analytics",
        element: (
          <Suspense fallback={<section aria-live="polite" className="panel analysis-state-panel">Loading analytics dashboard…</section>}>
            <AnalyticsDashboardPage />
          </Suspense>
        ),
      },
      { path: "insights", element: <InsightsPage /> },
      { path: "compare", element: <CompareProductsPage /> },
      { path: "reports", element: <ReportsPage /> },
      { path: "history", element: <AnalysisHistoryPage /> },
      {
        path: "settings",
        element: (
          <PlaceholderPage
            title="Settings"
            description="Manage account preferences and review-source configuration."
            phase="Later phase"
          />
        ),
      },
      { path: "*", element: <Navigate to="/overview" replace /> },
    ],
  },
]);
