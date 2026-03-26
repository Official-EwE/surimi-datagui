import logging
import os
from typing import Optional
import json
from flask_appbuilder.security.manager import AUTH_OAUTH, AUTH_DB
from superset.security import SupersetSecurityManager
import jwt as pyjwt

logger = logging.getLogger()
logger.info("Loading custom superset_config.py")
import pkgutil

logger.info(
    "Python modules accessible to Superset:\n%s",
    ", ".join(sorted(m.name for m in pkgutil.iter_modules())),
)


# Superset specific config
ROW_LIMIT = 5000
SECRET_KEY = os.getenv("SUPERSET_SECRET_KEY", "dev-secret-key")

# Flask App Builder configuration
# Your App secret key will be used for securely signing the session cookie
# and encrypting sensitive information on the database
# Make sure you are changing this key for your deployment with a strong key.
# You can generate a strong key using `openssl rand -base64 42`
SECRET_KEY = SECRET_KEY

# The SQLAlchemy connection string to your database backend
# This connection string will be used by SQLAlchemy to connect to your database
SQLALCHEMY_DATABASE_URI = os.getenv(
    "SQLALCHEMY_DATABASE_URI", "postgresql://postgres:postgres@postgres:5432/superset"
)

# Flask-WTF flag for CSRF
WTF_CSRF_ENABLED = True
# Add endpoints that need to be exempt from CSRF protection
WTF_CSRF_EXEMPT_LIST = []
# A CSRF token that expires in 1 year
WTF_CSRF_TIME_LIMIT = 60 * 60 * 24 * 365

# Session cookie settings — Lax is required for OAuth redirect flows.
# With Strict the browser drops the session cookie on the cross-site
# redirect from Keycloak back to Superset, causing "CSRF token is missing".
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = False  # False because we're on plain HTTP (dev)
SESSION_COOKIE_HTTPONLY = True

# Set this API key to enable Mapbox visualizations
MAPBOX_API_KEY = os.getenv("MAPBOX_API_KEY", "")


def get_env_variable(var_name: str, default: Optional[str] = None) -> str:
    """Get the environment variable or raise exception."""
    try:
        return os.environ[var_name]
    except KeyError:
        if default is not None:
            return default
        else:
            error_msg = "The environment variable {} was missing, abort...".format(
                var_name
            )
            raise EnvironmentError(error_msg)


# Enable safe local overrides
# ENABLE_JAVASCRIPT_CONTROLS = True
FEATURE_FLAGS = {
    "ENABLE_JAVASCRIPT_CONTROLS": True,
    "ENABLE_TEMPLATE_PROCESSING": True,
    "ALERT_REPORTS": True,
}
# Optional: silence excessive warnings
SUPERSET_WEBSERVER_TIMEOUT = 300

# superset_config.py
#######################################################
#  Apache Superset 5.0 + Keycloak integration (OIDC)
#######################################################
# Set AUTH_MODE=keycloak to use Keycloak/OAuth; anything else → DB (username+password)
AUTH_MODE = os.environ.get("AUTH_PROVIDER", None).lower()

