//! Formatage : tailles, pourcentages, barres, couleurs ANSI.
//!
//! Portage de la partie « formatage » de `python/.../display.py`.
//! Sous-module de `display`.

// ── Couleurs ANSI ────────────────────────────────────────────────────────

const ANSI_RESET: &str = "\x1b[0m";
const ANSI_BOLD: &str = "\x1b[1m";
const ANSI_DIM: &str = "\x1b[2m";
const ANSI_RED: &str = "\x1b[31m";
const ANSI_GREEN: &str = "\x1b[32m";
const ANSI_YELLOW: &str = "\x1b[33m";
const ANSI_BLUE: &str = "\x1b[34m";
const ANSI_MAGENTA: &str = "\x1b[35m";
const ANSI_CYAN: &str = "\x1b[36m";

fn ansi_code(name: &str) -> &'static str {
    match name {
        "bold" => ANSI_BOLD,
        "dim" => ANSI_DIM,
        "red" => ANSI_RED,
        "green" => ANSI_GREEN,
        "yellow" => ANSI_YELLOW,
        "blue" => ANSI_BLUE,
        "magenta" => ANSI_MAGENTA,
        "cyan" => ANSI_CYAN,
        _ => "",
    }
}

/// Enveloppe `text` dans une couleur ANSI si `enabled` et `color` non None.
///
/// Équivalent de `paint(text, color, enabled)` de Python.
pub fn paint(text: &str, color: Option<&str>, enabled: bool) -> String {
    if !enabled {
        return text.to_string();
    }
    match color {
        Some(c) => format!("{}{}{}", ansi_code(c), text, ANSI_RESET),
        None => text.to_string(),
    }
}

/// Alignement (équivalents de `str.rjust` / `str.ljust` de Python).
pub(crate) fn rjust(s: &str, width: usize) -> String {
    format!("{:>width$}", s, width = width)
}

pub(crate) fn ljust(s: &str, width: usize) -> String {
    format!("{:<width$}", s, width = width)
}

/// Calcule le pourcentage de `part` par rapport à `total`.
pub fn format_percent(part: u64, total: u64, decimals: usize) -> String {
    if total == 0 {
        return format!("{:.*}%", decimals, 0.0f64);
    }
    format!("{:.*}%", decimals, part as f64 / total as f64 * 100.0)
}

/// Ratio part/total sécurisé contre la division par zéro.
pub(crate) fn safe_ratio(part: u64, total: u64) -> f64 {
    if total > 0 {
        part as f64 / total as f64
    } else {
        0.0
    }
}

/// Arrondi « au plus proche, départage pair » — équivalent de `round` Python
/// (qui utilise le « banker's rounding », contrairement à `f64::round`).
fn round_half_even(x: f64) -> i64 {
    let f = x.floor();
    let diff = x - f;
    if diff < 0.5 {
        f as i64
    } else if diff > 0.5 {
        (f + 1.0) as i64
    } else if (f as i64) % 2 == 0 {
        f as i64
    } else {
        (f + 1.0) as i64
    }
}

/// Construit une barre ASCII proportionnelle à `ratio` (largeur `width`).
pub fn make_bar(ratio: f64, width: usize) -> String {
    let ratio = ratio.clamp(0.0, 1.0);
    let filled = (round_half_even(ratio * width as f64) as usize).min(width);
    "█".repeat(filled) + &"░".repeat(width - filled)
}

/// Formate une taille en octets en unité lisible (Ko, Mo, Go…).
///
/// Exemples : `1.5 Ko`, `23.0 Mo`, `4.2 Go` ; avec `decimals = 0` : `23 Mo`.
pub fn format_size(size: u64, decimals: usize) -> String {
    let units = ["o", "Ko", "Mo", "Go", "To"];
    let mut s = size;
    for unit in units {
        if s < 1024 {
            return format!("{:.*} {}", decimals, s as f64, unit);
        }
        s /= 1024;
    }
    format!("{:.*} Po", decimals, s as f64)
}

/// Convertit une chaîne comme `"10Mo"` ou `"1.5Go"` en octets.
///
/// Accepte `O`, `KO`, `MO`, `GO`, `TO` (insensible à la casse) ou un nombre
/// brut en octets. Erreur sur format invalide.
pub fn parse_size(text: &str) -> Result<u64, String> {
    let text = text.trim().to_uppercase();
    if text.is_empty() {
        return Err("Chaîne vide".to_string());
    }
    const UNITS: [(&str, u64); 5] = [
        ("TO", 1024u64.pow(4)),
        ("GO", 1024u64.pow(3)),
        ("MO", 1024u64.pow(2)),
        ("KO", 1024),
        ("O", 1),
    ];
    // Cherche l'unité la plus longue correspondante.
    for (unit, multiplier) in UNITS {
        if let Some(stripped) = text.strip_suffix(unit) {
            let num_part = stripped.trim();
            let value: f64 = num_part
                .parse()
                .map_err(|_| format!("Nombre invalide : '{}'", num_part))?;
            return Ok((value * multiplier as f64) as u64);
        }
    }
    // Pas d'unité trouvée → on suppose des octets.
    text.parse()
        .map_err(|_| format!("Format de taille invalide : '{}' (ex: 10Mo, 1Go)", text))
}

