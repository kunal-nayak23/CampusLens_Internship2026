"""The structured fact types: which model, which fields an admin may edit, how a row is shown
to Gemini and how it is matched against a question."""
from dataclasses import dataclass, field

from app.models import Building, CalendarEvent, CampusFact, FeeEntry, Office, Person, ScholarshipTier
from app.services.facts.text import indian_rupees


def _rs(v):
    return f"Rs {indian_rupees(v)}" if v is not None else None


def _join(parts):
    return "; ".join(p for p in parts if p)


def fmt_fee(r: FeeEntry) -> str:
    head = r.programme + (f" ({r.school})" if r.school else "")
    when = ", ".join(x for x in (r.year_of_study, r.academic_year) if x)
    amounts = _join([f"tuition {_rs(r.tuition)}" if r.tuition is not None else "",
                      f"development {_rs(r.development)}" if r.development is not None else "",
                      f"caution money {_rs(r.caution_money)}" if r.caution_money is not None else "",
                      f"other {_rs(r.other)}" if r.other is not None else "",
                      f"total {_rs(r.total)}" if r.total is not None else ""])
    return f"Fee, {head}{', ' + when if when else ''}: {amounts}." + (f" Note: {r.notes}" if r.notes else "")


def fmt_office(r: Office) -> str:
    loc = _join([f"building {r.building}" if r.building else "", f"floor {r.floor}" if r.floor else "",
                 f"room {r.room}" if r.room else ""])
    contact = _join([f"email {r.email}" if r.email else "", f"phone {r.phone}" if r.phone else "",
                     f"extension {r.extension}" if r.extension else ""])
    return _join([f"{r.name}" + (f" ({r.kind})" if r.kind else ""), f"department {r.department}" if r.department else "",
                  f"location: {loc}" if loc else "", f"contact: {contact}" if contact else "",
                  f"working hours: {r.hours}" if r.hours else "", r.responsibilities or ""]) + "."


def fmt_person(r: Person) -> str:
    return _join([r.name, r.designation or "", f"department {r.department}" if r.department else "",
                  "Head of Department" if r.is_hod else "", f"email {r.email}" if r.email else "",
                  f"phone {r.phone}" if r.phone else "", f"office {r.office}" if r.office else ""]) + "."


def fmt_building(r: Building) -> str:
    return _join([f"Building: {r.name}", f"also called {r.aliases}" if r.aliases else "", r.description or "",
                  f"landmarks: {r.landmarks}" if r.landmarks else "",
                  f"map reference: {r.map_reference}" if r.map_reference else ""]) + "."


def fmt_event(r: CalendarEvent) -> str:
    when = r.start_date.isoformat() if r.start_date else "date not stated"
    if r.end_date and r.end_date != r.start_date:
        when += f" to {r.end_date.isoformat()}"
    return _join([f"{r.title}" + (f" ({r.category})" if r.category else ""), when,
                  f"programme {r.programme}" if r.programme else "", f"semester {r.semester}" if r.semester else "",
                  f"academic year {r.academic_year}" if r.academic_year else ""]) + "."


def fmt_scholarship(r: ScholarshipTier) -> str:
    return _join([f"Scholarship: {r.scheme}", f"programme {r.programme}" if r.programme else "",
                  f"basis {r.basis}" if r.basis else "", f"criterion {r.criterion}" if r.criterion else "",
                  f"benefit {r.benefit}" if r.benefit else "", f"cap {r.cap}" if r.cap else "",
                  f"conditions: {r.conditions}" if r.conditions else "",
                  f"academic year {r.academic_year}" if r.academic_year else ""]) + "."


def fmt_general(r: CampusFact) -> str:
    return f"{r.subject}, {r.attribute}: {r.value}."


@dataclass(frozen=True)
class FactType:
    key: str
    model: type
    label: str
    fields: list[str]                       # editable / CSV columns
    required: list[str]
    fmt: callable
    int_fields: list[str] = field(default_factory=list)
    date_fields: list[str] = field(default_factory=list)
    bool_fields: list[str] = field(default_factory=list)
    intents: tuple[str, ...] = ()           # query intents this table answers


COMMON = ["academic_year", "effective_date", "expiry_date", "source_url"]

FACT_TYPES: dict[str, FactType] = {t.key: t for t in [
    FactType("fees", FeeEntry, "Course fees",
             ["school", "programme", "level", "year_of_study", "tuition", "development", "caution_money", "other",
              "total", "notes"] + COMMON, ["programme"], fmt_fee,
             int_fields=["tuition", "development", "caution_money", "other", "total"],
             date_fields=["effective_date", "expiry_date"], intents=("fees",)),
    FactType("offices", Office, "Offices and departments",
             ["name", "kind", "department", "building", "floor", "room", "email", "phone", "extension", "hours",
              "responsibilities"] + COMMON, ["name"], fmt_office,
             date_fields=["effective_date", "expiry_date"], intents=("contact", "location")),
    FactType("people", Person, "Faculty and office holders",
             ["name", "designation", "department", "is_hod", "email", "phone", "office"] + COMMON, ["name"],
             fmt_person, date_fields=["effective_date", "expiry_date"], bool_fields=["is_hod"],
             intents=("people", "contact")),
    FactType("buildings", Building, "Buildings and landmarks",
             ["name", "aliases", "description", "landmarks", "map_reference"] + COMMON, ["name"], fmt_building,
             date_fields=["effective_date", "expiry_date"], intents=("location",)),
    FactType("calendar", CalendarEvent, "Academic calendar and exam dates",
             ["title", "category", "start_date", "end_date", "programme", "semester"] + COMMON, ["title"],
             fmt_event, date_fields=["start_date", "end_date", "effective_date", "expiry_date"],
             intents=("dates",)),
    FactType("scholarships", ScholarshipTier, "Scholarship tiers",
             ["scheme", "programme", "basis", "criterion", "benefit", "cap", "conditions"] + COMMON, ["scheme"],
             fmt_scholarship, date_fields=["effective_date", "expiry_date"], intents=("scholarship",)),
    FactType("general", CampusFact, "Other exact facts (hostel, library ...)",
             ["category", "subject", "attribute", "value"] + COMMON, ["subject", "attribute", "value"], fmt_general,
             date_fields=["effective_date", "expiry_date"],
             intents=("contact", "timings", "hostel", "library", "rules", "general")),
]}


def fact_type(key: str) -> FactType:
    from app.core.errors import AppError

    if key not in FACT_TYPES:
        raise AppError(404, "unknown_fact_type", f"Unknown fact table '{key}'.")
    return FACT_TYPES[key]
