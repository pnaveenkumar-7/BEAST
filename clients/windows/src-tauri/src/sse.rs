use std::collections::HashMap;
use std::time::Duration;

use futures_util::StreamExt;
use reqwest::header::HeaderMap;
use reqwest::Client;
use serde::{Deserialize, Serialize};
use tauri::async_runtime::JoinHandle;
use tauri::{AppHandle, Emitter, Manager, State};
use tokio::sync::Mutex;

use crate::http::build_headers;
use crate::net::validate_request_url;

const EVENT_NAME: &str = "beast://sse";
const MAX_FRAME_BYTES: usize = 1024 * 1024;

#[derive(Default)]
pub struct SseState {
    streams: Mutex<HashMap<String, JoinHandle<()>>>,
}

#[derive(Debug, Deserialize)]
pub struct SseInput {
    pub stream_id: String,
    pub url: String,
    #[serde(default)]
    pub headers: HashMap<String, String>,
    pub body: String,
}

#[derive(Debug, Clone, Serialize)]
struct SsePayload {
    stream_id: String,
    seq: u64,
    event: Option<String>,
    data: String,
    id: Option<String>,
    status: Option<u16>,
    done: bool,
    error: Option<String>,
}

fn emit(app: &AppHandle, payload: SsePayload) {
    let _ = app.emit(EVENT_NAME, payload);
}

fn emit_error(app: &AppHandle, stream_id: &str, seq: u64, status: Option<u16>, message: String) {
    emit(
        app,
        SsePayload {
            stream_id: stream_id.to_string(),
            seq,
            event: None,
            data: String::new(),
            id: None,
            status,
            done: false,
            error: Some(message),
        },
    );
    emit(
        app,
        SsePayload {
            stream_id: stream_id.to_string(),
            seq: seq + 1,
            event: None,
            data: String::new(),
            id: None,
            status,
            done: true,
            error: None,
        },
    );
}

fn emit_done(app: &AppHandle, stream_id: &str, seq: u64) {
    emit(
        app,
        SsePayload {
            stream_id: stream_id.to_string(),
            seq,
            event: None,
            data: String::new(),
            id: None,
            status: None,
            done: true,
            error: None,
        },
    );
}

/// Parses one complete SSE frame. Multiline `data:` fields are joined with `\n`
/// as required by the event-stream format.
fn parse_frame(block: &str) -> Option<(Option<String>, Option<String>, String)> {
    let mut id: Option<String> = None;
    let mut event: Option<String> = None;
    let mut data: Vec<String> = Vec::new();
    let mut saw_field = false;

    for raw_line in block.split('\n') {
        let line = raw_line.strip_suffix('\r').unwrap_or(raw_line);
        if line.is_empty() || line.starts_with(':') {
            continue;
        }
        let (field, value) = match line.find(':') {
            Some(index) => {
                let value = &line[index + 1..];
                (&line[..index], value.strip_prefix(' ').unwrap_or(value))
            }
            None => (line, ""),
        };
        saw_field = true;
        match field {
            "id" => id = Some(value.to_string()).filter(|candidate| !candidate.is_empty()),
            "event" => {
                event = Some(value.trim().to_string()).filter(|candidate| !candidate.is_empty())
            }
            "data" => data.push(value.to_string()),
            _ => {}
        }
    }

    if !saw_field || data.is_empty() {
        return None;
    }
    Some((id, event, data.join("\n")))
}

