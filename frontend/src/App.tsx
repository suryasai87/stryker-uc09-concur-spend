import { lazy, type ReactNode } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { PageMetaProvider } from "./context/PageMeta";
import { SessionProvider } from "./context/Session";
import { ThemeProvider } from "./context/Theme";
import { ToastProvider } from "./context/Toast";
import { Layout } from "./shell/Layout";

// Every page is its own lazy chunk so the first paint stays small.
const HowItWorks = lazy(() => import("./pages/how-it-works/HowItWorks"));
const Overview = lazy(() => import("./pages/overview/Overview"));
const OrgTree = lazy(() => import("./pages/org/OrgTree"));
const Reports = lazy(() => import("./pages/reports/Reports"));
const ReportDetail = lazy(() => import("./pages/reports/ReportDetail"));
const Audit = lazy(() => import("./pages/audit/Audit"));
const Outbox = lazy(() => import("./pages/outbox/Outbox"));
const Governance = lazy(() => import("./pages/governance/Governance"));
const DataModel = lazy(() => import("./pages/data-model/DataModel"));
const Admin = lazy(() => import("./pages/admin/Admin"));
const NotFound = lazy(() => import("./pages/NotFound"));

export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <ThemeProvider>
      <ToastProvider>
        <SessionProvider>
          <PageMetaProvider>{children}</PageMetaProvider>
        </SessionProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<HowItWorks />} />
        <Route path="overview" element={<Overview />} />
        <Route path="org" element={<OrgTree />} />
        <Route path="reports" element={<Reports />} />
        <Route path="reports/:reportId" element={<ReportDetail />} />
        <Route path="audit" element={<Audit />} />
        <Route path="outbox" element={<Outbox />} />
        <Route path="governance" element={<Governance />} />
        <Route path="data-model" element={<DataModel />} />
        <Route path="admin" element={<Admin />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <ErrorBoundary label="The app">
      <AppProviders>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AppProviders>
    </ErrorBoundary>
  );
}
