//! Windows Credential Manager adapter for BEAST client secrets.
//!
//! Only opaque access tokens and per-owner idempotency keys are stored. Values
//! never pass through the webview's local storage, IndexedDB, URLs or logs.

const TARGET_PREFIX: &str = "BEAST Desktop/";
const MAX_KEY_CHARS: usize = 512;
const MAX_VALUE_BYTES: usize = 2500;
const USER_NAME: &str = "BEAST Desktop";

fn target_name(key: &str) -> Result<String, String> {
    if key.trim().is_empty() {
        return Err("Credential key must not be empty".to_string());
    }
    if key.chars().count() > MAX_KEY_CHARS {
        return Err("Credential key is too long".to_string());
    }
    if key.chars().any(|character| character.is_control()) {
        return Err("Credential key contains control characters".to_string());
    }
    Ok(format!("{TARGET_PREFIX}{key}"))
}

#[cfg(windows)]
mod platform {
    use std::ptr;

    use windows_sys::Win32::Foundation::{GetLastError, ERROR_NOT_FOUND, FILETIME};
    use windows_sys::Win32::Security::Credentials::{
        CredDeleteW, CredFree, CredReadW, CredWriteW, CREDENTIALW, CRED_PERSIST_LOCAL_MACHINE,
        CRED_TYPE_GENERIC,
    };

    use super::{MAX_VALUE_BYTES, USER_NAME};

    fn wide(value: &str) -> Vec<u16> {
        value.encode_utf16().chain(std::iter::once(0)).collect()
    }

    pub fn set(target: &str, value: &str) -> Result<(), String> {
        if value.is_empty() {
            return Err("Credential value must not be empty".to_string());
        }
        if value.len() > MAX_VALUE_BYTES {
            return Err("Credential value is too large".to_string());
        }

        let mut target_wide = wide(target);
        let mut user_wide = wide(USER_NAME);
        let mut blob = value.as_bytes().to_vec();
        let credential = CREDENTIALW {
            Flags: 0,
            Type: CRED_TYPE_GENERIC,
            TargetName: target_wide.as_mut_ptr(),
            Comment: ptr::null_mut(),
            LastWritten: FILETIME {
                dwLowDateTime: 0,
                dwHighDateTime: 0,
            },
            CredentialBlobSize: blob.len() as u32,
            CredentialBlob: blob.as_mut_ptr(),
            Persist: CRED_PERSIST_LOCAL_MACHINE,
            AttributeCount: 0,
            Attributes: ptr::null_mut(),
            TargetAlias: ptr::null_mut(),
            UserName: user_wide.as_mut_ptr(),
        };

        // SAFETY: all pointers in `credential` refer to live buffers for the duration
        // of the call and the structure matches the Windows Credential API layout.
        let written = unsafe { CredWriteW(&credential, 0) };
        if written == 0 {
            return Err("Windows Credential Manager rejected the credential".to_string());
        }
        Ok(())
    }

    pub fn get(target: &str) -> Result<Option<String>, String> {
        let target_wide = wide(target);
        let mut credential: *mut CREDENTIALW = ptr::null_mut();
        // SAFETY: the target pointer is a valid NUL-terminated UTF-16 string and the
        // output pointer is valid for the duration of the call.
        let read = unsafe { CredReadW(target_wide.as_ptr(), CRED_TYPE_GENERIC, 0, &mut credential) };
        if read == 0 {
            // SAFETY: GetLastError has no preconditions.
            let error = unsafe { GetLastError() };
            if error == ERROR_NOT_FOUND {
                return Ok(None);
            }
            return Err("Windows Credential Manager could not read the credential".to_string());
        }
        if credential.is_null() {
            return Ok(None);
        }

        // SAFETY: CredReadW returned a valid credential pointer owned by the API.
        let result = unsafe {
            let item = &*credential;
            let bytes = if item.CredentialBlobSize == 0 || item.CredentialBlob.is_null() {
                Vec::new()
            } else {
                std::slice::from_raw_parts(
                    item.CredentialBlob,
                    item.CredentialBlobSize as usize,
                )
                .to_vec()
            };
            CredFree(credential as *const core::ffi::c_void);
            bytes
        };

        String::from_utf8(result)
            .map(Some)
            .map_err(|_| "Stored credential is not valid UTF-8".to_string())
    }

    pub fn delete(target: &str) -> Result<(), String> {
        let target_wide = wide(target);
        // SAFETY: the target pointer is a valid NUL-terminated UTF-16 string.
        let deleted = unsafe { CredDeleteW(target_wide.as_ptr(), CRED_TYPE_GENERIC, 0) };
        if deleted == 0 {
            // SAFETY: GetLastError has no preconditions.
            let error = unsafe { GetLastError() };
            if error != ERROR_NOT_FOUND {
                return Err("Windows Credential Manager could not delete the credential".to_string());
            }
        }
        Ok(())
    }
}

#[cfg(not(windows))]
mod platform {
    pub fn set(_target: &str, _value: &str) -> Result<(), String> {
        Err("Secure credential storage is available only on Windows".to_string())
    }

    pub fn get(_target: &str) -> Result<Option<String>, String> {
        Err("Secure credential storage is available only on Windows".to_string())
    }

    pub fn delete(_target: &str) -> Result<(), String> {
        Err("Secure credential storage is available only on Windows".to_string())
    }
}

#[tauri::command]
pub fn secure_store_set(key: String, value: String) -> Result<(), String> {
    let target = target_name(&key)?;
    platform::set(&target, &value)
}

#[tauri::command]
pub fn secure_store_get(key: String) -> Result<Option<String>, String> {
    let target = target_name(&key)?;
    platform::get(&target)
}

#[tauri::command]
pub fn secure_store_delete(key: String) -> Result<(), String> {
    let target = target_name(&key)?;
    platform::delete(&target)
}

#[cfg(test)]
mod tests {
    use super::{platform, target_name, MAX_KEY_CHARS};

    fn test_key() -> String {
        format!(
            "beast:test:{}:{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map(|value| value.as_nanos())
                .unwrap_or_default()
        )
    }

    #[test]
    fn rejects_unsafe_keys() {
        assert!(target_name("").is_err());
        assert!(target_name("   ").is_err());
        assert!(target_name("bad\nkey").is_err());
        assert!(target_name(&"x".repeat(MAX_KEY_CHARS + 1)).is_err());
        assert!(target_name("beast:auth:v1:owner:access-token").is_ok());
    }

    #[cfg(windows)]
    #[test]
    fn credential_round_trip_and_delete() {
        let key = test_key();
        assert_eq!(platform::get(&key).expect("initial read"), None);
        platform::set(&key, "opaque-test-token").expect("write credential");
        assert_eq!(
            platform::get(&key).expect("read credential"),
            Some("opaque-test-token".to_string())
        );
        platform::delete(&key).expect("delete credential");
        assert_eq!(platform::get(&key).expect("read after delete"), None);
        // Deleting a missing credential is idempotent.
        platform::delete(&key).expect("idempotent delete");
    }
}
