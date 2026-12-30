//! The terms and conditions, and whether the user accepted this edition of them. Shared with the setup program.

use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

pub const TEXT: &str = include_str!("../../TERMOS.md");

#[derive(Serialize, Deserialize)]
struct Accepted {
    edition: String,
    /// Seconds since 1970.
    at: u64,
}

/// The line that says which edition it is. Only a new one is asked again, so a typo can be mended quietly.
fn edition() -> &'static str {
    TEXT.lines().map(str::trim).find(|l| l.starts_with("Edição ")).unwrap_or_default()
}

pub fn file(home: &Path) -> PathBuf {
    home.join("terms.json")
}

pub fn accepted(home: &Path) -> bool {
    let read = fs::read_to_string(file(home)).ok().and_then(|t| serde_json::from_str::<Accepted>(&t).ok());
    read.is_some_and(|a| a.edition == edition())
}

pub fn accept(home: &Path) -> Result<(), String> {
    let at = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs());
    let text = serde_json::to_string_pretty(&Accepted { edition: edition().into(), at }).map_err(|e| e.to_string())?;
    fs::create_dir_all(home).and_then(|()| fs::write(file(home), text)).map_err(|e| format!("Não consegui guardar que aceitaste os termos: {e}"))
}

#[cfg(test)]
mod tests {
    #[test]
    fn asks_for_each_edition_once() {
        use super::*;
        assert!(!edition().is_empty());
        let home = std::env::temp_dir().join(format!("kinetics-terms-{}", std::process::id()));
        assert!(!accepted(&home));
        accept(&home).unwrap();
        assert!(accepted(&home));
        fs::write(file(&home), r#"{"edition":"Edição 0","at":1}"#).unwrap();
        assert!(!accepted(&home));
        fs::remove_dir_all(home).unwrap();
    }
}