# ── Authentication ────────────────────────────────────────────────────────────
if AUTH_MODE == "keycloak":
    # authentication via Keycloak (or any generic OpenID Connect provider)
    AUTH_TYPE = AUTH_OAUTH
    OIDC_ID_TOKEN_COOKIE_SECURE = False
    OIDC_REQUIRE_VERIFIED_EMAIL = False
    OIDC_INTROSPECTION_AUTH_METHOD = "client_secret_post"

    # oauthenticator settings for generic OpenID Connect provider (e.g. Keycloak)
    OAUTH_CLIENT_ID = get_env_variable("OAUTH_CLIENT_ID")
    OAUTH_CLIENT_SECRET = get_env_variable("OAUTH_CLIENT_SECRET")
    OAUTH_SCOPE = get_env_variable("OAUTH_SCOPE", "openid email profile roles")
    OAUTH_BASE_URL = get_env_variable("OAUTH_BASE_URL")
    OAUTH_TOKEN_URL = get_env_variable("OAUTH_TOKEN_URL")
    OAUTH_AUTHORIZE_URL = get_env_variable("OAUTH_AUTHORIZE_URL")
    OAUTH_USERDATA_URL = get_env_variable("OAUTH_USERDATA_URL")
    OAUTH_JWKS_URL = get_env_variable("OAUTH_JWKS_URL")

    OAUTH_PROVIDERS = [
        {
            "name": "keycloak",
            "icon": "fa-key",
            "token_key": "access_token",  # Keycloak returns this in token response
            "remote_app": {
                "client_id": OAUTH_CLIENT_ID,  # your Keycloak client ID
                "client_secret": OAUTH_CLIENT_SECRET,
                "api_base_url": OAUTH_BASE_URL,
                "access_token_url": OAUTH_TOKEN_URL,
                "authorize_url": OAUTH_AUTHORIZE_URL,
                "jwks_uri": OAUTH_JWKS_URL,
                "client_kwargs": {"scope": f"{OAUTH_SCOPE}"},
                "request_token_url": None,
            },
        }
    ]
    logger.info("Configured OAUTH_PROVIDERS: %s", OAUTH_PROVIDERS)
    # User registration & role sync
    AUTH_USER_REGISTRATION = True
    AUTH_ROLES_SYNC_AT_LOGIN = True
    # Do NOT set AUTH_USER_REGISTRATION_ROLE — FAB adds it as a base role on every
    # login on top of the AUTH_ROLES_MAPPING result, which causes all Keycloak users
    # to always carry the Public role regardless of their actual mapped role.

    # Maps Keycloak realm role names → Superset role names.
    # superset_editor and superset_viewer are custom roles created by
    # running:  python scripts/bootstrap_superset_roles.py
    AUTH_ROLES_MAPPING = {
        "superset_admin": ["Admin"],
        "superset_editor": ["superset_editor"],  # custom: Alpha + sql_lab
        "superset_viewer": ["superset_viewer"],  # custom: Public minus Datasets menu
    }
    PUBLIC_ROLE_LIKE = "Public"  # Role for unauthenticated users

    class CustomSecurityManager(SupersetSecurityManager):
        """
        Decodes the OIDC id_token already present in the Authlib token response.
        This avoids the oauth_remoteapp attribute that no longer exists in
        FAB 4.5+ / Superset 6+, and avoids an extra network round-trip.
        All claims (roles, email, username) come from the id_token Keycloak signed.
        """

        def oauth_user_info(self, provider, response=None):
            if provider == "keycloak":
                id_token = (response or {}).get("id_token", "")
                claims = pyjwt.decode(
                    id_token,
                    # Signature was already verified by Authlib during token exchange
                    options={"verify_signature": False},
                    algorithms=["RS256"],
                )
                logger.info("Decoded JWT claims: %s", claims)
                return {
                    "username": claims.get("preferred_username", ""),
                    "email": claims.get("email", ""),
                    "first_name": claims.get("given_name", ""),
                    "last_name": claims.get("family_name", ""),
                    "role_keys": claims.get("roles", []),
                }
            return super().oauth_user_info(provider, response)

    CUSTOM_SECURITY_MANAGER = CustomSecurityManager
else:
    # Default: standard DB login (username + password via Superset UI)
    AUTH_TYPE = AUTH_DB
    AUTH_USER_REGISTRATION = False


## PROXY CONFIGURATION
# Respect X-Forwarded-* from your proxy
ENABLE_PROXY_FIX = True
PROXY_FIX_CONFIG = {"x_for": 1, "x_proto": 1, "x_host": 1, "x_port": 1, "x_prefix": 1}

# If you want to hard-force the base instead of relying on headers:
SERVER_NAME = "superset.surimi.konnecta.io"
PREFERRED_URL_SCHEME = "https"
