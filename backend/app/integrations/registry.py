from dataclasses import dataclass

from app.core.config import get_settings


@dataclass(frozen=True)
class IntegrationAction:
    name: str
    required_scope: str
    description: str


@dataclass(frozen=True)
class IntegrationDefinition:
    id: str
    name: str
    required_scopes: tuple[str, ...]
    actions: tuple[IntegrationAction, ...]


DEFINITIONS: tuple[IntegrationDefinition, ...] = (
    IntegrationDefinition(
        id="gmail",
        name="Gmail",
        required_scopes=("gmail.readonly", "gmail.send"),
        actions=(
            IntegrationAction(
                "read_message", "gmail.readonly", "Read a single message by id"
            ),
            IntegrationAction("send_message", "gmail.send", "Prepare an outbound email"),
        ),
    ),
    IntegrationDefinition(
        id="google_calendar",
        name="Google Calendar",
        required_scopes=("calendar.readonly", "calendar.events"),
        actions=(
            IntegrationAction(
                "list_events", "calendar.readonly", "List events in a date window"
            ),
            IntegrationAction(
                "create_event", "calendar.events", "Prepare a calendar event"
            ),
        ),
    ),
    IntegrationDefinition(
        id="browser",
        name="Browser control",
        required_scopes=("browser.navigate",),
        actions=(
            IntegrationAction(
                "navigate", "browser.navigate", "Validate an HTTPS URL in an allowlist"
            ),
            IntegrationAction(
                "read_page", "browser.navigate", "Prepare a page-read request"
            ),
        ),
    ),
)


def get_definition(provider_id: str) -> IntegrationDefinition | None:
    return next((item for item in DEFINITIONS if item.id == provider_id), None)


def is_enabled(provider_id: str) -> bool:
    configured = {
        item.strip().lower()
        for item in get_settings().integration_providers
        if item.strip()
    }
    return provider_id.lower() in configured
