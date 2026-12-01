mod http;
mod net;
mod secure_store;
mod sse;

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_notification::init())
        .manage(sse::SseState::default())
        .invoke_handler(tauri::generate_handler![
            http::http_request,
            secure_store::secure_store_get,
            secure_store::secure_store_set,
            secure_store::secure_store_delete,
            sse::sse_start,
            sse::sse_cancel,
        ])
        .run(tauri::generate_context!())
        .expect("error while running BEAST Desktop");
}
