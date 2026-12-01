use std::collections::HashMap;
use std::time::Duration;

use reqwest::header::{HeaderMap, HeaderName, HeaderValue};
use reqwest::Client;
use serde::{Deserialize, Serialize};

use crate::net::validate_request_url;

const MAX_RESPONSE_BYTES: usize = 4 * 1024 * 1024;
const BLOCKED_REQUEST_HEADERS: &[&str] = &[
    "host",
    "content-length",
    "connection",
    "transfer-encoding",
    "upgrade",
    "proxy-authorization",
];

#[derive(Debug, Deserialize)]
pub struct HttpRequestInput {
    pub method: String,
    pub url: String,
    #[serde(default)]
    pub headers: HashMap<String, String>,
    #[serde(default)]
    pub body: Option<String>,
}

#[derive(Debug, Serialize)]
pub struct HttpResponseOutput {
    pub status: u16,
    pub text: String,
}

pub(crate) fn build_headers(input: &HashMap<String, String>) -> Result<HeaderMap, String> {
    let mut headers = HeaderMap::new();
    for (name, value) in input {
        let lower = name.to_ascii_lowercase();
        if BLOCKED_REQUEST_HEADERS.contains(&lower.as_str()) {
            continue;
        }
        let header_name = HeaderName::from_bytes(name.as_bytes())
            .map_err(|_| format!("Invalid request header '{name}'"))?;
        let header_value = HeaderValue::from_str(value)
            .map_err(|_| format!("Invalid value for request header '{name}'"))?;
        headers.insert(header_name, header_value);
    }
    Ok(headers)
}

/// Performs one HTTP request from the Rust process. Redirects are not followed,
/// normal certificate validation is always on, and no request/response values are
/// written to logs by this module.
#[tauri::command]
pub async fn http_request(input: HttpRequestInput) -> Result<HttpResponseOutput, String> {
    let url = validate_request_url(&input.url)?;
    let method = reqwest::Method::from_bytes(input.method.to_ascii_uppercase().as_bytes())
        .map_err(|_| "Invalid HTTP method".to_string())?;
    match method {
        reqwest::Method::GET
        | reqwest::Method::HEAD
        | reqwest::Method::OPTIONS
        | reqwest::Method::POST
        | reqwest::Method::PUT
        | reqwest::Method::PATCH
        | reqwest::Method::DELETE => {}
        _ => return Err("HTTP method is not allowed".to_string()),
    }

    let client = Client::builder()
        .connect_timeout(Duration::from_secs(15))
        .timeout(Duration::from_secs(30))
        .redirect(reqwest::redirect::Policy::none())
        .user_agent("BEAST-Desktop/0.1.0")
        .build()
        .map_err(|_| "Unable to initialise the HTTP client".to_string())?;

    let headers = build_headers(&input.headers)?;
    let mut request = client.request(method, url).headers(headers);
    if let Some(body) = input.body {
        request = request.body(body);
    }

    let response = request
        .send()
        .await
        .map_err(|_| "Network request failed".to_string())?;
    let status = response.status().as_u16();

    let bytes = response
        .bytes()
        .await
        .map_err(|_| "Network response could not be read".to_string())?;
    if bytes.len() > MAX_RESPONSE_BYTES {
        return Err("Server response is too large".to_string());
    }
    let text = String::from_utf8_lossy(&bytes).into_owned();
    Ok(HttpResponseOutput { status, text })
}

#[cfg(test)]
mod tests {
    use super::build_headers;
    use std::collections::HashMap;

    #[test]
    fn strips_transport_owned_headers() {
        let mut input = HashMap::new();
        input.insert("Host".to_string(), "evil.example".to_string());
        input.insert("content-length".to_string(), "999".to_string());
        input.insert("accept".to_string(), "application/json".to_string());
        let headers = build_headers(&input).expect("headers");
        assert!(!headers.contains_key("host"));
        assert!(!headers.contains_key("content-length"));
        assert_eq!(
            headers.get("accept").and_then(|value| value.to_str().ok()),
            Some("application/json")
        );
    }

    #[test]
    fn rejects_invalid_header_values() {
        let mut input = HashMap::new();
        input.insert("authorization".to_string(), "bad\nvalue".to_string());
        assert!(build_headers(&input).is_err());
    }
}
