from enum import Enum


class Module(str, Enum):
    visual_qa = "visual_qa"
    digest = "digest"
    dot_connector = "dot_connector"
    text_extract = "text_extract"   # Editable Extracted Text
    notes = "notes"                 # Handwritten Notes Reader
    answer_sheet = "answer_sheet"   # AI Answer Sheet Analysis


class HistoryStatus(str, Enum):
    awaiting_ai = "awaiting_ai"
    processing = "processing"
    completed = "completed"
    failed = "failed"
