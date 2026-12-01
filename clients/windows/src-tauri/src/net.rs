use url::Url;

/// Sensitive query keys must never travel in a URL, even a development one.
const SENSITIVE_QUERY_KEYS: &[&str] = &[
    "token",
    "access_token",
    "accesstoken",
    "auth",
    "authorization",
    "bearer",
    "secret",
    "password",
    "passwd",
    "credential",
    "api_key",
    "apikey",
    "idempotency_key",
    "idempotency-key",
    "idempotencykey",
    "session",
];

/// Accepts HTTPS anywhere and plain HTTP only for explicit loopback development.
/// URLs carrying credentials, fragments or sensitive query parameters are rejected.
pub fn validate_request_url(raw: &str) -> Result<Url, String> {
    let url = Url::parse(raw).map_err(|_| "Invalid request URL".to_string())?;
    if !url.username().is_empty() || url.password().is_some() {
        return Err("Request URL must not contain credentials".to_string());
    }
    if url.fragment().is_some() {
        return Err("Request URL must not contain a fragment".to_string());
    }
    for (key, _) in url.query_pairs() {
        if SENSITIVE_QUERY_KEYS.contains(&key.to_ascii_lowercase().as_str()) {
            return Err(format!(
                "Sensitive parameter '{}' must not be placed in a URL",
                key
            ));
        }
    }
    match url.scheme() {
        "https" => Ok(url),
        "http" => {
            let host = url.host_str().unwrap_or_default();
            if host == "localhost" || host == "127.0.0.1" || host == "::1" {
                Ok(url)
            } else {
                Err("HTTP is allowed only for localhost/127.0.0.1".to_string())
            }
        }
        _ => Err("Request URL must use HTTPS".to_string()),
    }
}

#[cfg(test)]
mod tests {
    use super::validate_request_url;

    #[test]
    fn accepts_https_and_loopback_http() {
        assert!(validate_request_url("https://beast.example/api/v1/system/version").is_ok());
        assert!(validate_request_url("http://127.0.0.1:8000/api/v1/system/version").is_ok());
        assert!(validate_request_url("http://localhost:8000/health").is_ok());
    }

    #[test]
    fn rejects_insecure_or_credentialed_urls() {
        assert!(validate_request_url("http://beast.example/api/v1").is_err());
        assert!(validate_request_url("https://user:secret@beast.example/api").is_err());
        assert!(validate_request_url("https://beast.example/api#fragment").is_err());
        assert!(validate_request_url("https://beast.example/api?access_token=secret").is_err());
        assert!(validate_request_url("ftp://beast.example/api").is_err());
    }
}
