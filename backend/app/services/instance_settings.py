"""Effective instance settings: values saved by the administrator, else the ``.env`` ones.

A section saved from the app (``sso``, ``smtp``, ``observability_export``) replaces the matching environment variables
as a whole, so an administrator never has to edit ``.env`` after installation, and an
instance configured through ``.env`` keeps working unchanged. Secrets are encrypted at rest
and only ever returned masked.
"""

import base64
from dataclasses import dataclass, field
from typing import Any, Literal

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import decrypt_api_key, encrypt_api_key, mask_api_key
from app.models.instance import InstanceSetting

SSO_SECTION = "sso"
SMTP_SECTION = "smtp"
EXPORT_SECTION = "observability_export"

ExportTool = Literal["langfuse", "phoenix", "otlp"]


@dataclass(frozen=True)
class SsoConfig:
    """Enterprise sign-in through an OpenID Connect provider.

    Attributes:
        enabled (bool): Whether the sign-in button is offered.
        issuer_url (str): Provider issuer URL (its discovery document lives below it).
        client_id (str): Client registered at the provider.
        client_secret (str): Client secret.
        button_label (str): Name shown on the sign-in button.
        allowed_domains (tuple[str, ...]): Email domains allowed to sign in; empty for any.
        source (str): ``app`` when saved by an administrator, ``env`` otherwise.
    """

    enabled: bool = False
    issuer_url: str = ""
    client_id: str = ""
    client_secret: str = ""
    button_label: str = "Single sign-on"
    allowed_domains: tuple[str, ...] = field(default_factory=tuple)
    source: str = "env"

    @property
    def ready(self) -> bool:
        """Whether sign-in can start: enabled and fully configured."""
        return self.enabled and bool(self.issuer_url and self.client_id)


@dataclass(frozen=True)
class SmtpConfig:
    """Email server used for invitations and password resets.

    Attributes:
        enabled (bool): Whether emails are sent.
        host (str): SMTP server host.
        port (int): SMTP server port.
        username (str): Login, empty for none.
        password (str): Password.
        from_address (str): Sender address.
        use_tls (bool): Whether to upgrade the connection with STARTTLS.
        source (str): ``app`` when saved by an administrator, ``env`` otherwise.
    """

    enabled: bool = False
    host: str = ""
    port: int = 587
    username: str = ""
    password: str = ""
    from_address: str = ""
    use_tls: bool = True
    source: str = "env"

    @property
    def ready(self) -> bool:
        """Whether emails can be sent."""
        return self.enabled and bool(self.host)


@dataclass(frozen=True)
class ExportConfig:
    """Copy of the traces sent to the company's own observability tool (self-hosted only).

    Attributes:
        enabled (bool): Whether traces are exported.
        tool (ExportTool): Preset that decides how credentials become headers.
        endpoint (str): Base URL of the OTLP/HTTP receiver.
        public_key (str): Langfuse public key.
        secret_key (str): Langfuse secret key.
        api_key (str): Phoenix API key, empty when its authentication is off.
        raw_headers (str): Other tools: ``key=value,key2=value2`` headers.
        include_content (bool): Whether prompts, answers and tool data are sent too.
        source (str): ``app`` when saved by an administrator, ``env`` otherwise.
    """

    enabled: bool = False
    tool: ExportTool = "otlp"
    endpoint: str = ""
    public_key: str = ""
    secret_key: str = ""
    api_key: str = ""
    raw_headers: str = ""
    include_content: bool = False
    source: str = "env"

    @property
    def ready(self) -> bool:
        """Whether traces can be sent: enabled with an endpoint."""
        return self.enabled and bool(self.endpoint)

    @property
    def headers(self) -> dict[str, str]:
        """Builds the HTTP headers of the export from the tool's credentials.

        Returns:
            dict[str, str]: Authentication headers, empty when the tool needs none.
        """
        if self.tool == "langfuse":
            # [Langfuse] Basic auth with the project's key pair, as its OTLP endpoint expects
            pair = f"{self.public_key}:{self.secret_key}".encode()
            return {"Authorization": f"Basic {base64.b64encode(pair).decode()}"}
        if self.tool == "phoenix":
            return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        return parse_headers(self.raw_headers)


def parse_headers(raw: str | None) -> dict[str, str]:
    """Parses headers in the OpenTelemetry ``key=value,key2=value2`` format.

    Args:
        raw (str | None): Raw header string.

    Returns:
        dict[str, str]: Header mapping; malformed pairs are ignored.
    """
    headers: dict[str, str] = {}
    for pair in (raw or "").split(","):
        key, sep, value = pair.partition("=")
        if sep and key.strip():
            headers[key.strip()] = value.strip()
    return headers


def _load_section(key: str) -> dict[str, Any] | None:
    """Reads a saved settings section.

    Args:
        key (str): Section name.

    Returns:
        dict[str, Any] | None: Saved values, or None when the section was never saved.
    """
    with SessionLocal() as db:
        row = db.get(InstanceSetting, key)
        return dict(row.value) if row is not None else None


