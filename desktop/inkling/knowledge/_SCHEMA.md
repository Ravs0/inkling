# Lesson format (one file per contract type: `<slug>.json`)

Every lesson must pass `python tools/validate_knowledge.py inkling/knowledge/<slug>.json` before it counts.

```jsonc
{
  "slug": "nda",                         // file name without .json; matches curriculum.json
  "name": "Non-Disclosure Agreement",    // shown to the user
  "aliases": ["NDA", "confidentiality agreement"],   // words that identify this contract in a title or conversation
  "learned_on": "2026-11-22",           // YYYY-MM-DD, the day the lesson was written
  "what_it_is": "one paragraph",
  "when_used": "one paragraph: who uses it and when",
  "governing_law": [{"law": "Indian Contract Act, 1872, s.27", "point": "what it means for this contract"}],
  "essential_variables": [{"item": "Definition of Confidential Information", "why": "...", "look_for": "what good looks like"}],
  "sides": {"parties": [{"name": "Disclosing party", "wants": ["..."]}, {"name": "Receiving party", "wants": ["..."]}]},
  "pros_cons": {"pros": ["..."], "cons": ["..."]},
  "red_flags": [{"id": "kebab-id", "sev": "risk|check", "title": "short", "detail": "why it matters and the fix",
                 "law": "statute/case", "pattern": "case-insensitive Python regex", "example": "text the pattern must match"}],
  "required_clauses": [{"id": "kebab-id", "title": "short", "detail": "why it is needed",
                        "pattern": "regex that finds the clause", "example": "text the pattern must match"}],
  "drafting_tips": ["imperative, specific tips"],
  "clean_example": "a short, well-drafted excerpt of this contract: none of the red flags may match it, every required clause must",
  "cases": [{"name": "case name", "citation": "court, year, citation", "point": "what it decided, in Inkling's words"}],
  "reading": [{"title": "book", "author": "author(s)", "why": "why read it", "key_ideas": ["ideas in Inkling's own words, never quotations"]}],
  "discussion_notes": [{"source": "publication or forum, thread/article title", "url": "https://...", "insight": "what practitioners are saying, in Inkling's own words"}],
  "quiz": [{"q": "question", "a": "answer with the reason"}],
  "sources": ["https://... every page relied on"]
}
```

Rules: Indian law first (current statutes: Labour Codes in force from 21 November 2025, Income-tax Act 2025, DPDP Act 2023 and Rules 2025, etc.). Cite only cases you have confirmed. Summarise books and discussions in your own words: no quotations over 15 words and no reproduced text. Red flags must be precise enough not to fire on ordinary good drafting.
