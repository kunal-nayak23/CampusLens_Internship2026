import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App.jsx";
import { AppInfoProvider } from "./hooks/useAppInfo.jsx";
import { AuthProvider } from "./hooks/useAuth.jsx";
import { ToastProvider } from "./hooks/useToast.jsx";
import "./styles/global.css";
import "./styles/modules.css";
import "./styles/accounts.css";
import "./styles/tools.css";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <BrowserRouter>
      <AppInfoProvider>
        <AuthProvider>
          <ToastProvider>
            <App />
          </ToastProvider>
        </AuthProvider>
      </AppInfoProvider>
    </BrowserRouter>
  </React.StrictMode>
);