/// Critère de tri des entrées.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum SortBy {
    Size,
    Name,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn format_size_bytes() {
        assert_eq!(format_size(0, 1), "0.0 o");
        assert_eq!(format_size(512, 1), "512.0 o");
        assert_eq!(format_size(1023, 1), "1023.0 o");
    }

    #[test]
    fn format_size_units() {
        assert_eq!(format_size(1024, 1), "1.0 Ko");
        assert_eq!(format_size(1536, 1), "1.0 Ko");
        assert_eq!(format_size(1024 * 1024, 1), "1.0 Mo");
        assert_eq!(format_size(5 * 1024 * 1024, 1), "5.0 Mo");
        assert_eq!(format_size(1024u64.pow(3), 1), "1.0 Go");
        assert_eq!(format_size(10 * 1024u64.pow(3), 1), "10.0 Go");
        assert_eq!(format_size(1024u64.pow(4), 1), "1.0 To");
    }

    #[test]
    fn format_size_decimals() {
        assert_eq!(format_size(0, 0), "0 o");
        assert_eq!(format_size(512, 0), "512 o");
        assert_eq!(format_size(1024, 0), "1 Ko");
        assert_eq!(format_size(5000, 0), "4 Ko");
        assert_eq!(format_size(1024 * 1024, 0), "1 Mo");
        assert_eq!(format_size(512, 2), "512.00 o");
        assert_eq!(format_size(1024, 2), "1.00 Ko");
        assert_eq!(format_size(1024 * 1024, 2), "1.00 Mo");
    }

    #[test]
    fn parse_size_basic() {
        assert_eq!(parse_size("500").unwrap(), 500);
        assert_eq!(parse_size("0").unwrap(), 0);
        assert_eq!(parse_size("1024").unwrap(), 1024);
    }

    #[test]
    fn parse_size_units() {
        assert_eq!(parse_size("1Ko").unwrap(), 1024);
        assert_eq!(parse_size("10KO").unwrap(), 10 * 1024);
        assert_eq!(parse_size("1.5Ko").unwrap(), (1.5 * 1024.0) as u64);
        assert_eq!(parse_size("1Mo").unwrap(), 1024 * 1024);
        assert_eq!(parse_size("10Mo").unwrap(), 10 * 1024 * 1024);
        assert_eq!(parse_size("1Go").unwrap(), 1024u64.pow(3));
        assert_eq!(parse_size("2GO").unwrap(), 2 * 1024u64.pow(3));
        assert_eq!(parse_size("1To").unwrap(), 1024u64.pow(4));
        assert_eq!(parse_size("512O").unwrap(), 512);
        assert_eq!(parse_size("1o").unwrap(), 1);
    }

    #[test]
    fn parse_size_invalid() {
        assert!(parse_size("abc").is_err());
        assert!(parse_size("").is_err());
        assert!(parse_size("10Xo").is_err());
    }

    #[test]
    fn format_percent_basic() {
        assert_eq!(format_percent(300, 600, 1), "50.0%");
        assert_eq!(format_percent(600, 600, 1), "100.0%");
        assert_eq!(format_percent(0, 600, 1), "0.0%");
        assert_eq!(format_percent(100, 0, 1), "0.0%");
        assert_eq!(format_percent(150, 600, 2), "25.00%");
    }

    #[test]
    fn make_bar_basic() {
        assert_eq!(make_bar(1.0, 10), "█".repeat(10));
        assert_eq!(make_bar(0.0, 10), "░".repeat(10));
        assert_eq!(make_bar(0.5, 10), "█████░░░░░");
        assert_eq!(make_bar(-0.5, 10), "░".repeat(10));
        assert_eq!(make_bar(1.5, 10), "█".repeat(10));
        assert_eq!(make_bar(0.5, 5), "██░░░");
    }

    #[test]
    fn paint_basic() {
        assert_eq!(paint("abc", Some("red"), false), "abc");
        assert_eq!(paint("abc", Some("blue"), true), "\x1b[34mabc\x1b[0m");
        assert_eq!(paint("abc", None, true), "abc");
    }
}
