//! Pool de threads pour paralléliser les `stat()` de fichiers.
//!
//! Comme en Python, on ne soumet au pool que les fichiers du dossier courant
//! (la récursion reste séquentielle), ce qui évite tout deadlock sur les
//! arborescences profondes. Un seul batch est en vol à la fois ; chaque
//! fichier est un job indépendant, les résultats sont réassemblés par index.
//! Sous-module de `scanner`.

use std::path::PathBuf;
use std::sync::{mpsc, Arc, Mutex};
use std::thread;

use super::stat::stat_one;
use super::{FileInfo, ScanShared};

/// Job de stat : (index du fichier dans le batch, chemin).
type StatJob = (usize, PathBuf);
/// Résultat de stat : (index, FileInfo, taille comptée).
type StatResult = (usize, FileInfo, u64);

pub(super) struct StatPool {
    tx: mpsc::SyncSender<StatJob>,
    rx: mpsc::Receiver<StatResult>,
    _workers: Vec<thread::JoinHandle<()>>,
}

impl StatPool {
    pub(super) fn new(workers: usize, shared: Arc<ScanShared>) -> Self {
        let (tx, job_rx): (mpsc::SyncSender<StatJob>, mpsc::Receiver<StatJob>) =
            mpsc::sync_channel(workers * 4);
        let (res_tx, rx) = mpsc::channel();
        // `mpsc::Receiver` n'est pas clonable : on le partage via un Mutex.
        // La distribution des jobs est ainsi sérialisée, pas leur traitement.
        let job_rx = Arc::new(Mutex::new(job_rx));
        let mut handles = Vec::with_capacity(workers);
        for _ in 0..workers {
            let job_rx = job_rx.clone();
            let res_tx = res_tx.clone();
            let shared = shared.clone();
            handles.push(thread::spawn(move || loop {
                let job = job_rx.lock().unwrap().recv();
                let (idx, path) = match job {
                    Ok(j) => j,
                    Err(_) => break,
                };
                let (fi, counted) = stat_one(&path, &shared);
                if res_tx.send((idx, fi, counted)).is_err() {
                    break;
                }
            }));
        }
        drop(res_tx);
        StatPool {
            tx,
            rx,
            _workers: handles,
        }
    }

    /// Calcule les tailles de `paths` (résultats dans le même ordre).
    pub(super) fn stat_batch(&self, paths: Vec<PathBuf>) -> Vec<(FileInfo, u64)> {
        let n = paths.len();
        if n == 0 {
            return Vec::new();
        }
        let mut results: Vec<Option<(FileInfo, u64)>> = Vec::with_capacity(n);
        results.resize_with(n, || None);
        for (i, p) in paths.into_iter().enumerate() {
            self.tx.send((i, p)).expect("stat pool : envoi échoué");
        }
        for _ in 0..n {
            let (i, fi, counted) = self.rx.recv().expect("stat pool : réception échouée");
            results[i] = Some((fi, counted));
        }
        results
            .into_iter()
            .map(|r| r.expect("stat pool : résultat manquant"))
            .collect()
    }
}
