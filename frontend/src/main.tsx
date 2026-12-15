import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Toaster } from "sonner";
import "./index.css";
import { AppProvider, useApp } from "@/lib/store";
import { Layout } from "@/components/Layout";
import { Overview } from "@/pages/Overview";
import { UploadPage } from "@/pages/Upload";
import { ReviewPage } from "@/pages/Review";
import { ExpensesPage } from "@/pages/Expenses";
import { Analytics } from "@/pages/Analytics";
import { AssistantPage } from "@/pages/Assistant";
import { EvaluationPage } from "@/pages/Evaluation";
import { SettingsPage } from "@/pages/Settings";

function ThemedToaster() {
  const { theme } = useApp();
  return <Toaster theme={theme} position="bottom-right" richColors closeButton />;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <AppProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<Overview />} />
            <Route path="/upload" element={<UploadPage />} />
            <Route path="/review/:id" element={<ReviewPage />} />
            <Route path="/expenses" element={<ExpensesPage />} />
            <Route path="/analytics" element={<Analytics />} />
            <Route path="/assistant" element={<AssistantPage />} />
            <Route path="/evaluation" element={<EvaluationPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
      <ThemedToaster />
    </AppProvider>
  </React.StrictMode>,
);