def _decrypt(value: Any) -> str:
    """Decrypts a stored secret, tolerating an empty value.

    Args:
        value (Any): Encrypted secret or empty value.

    Returns:
        str: Plain secret, empty when absent.
    """
    return (decrypt_api_key(str(value)) or "") if value else ""


def sso_config() -> SsoConfig:
    """Returns the enterprise sign-in settings in effect.

    Returns:
        SsoConfig: Saved settings, or the ones from the environment.
    """
    saved = _load_section(SSO_SECTION)
    if saved is not None:
        return SsoConfig(
            enabled=bool(saved.get("enabled")),
            issuer_url=str(saved.get("issuer_url") or ""),
            client_id=str(saved.get("client_id") or ""),
            client_secret=_decrypt(saved.get("client_secret")),
            button_label=str(saved.get("button_label") or "Single sign-on"),
            allowed_domains=tuple(str(d).lower() for d in saved.get("allowed_domains") or []),
            source="app",
        )
    settings = get_settings()
    issuer, client = settings.oidc_issuer_url or "", settings.oidc_client_id or ""
    return SsoConfig(
        enabled=bool(issuer and client),
        issuer_url=issuer,
        client_id=client,
        client_secret=settings.oidc_client_secret.get_secret_value()
        if settings.oidc_client_secret
        else "",
    )


def smtp_config() -> SmtpConfig:
    """Returns the email server settings in effect.

    Returns:
        SmtpConfig: Saved settings, or the ones from the environment.
    """
    saved = _load_section(SMTP_SECTION)
    if saved is not None:
        return SmtpConfig(
            enabled=bool(saved.get("enabled")),
            host=str(saved.get("host") or ""),
            port=int(saved.get("port") or 587),
            username=str(saved.get("username") or ""),
            password=_decrypt(saved.get("password")),
            from_address=str(saved.get("from_address") or ""),
            use_tls=bool(saved.get("use_tls", True)),
            source="app",
        )
    settings = get_settings()
    return SmtpConfig(
        enabled=bool(settings.smtp_host),
        host=settings.smtp_host or "",
        port=settings.smtp_port,
        username=settings.smtp_user or "",
        password=settings.smtp_password.get_secret_value() if settings.smtp_password else "",
        from_address=settings.smtp_from,
        use_tls=settings.smtp_use_tls,
    )


def export_config() -> ExportConfig:
    """Returns the trace export settings in effect.

    Returns:
        ExportConfig: Saved settings, else the ``OTEL_*`` environment variables. Always
        disabled on the SaaS.
    """
    settings = get_settings()
    # [Tenant Isolation] On the SaaS every company shares the instance: one export target
    # would receive every company's traces, so only the built-in observability exists there
    if settings.deployment_mode != "self_hosted":
        return ExportConfig()
    saved = _load_section(EXPORT_SECTION)
    if saved is not None:
        tool = saved.get("tool")
        return ExportConfig(
            enabled=bool(saved.get("enabled")),
            tool=tool if tool in ("langfuse", "phoenix", "otlp") else "otlp",
            endpoint=str(saved.get("endpoint") or ""),
            public_key=str(saved.get("public_key") or ""),
            secret_key=_decrypt(saved.get("secret_key")),
            api_key=_decrypt(saved.get("api_key")),
            raw_headers=_decrypt(saved.get("headers")),
            include_content=bool(saved.get("include_content")),
            source="app",
        )
    endpoint = settings.otel_exporter_otlp_endpoint or ""
    return ExportConfig(
        enabled=bool(endpoint),
        endpoint=endpoint,
        raw_headers=settings.otel_exporter_otlp_headers.get_secret_value()
        if settings.otel_exporter_otlp_headers
        else "",
        include_content=settings.otel_export_content,
    )


def save_section(
    key: str, values: dict[str, Any], secret_fields: tuple[str, ...], user_id: str
) -> None:
    """Saves a settings section; secrets are encrypted, and a masked secret keeps the old one.

    Args:
        key (str): Section name.
        values (dict[str, Any]): New values, secrets in plain text or masked.
        secret_fields (tuple[str, ...]): Names of the secret values.
        user_id (str): Administrator saving the section.
    """
    with SessionLocal() as db:
        row = db.get(InstanceSetting, key)
        previous = dict(row.value) if row is not None else {}
        stored = dict(values)
        for name in secret_fields:
            incoming = str(values.get(name) or "")
            old = previous.get(name)
            # [Masked Echo] The form sends back the masked value when the secret is unchanged
            if incoming and old and incoming == mask_api_key(_decrypt(old)):
                stored[name] = old
            else:
                stored[name] = encrypt_api_key(incoming) if incoming else ""
        if row is None:
            db.add(InstanceSetting(key=key, value=stored, updated_by=user_id))
        else:
            row.value = stored
            row.updated_by = user_id
        db.commit()


def masked(secret: str) -> str:
    """Masks a secret for display.

    Args:
        secret (str): Plain secret.

    Returns:
        str: Masked value, empty when there is no secret.
    """
    return (mask_api_key(secret) or "") if secret else ""
