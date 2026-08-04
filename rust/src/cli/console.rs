//! Console : progression, erreurs et support ANSI/UTF-8 (Windows).
//!
//! Regroupe les callbacks de progression / erreurs utilisés par le scan et
//! l'activation des séquences ANSI + du codepage UTF-8 sur la console Windows
//! (équivalent de `_configure_output_encoding()` de Python). Sous-module de
//! `cli`.

use std::io::IsTerminal;
use std::path::Path;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};

use crate::scanner::{ErrorCb, ProgressCb};

// ── Callbacks de progression / erreurs ───────────────────────────────────

const SPINNER: &str = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏";

/// Crée un callback de progression avec dossier courant et sablier.
pub(crate) fn make_progress_callback() -> Arc<ProgressCb> {
    #[derive(Default)]
    struct ProgressState {
        last_parent: String,
        idx: usize,
        count: usize,
    }
    let state = Arc::new(Mutex::new(ProgressState::default()));
    let spinner: Vec<char> = SPINNER.chars().collect();
    Arc::new(move |path: &Path| {
        let parent = path
            .parent()
            .map(|p| p.to_string_lossy().into_owned())
            .unwrap_or_default();
        let mut st = state.lock().unwrap();
        if st.last_parent != parent {
            st.last_parent = parent.clone();
            st.count = 0;
        }
        st.count += 1;
        // N'affiche que toutes les 50 entrées pour éviter le flood.
        if st.count % 50 == 0 {
            st.idx = (st.idx + 1) % spinner.len();
            let ch = spinner[st.idx];
            print!("\r  {} Scan… {} ", ch, parent);
            let _ = std::io::Write::flush(&mut std::io::stdout());
        }
    })
}

/// Crée un callback qui signale les entrées inaccessibles sur stderr.
pub(crate) fn make_error_callback(counter: Arc<AtomicUsize>) -> Arc<ErrorCb> {
    Arc::new(move |path: &Path, kind: &str| {
        counter.fetch_add(1, Ordering::SeqCst);
        eprintln!("  ⚠ Accès refusé : {}  ({})", path.display(), kind);
    })
}

// ── Windows : couleurs ANSI + UTF-8 ──────────────────────────────────────

#[cfg(windows)]
#[link(name = "kernel32")]
extern "system" {
    fn GetStdHandle(n_std_handle: u32) -> *mut core::ffi::c_void;
    fn GetConsoleMode(h_console_output: *mut core::ffi::c_void, lp_mode: *mut u32) -> i32;
    fn SetConsoleMode(h_console_output: *mut core::ffi::c_void, dw_mode: u32) -> i32;
    fn SetConsoleOutputCP(w_code_page_id: u32) -> i32;
}

/// Active le support des séquences ANSI et de l'UTF-8 sur la console Windows
/// (si possible).
#[cfg(windows)]
pub(crate) fn enable_ansi_if_console() {
    if !std::io::stdout().is_terminal() {
        return;
    }
    const STD_OUTPUT_HANDLE: u32 = -11i32 as u32;
    const ENABLE_VIRTUAL_TERMINAL_PROCESSING: u32 = 0x0004;
    const CP_UTF8: u32 = 65001;
    unsafe {
        // Codepage de sortie UTF-8 (affiche correctement le sablier, l'arbre…).
        SetConsoleOutputCP(CP_UTF8);
        let handle = GetStdHandle(STD_OUTPUT_HANDLE);
        if handle.is_null() || handle == -1isize as *mut core::ffi::c_void {
            return;
        }
        let mut mode: u32 = 0;
        if GetConsoleMode(handle, &mut mode) == 0 {
            return;
        }
        SetConsoleMode(handle, mode | ENABLE_VIRTUAL_TERMINAL_PROCESSING);
    }
}

#[cfg(not(windows))]
pub(crate) fn enable_ansi_if_console() {}
