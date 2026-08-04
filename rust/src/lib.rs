//! # storage-check
//!
//! Analyse l'occupation disque d'un dossier de façon **arborescente**,
//! directement en ligne de commande.
//!
//! Portage en Rust du programme Python `python/storage-check` (modules
//! `scanner`, `display`, `report`, `cli`), avec le même comportement et la
//! même sortie, sans dépendance externe.

pub mod cli;
pub mod display;
pub mod report;
pub mod scanner;

/// Version du programme (alignée sur la version Python `0.1.0`).
pub const VERSION: &str = "0.1.0";