async fn run_stream(
    app: AppHandle,
    stream_id: String,
    client: Client,
    url: reqwest::Url,
    headers: HeaderMap,
    body: String,
) {
    let mut seq: u64 = 0;
    let request = client
        .post(url)
        .headers(headers)
        .header("accept", "text/event-stream")
        .body(body);

    let response = match request.send().await {
        Ok(response) => response,
        Err(_) => {
            emit_error(&app, &stream_id, seq, None, "Network request failed".to_string());
            cleanup(&app, &stream_id).await;
            return;
        }
    };

    let status = response.status();
    if !status.is_success() {
        let code = status.as_u16();
        // Drain the body so the connection can be reused, but never surface it:
        // server error bodies may contain details the webview must not receive.
        let _ = response.bytes().await;
        let message = if code == 401 {
            "Session expired; sign in again.".to_string()
        } else {
            format!("Stream request failed with HTTP {code}")
        };
        emit_error(&app, &stream_id, seq, Some(code), message);
        cleanup(&app, &stream_id).await;
        return;
    }

    let mut buffer = String::new();
    let mut stream = response.bytes_stream();
    let mut completed = false;

    while let Some(chunk) = stream.next().await {
        let bytes = match chunk {
            Ok(bytes) => bytes,
            Err(_) => {
                emit_error(&app, &stream_id, seq, None, "Stream failed".to_string());
                cleanup(&app, &stream_id).await;
                return;
            }
        };
        buffer.push_str(&String::from_utf8_lossy(&bytes));
        if buffer.contains('\r') {
            buffer = buffer.replace("\r\n", "\n").replace('\r', "\n");
        }
        if buffer.len() > MAX_FRAME_BYTES {
            emit_error(&app, &stream_id, seq, None, "Stream frame is too large".to_string());
            cleanup(&app, &stream_id).await;
            return;
        }

        while let Some(position) = buffer.find("\n\n") {
            let block: String = buffer[..position].to_string();
            buffer.drain(..position + 2);
            if let Some((id, event, data)) = parse_frame(&block) {
                seq += 1;
                if event.as_deref() == Some("complete") {
                    completed = true;
                }
                emit(
                    &app,
                    SsePayload {
                        stream_id: stream_id.clone(),
                        seq,
                        event,
                        data,
                        id,
                        status: Some(status.as_u16()),
                        done: false,
                        error: None,
                    },
                );
                if completed {
                    break;
                }
            }
        }
        if completed {
            break;
        }
    }

    if !completed && !buffer.trim().is_empty() {
        if let Some((id, event, data)) = parse_frame(&buffer) {
            seq += 1;
            emit(
                &app,
                SsePayload {
                    stream_id: stream_id.clone(),
                    seq,
                    event,
                    data,
                    id,
                    status: Some(status.as_u16()),
                    done: false,
                    error: None,
                },
            );
        }
    }

    emit_done(&app, &stream_id, seq + 1);
    cleanup(&app, &stream_id).await;
}

async fn cleanup(app: &AppHandle, stream_id: &str) {
    let state = app.state::<SseState>();
    state.streams.lock().await.remove(stream_id);
}

/// Starts an authenticated SSE request in the Rust process. Parsed frames are
/// delivered as `beast://sse` events; the bearer header is applied only to the
/// outbound Rust request and never appears in the stream URL or emitted events.
#[tauri::command]
pub async fn sse_start(
    app: AppHandle,
    state: State<'_, SseState>,
    input: SseInput,
) -> Result<(), String> {
    if input.stream_id.trim().is_empty() {
        return Err("Stream id must not be empty".to_string());
    }
    let url = validate_request_url(&input.url)?;
    let headers = build_headers(&input.headers)?;
    let client = Client::builder()
        .connect_timeout(Duration::from_secs(15))
        .read_timeout(Duration::from_secs(300))
        .redirect(reqwest::redirect::Policy::none())
        .user_agent("BEAST-Desktop/0.1.0")
        .build()
        .map_err(|_| "Unable to initialise the stream client".to_string())?;

    let stream_id = input.stream_id;
    let app_for_task = app.clone();
    let id_for_task = stream_id.clone();
    let handle = tauri::async_runtime::spawn(async move {
        run_stream(app_for_task, id_for_task, client, url, headers, input.body).await;
    });

    let mut streams = state.streams.lock().await;
    if let Some(previous) = streams.insert(stream_id, handle) {
        previous.abort();
    }
    Ok(())
}

#[tauri::command]
pub async fn sse_cancel(state: State<'_, SseState>, stream_id: String) -> Result<(), String> {
    if let Some(handle) = state.streams.lock().await.remove(&stream_id) {
        handle.abort();
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::parse_frame;

    #[test]
    fn parses_named_multiline_frame() {
        let frame = "id: 42\nevent: delta\ndata: {\"index\":0,\ndata: \"content\":\"hi\"}";
        let parsed = parse_frame(frame).expect("frame");
        assert_eq!(parsed.0.as_deref(), Some("42"));
        assert_eq!(parsed.1.as_deref(), Some("delta"));
        assert_eq!(parsed.2, "{\"index\":0,\n\"content\":\"hi\"}");
    }

    #[test]
    fn ignores_comments_and_empty_frames() {
        assert!(parse_frame(": keep-alive").is_none());
        assert!(parse_frame("event: status").is_none());
        let parsed = parse_frame("event: status\ndata: {\"state\":\"working\"}").expect("frame");
        assert_eq!(parsed.1.as_deref(), Some("status"));
    }
}
