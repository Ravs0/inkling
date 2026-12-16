//! Python bindings for Harper (Automattic's offline grammar checker, Apache-2.0), for Inkling.
//! One persistent checker; `lint(text)` returns every issue with its rule name and suggested edits,
//! using character offsets into the text (the same indexing Python strings use).
use std::sync::Arc;

use harper_core::linting::{LintGroup, Suggestion};
use harper_core::parsers::PlainEnglish;
use harper_core::spell::{Dictionary, FstDictionary, MergedDictionary, MutableDictionary};
use harper_core::{Dialect, DictWordMetadata, Document};
use pyo3::prelude::*;
use pyo3::types::PyDict;

#[pyclass(unsendable)]
struct Checker {
    linter: LintGroup,
    dict: Arc<MergedDictionary>,
}

fn dialect(name: &str) -> Dialect {
    match name.to_ascii_lowercase().as_str() {
        "american" | "us" => Dialect::American,
        "british" | "uk" => Dialect::British,
        "canadian" => Dialect::Canadian,
        "australian" => Dialect::Australian,
        _ => Dialect::Indian,
    }
}

fn build(words: &[String], dialect_name: &str) -> (LintGroup, Arc<MergedDictionary>) {
    let mut merged = MergedDictionary::new();
    merged.add_dictionary(FstDictionary::curated());
    if !words.is_empty() {
        let mut extra = MutableDictionary::new();
        let entries: Vec<(Vec<char>, DictWordMetadata)> =
            words.iter().map(|w| (w.chars().collect(), DictWordMetadata::default())).collect();
        extra.extend_words(entries.iter().map(|(w, m)| (w.as_slice(), m.clone())));
        merged.add_dictionary(Arc::new(extra));
    }
    let dict = Arc::new(merged);
    (LintGroup::new_curated(dict.clone(), dialect(dialect_name)), dict)
}

#[pymethods]
impl Checker {
    /// Checker(dialect="indian", words=[]): words are extra vocabulary that is never flagged as misspelt.
    #[new]
    #[pyo3(signature = (dialect="indian", words=Vec::new()))]
    fn new(dialect: &str, words: Vec<String>) -> Self {
        let (linter, dict) = build(&words, dialect);
        Checker { linter, dict }
    }

    /// Turn one rule on or off by name (the names `lint` reports).
    fn set_rule(&mut self, name: &str, enabled: bool) {
        self.linter.config.set_rule_enabled(name, enabled);
    }

    fn knows(&self, word: &str) -> bool {
        let w: Vec<char> = word.chars().collect();
        self.dict.contains_word(&w)
    }

    /// Every issue in `text`: dicts with start, end, rule, kind, message, priority, suggestions.
    /// A suggestion is ("replace", text), ("insert", text) or ("remove", "").
    fn lint<'py>(&mut self, py: Python<'py>, text: &str) -> PyResult<Vec<Bound<'py, PyDict>>> {
        let doc = Document::new_curated(text, &PlainEnglish);
        let mut out = Vec::new();
        for (rule, lints) in self.linter.organized_lints(&doc) {
            for l in lints {
                let d = PyDict::new(py);
                d.set_item("start", l.span.start)?;
                d.set_item("end", l.span.end)?;
                d.set_item("rule", rule.clone())?;
                d.set_item("kind", format!("{:?}", l.lint_kind))?;
                d.set_item("message", l.message.clone())?;
                d.set_item("priority", l.priority)?;
                let sugg: Vec<(String, String)> = l
                    .suggestions
                    .iter()
                    .map(|s| match s {
                        Suggestion::ReplaceWith(c) => ("replace".to_string(), c.iter().collect()),
                        Suggestion::InsertAfter(c) => ("insert".to_string(), c.iter().collect()),
                        Suggestion::Remove => ("remove".to_string(), String::new()),
                    })
                    .collect();
                d.set_item("suggestions", sugg)?;
                out.push(d);
            }
        }
        Ok(out)
    }
}

#[pymodule]
fn inkling_harper(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<Checker>()?;
    Ok(())
}
