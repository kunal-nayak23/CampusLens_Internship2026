import { Navigate, Route, Routes } from "react-router-dom";
import AuthLayout from "./components/AuthLayout.jsx";
import { GuestOnly, HomeRedirect, RequireRole } from "./components/Guards.jsx";
import Layout from "./components/Layout.jsx";
import { MODULES } from "./modules.js";
import ForgotPassword from "./pages/auth/ForgotPassword.jsx";
import Register from "./pages/auth/Register.jsx";
import ResetPassword from "./pages/auth/ResetPassword.jsx";
import SignIn from "./pages/auth/SignIn.jsx";
import Landing from "./pages/Landing.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import VisualQA from "./pages/VisualQA.jsx";
import Digest from "./pages/Digest.jsx";
import DotConnector from "./pages/DotConnector.jsx";
import KnowledgeBase from "./pages/KnowledgeBase.jsx";
import History from "./pages/History.jsx";
import Profile from "./pages/Profile.jsx";
import TextExtract from "./pages/TextExtract.jsx";
import NotesReader from "./pages/NotesReader.jsx";
import AnswerSheets from "./pages/AnswerSheets.jsx";
import TeacherHome from "./pages/teacher/TeacherHome.jsx";
import ReviewQueue from "./pages/teacher/ReviewQueue.jsx";
import { MaintenancePage, KnowledgePage, RetrievalPage } from "./pages/Admin.jsx";
import Accounts from "./pages/admin/Accounts.jsx";
import Activity from "./pages/admin/Activity.jsx";
import Facts from "./pages/admin/Facts.jsx";
import Overview from "./pages/admin/Overview.jsx";
import Records from "./pages/admin/Records.jsx";
import Settings from "./pages/Settings.jsx";
import GeminiTest from "./pages/GeminiTest.jsx";
import NotFound from "./pages/NotFound.jsx";

export default function App() {
  return (
    <Routes>
      <Route index element={<HomeRedirect />} />

      <Route element={<AuthLayout />}>
        <Route element={<GuestOnly />}>
          <Route path="/login" element={<SignIn key="student" portal="student" />} />
          <Route path="/admin/login" element={<SignIn key="admin" portal="admin" />} />
          <Route path="/teacher/login" element={<SignIn key="teacher" portal="teacher" />} />
          <Route path="/register" element={<Register />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
        </Route>
        <Route path="/reset-password" element={<ResetPassword />} />
      </Route>

      <Route element={<RequireRole role="student" />}>
        <Route element={<Layout />}>
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/overview" element={<Landing />} />
          <Route path={MODULES.visual_qa.path} element={<VisualQA />} />
          <Route path={MODULES.digest.path} element={<Digest />} />
          <Route path={MODULES.dot_connector.path} element={<DotConnector />} />
          <Route path="/knowledge" element={<KnowledgeBase />} />
          <Route path="/settings" element={<Navigate to="/profile" replace />} />
        </Route>
      </Route>

      {/* Study tools, history and profile: students and teachers. */}
      <Route element={<RequireRole roles={["student", "teacher"]} />}>
        <Route element={<Layout />}>
          <Route path={MODULES.text_extract.path} element={<TextExtract />} />
          <Route path={MODULES.notes.path} element={<NotesReader />} />
          <Route path={MODULES.answer_sheet.path} element={<AnswerSheets />} />
          <Route path="/history" element={<History />} />
          <Route path="/profile" element={<Profile />} />
        </Route>
      </Route>

      <Route path="/teacher" element={<RequireRole role="teacher" />}>
        <Route element={<Layout />}>
          <Route index element={<TeacherHome />} />
          <Route path="review" element={<ReviewQueue />} />
        </Route>
      </Route>

      <Route path="/admin" element={<RequireRole role="admin" />}>
        <Route element={<Layout />}>
          <Route index element={<Overview />} />
          <Route path="knowledge" element={<KnowledgePage />} />
          <Route path="facts" element={<Facts />} />
          <Route path="retrieval" element={<RetrievalPage />} />
          <Route path="maintenance" element={<MaintenancePage />} />
          <Route path="students" element={<Accounts key="student" role="student" />} />
          <Route path="teachers" element={<Accounts key="teacher" role="teacher" />} />
          <Route path="administrators" element={<Accounts key="admin" role="admin" />} />
          <Route path="reviews" element={<ReviewQueue />} />
          <Route path="records" element={<Records />} />
          <Route path="activity" element={<Activity />} />
          <Route path="system" element={<Settings />} />
          <Route path="gemini-test" element={<GeminiTest />} />
          <Route path="profile" element={<Profile />} />
        </Route>
      </Route>

      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
