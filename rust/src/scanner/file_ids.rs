//! Identifiants `(dev, ino)` d'un fichier — pour la déduplication des liens
//! durs et la garde anti-boucle des symlinks.
//!
//! Sur Unix, `std` expose `st_dev` / `st_ino` (à partir du `Metadata` déjà
//! obtenu). Sur Windows, `std` ne les expose pas encore sur stable
//! (`windows_by_handle` est instable) : on ouvre le fichier et on appelle
//! `GetFileInformationByHandle` (les mêmes données que `st_ino` / `st_dev`
//! renvoyées par `os.stat` de Python). Sous-module de `scanner`.

use std::fs;
use std::path::Path;

#[cfg(unix)]
pub(super) fn file_ids_from_meta(md: &fs::Metadata) -> Option<(u64, u64)> {
    use std::os::unix::fs::MetadataExt;
    Some((md.dev(), md.ino()))
}

#[cfg(windows)]
pub(super) fn file_ids_from_meta(_md: &fs::Metadata) -> Option<(u64, u64)> {
    None
}

#[cfg(unix)]
pub(super) fn file_ids_from_path(path: &Path) -> Option<(u64, u64)> {
    file_ids_from_meta(&fs::metadata(path).ok()?)
}

#[cfg(windows)]
pub(super) fn file_ids_from_path(path: &Path) -> Option<(u64, u64)> {
    windows_file_ids(path)
}

#[cfg(windows)]
#[link(name = "kernel32")]
extern "system" {
    fn CreateFileW(
        lp_file_name: *const u16,
        dw_desired_access: u32,
        dw_share_mode: u32,
        lp_security_attributes: *mut core::ffi::c_void,
        dw_creation_disposition: u32,
        dw_flags_and_attributes: u32,
        h_template_file: *mut core::ffi::c_void,
    ) -> *mut core::ffi::c_void;
    fn GetFileInformationByHandle(
        h_file: *mut core::ffi::c_void,
        lp_file_information: *mut ByHandleFileInformation,
    ) -> i32;
    fn CloseHandle(h_object: *mut core::ffi::c_void) -> i32;
}

#[cfg(windows)]
#[repr(C)]
struct ByHandleFileInformation {
    file_attributes: u32,
    creation_time: [u32; 2],
    last_access_time: [u32; 2],
    last_write_time: [u32; 2],
    volume_serial_number: u32,
    file_size_high: u32,
    file_size_low: u32,
    number_of_links: u32,
    file_index_high: u32,
    file_index_low: u32,
}

#[cfg(windows)]
fn windows_file_ids(path: &Path) -> Option<(u64, u64)> {
    use std::os::windows::ffi::OsStrExt;
    let wide: Vec<u16> = path.as_os_str().encode_wide().chain(Some(0)).collect();
    const FILE_READ_ATTRIBUTES: u32 = 0x0080;
    const FILE_SHARE_ALL: u32 = 0x1 | 0x2 | 0x4; // read | write | delete
    const OPEN_EXISTING: u32 = 3;
    const FILE_FLAG_BACKUP_SEMANTICS: u32 = 0x0200_0000;
    unsafe {
        let handle = CreateFileW(
            wide.as_ptr(),
            FILE_READ_ATTRIBUTES,
            FILE_SHARE_ALL,
            std::ptr::null_mut(),
            OPEN_EXISTING,
            FILE_FLAG_BACKUP_SEMANTICS,
            std::ptr::null_mut(),
        );
        if handle.is_null() || handle == -1isize as *mut core::ffi::c_void {
            return None;
        }
        let mut info: ByHandleFileInformation = std::mem::zeroed();
        let ok = GetFileInformationByHandle(handle, &mut info);
        CloseHandle(handle);
        if ok == 0 {
            return None;
        }
        let serial = u64::from(info.volume_serial_number);
        let index = (u64::from(info.file_index_high) << 32) | u64::from(info.file_index_low);
        Some((serial, index))
    }
}
