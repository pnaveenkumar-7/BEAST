from dataclasses import dataclass
from enum import StrEnum


class ProviderName(StrEnum):
    WEB_PUSH = "web_push"
    FCM = "fcm"
    NATIVE = "native"


@dataclass(frozen=True)
class ProviderStatus:
    name: str
    enabled: bool
    detail: str


PROVIDER_ORDER: tuple[ProviderName, ...] = (
    ProviderName.WEB_PUSH,
    ProviderName.FCM,
    ProviderName.NATIVE,
)


def build_provider_statuses(
    *, web_push_configured: bool, fcm_configured: bool
) -> list[ProviderStatus]:
    """Describe delivery channels without exposing any provider credential."""
    details = {
        ProviderName.WEB_PUSH: (
            "configured" if web_push_configured else "not_configured"
        ),
        ProviderName.FCM: "configured" if fcm_configured else "not_configured",
        ProviderName.NATIVE: "while_app_running",
    }
    enabled = {
        ProviderName.WEB_PUSH: web_push_configured,
        ProviderName.FCM: fcm_configured,
        ProviderName.NATIVE: True,
    }
    return [
        ProviderStatus(
            name=provider.value,
            enabled=enabled[provider],
            detail=details[provider],
        )
        for provider in PROVIDER_ORDER
    ]
