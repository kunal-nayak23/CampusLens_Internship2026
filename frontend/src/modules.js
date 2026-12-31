// Single source of truth for the three original modules and the study tools added in 3.0.
export const MODULES = {
  visual_qa: {
    key: "visual_qa",
    path: "/visual-qa",
    number: 1,
    title: "Visual Q&A",
    tagline: "Ask questions about campus photos, grounded in verified campus documents.",
    approach: "Gemini vision + campus knowledge base (RAG)",
    accent: "indigo",
    icon: "chat",
  },
  digest: {
    key: "digest",
    path: "/digest",
    number: 2,
    title: "Instant Campus Digest",
    tagline: "Turn whiteboards, notices and posters into clean, structured notes.",
    approach: "Multimodal OCR + validated structured extraction",
    accent: "teal",
    icon: "doc",
  },
  dot_connector: {
    key: "dot_connector",
    path: "/dot-connector",
    number: 3,
    title: "Campus Dot-Connector",
    tagline: "Compare related images, spot changes and anomalies, and reach one conclusion.",
    approach: "Multi-stage multi-image reasoning pipeline",
    accent: "violet",
    icon: "layers",
  },
  text_extract: {
    key: "text_extract",
    path: "/extract",
    title: "Editable Extracted Text",
    tagline: "Pull text out of photos, scans, PDFs and documents, then correct, copy and download it.",
    approach: "Gemini vision OCR + document text layers; your corrections are kept separately",
    accent: "teal",
    icon: "scan",
    tool: true,
  },
  notes: {
    key: "notes",
    path: "/notes",
    title: "Handwritten Notes Reader",
    tagline: "Read handwritten notes in English, Hindi or Marathi, fix mistakes, then summarise and ask questions.",
    approach: "Handwriting recognition + study notes and answers drawn only from your notes",
    accent: "indigo",
    icon: "pen",
    tool: true,
  },
  answer_sheet: {
    key: "answer_sheet",
    path: "/answer-sheets",
    title: "AI Answer Sheet Analysis",
    tagline: "Check answers against a teacher's answer key: question-wise suggested marks, then teacher review.",
    approach: "Extraction, key-based evaluation, deterministic totals, teacher approval",
    accent: "violet",
    icon: "clipboard",
    tool: true,
  },
};

export const MODULE_LIST = Object.values(MODULES).filter((m) => !m.tool);
export const TOOL_LIST = Object.values(MODULES).filter((m) => m.tool);
/** Where a saved record of any module opens. */
export const recordLink = (item) => `${MODULES[item.module]?.path || "/history"}?${item.module === "answer_sheet" ? "record" : "id"}=${item.id}`;

export const EVAL_STATUS = {
  uploaded: ["Reading pages", "neutral"], extracted: ["Ready to evaluate", "neutral"], evaluated: ["AI-evaluated", "warn"],
  submitted: ["Waiting for teacher review", "warn"], returned: ["Returned by teacher", "bad"], approved: ["Teacher-approved", "good"],
  failed: ["Pages could not be read", "bad"],
};

export const STATUS_LABELS = {
  awaiting_ai: "Saved - not analysed",
  processing: "Processing",
  completed: "Completed",
  failed: "Failed",
};

export const fmtDate = (iso) =>
  iso ? new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "–";
