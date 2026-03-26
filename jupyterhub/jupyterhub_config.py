import hashlib
import hmac
import os
import subprocess
from typing import Optional

c = get_config()

from oauthenticator.azuread import AzureAdOAuthenticator
from oauthenticator.github import GitHubOAuthenticator
from oauthenticator.google import GoogleOAuthenticator
from oauthenticator.generic import GenericOAuthenticator


def _csv_env(name):
    raw = os.environ.get(name, "")
    if not raw:
        return set()
    return {item.strip() for item in raw.split(",") if item.strip()}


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


auth_provider = os.environ.get("AUTH_PROVIDER", "github").strip().lower()

if auth_provider == "google":
    c.JupyterHub.authenticator_class = GoogleOAuthenticator
elif auth_provider in {"azuread", "azure", "aad"}:
    c.JupyterHub.authenticator_class = AzureAdOAuthenticator
elif auth_provider == "keycloak":
    import jwt as pyjwt

    class KeycloakAuthenticator(GenericOAuthenticator):
        """
        Decodes the access token JWT directly instead of calling the
        userinfo endpoint. This sidesteps the HTTP 401 caused by Keycloak
        25.x dropping the 'openid' scope from defaultClientScopes on import.
        Group memberships come from the 'groups' claim added by the
        oidc-group-membership-mapper on the jupyterhub Keycloak client.
        """

        async def token_to_user(self, token_info):
            access_token = token_info.get("access_token", "")
            claims = pyjwt.decode(
                access_token,
                # Signature already verified by Authlib during token exchange
                options={"verify_signature": False},
                algorithms=["RS256"],
            )
            self.log.info(
                "Keycloak JWT for '%s': groups=%s",
                claims.get("preferred_username", "?"),
                claims.get("groups", []),
            )
            return claims

        async def update_auth_model(self, auth_model):
            auth_model = await super().update_auth_model(auth_model)
            # Explicitly set admin from JWT groups — c.GenericOAuthenticator.admin_groups
            # does not reliably propagate to inline subclasses defined in the config file.
            auth_state = auth_model.get("auth_state") or {}
            oauth_user = auth_state.get("oauth_user") or {}
            groups = set(oauth_user.get("groups", []))
            admin_groups = set(
                os.environ.get("OAUTH_ADMIN_GROUPS", "jupyterhub_admins").split(",")
            )
            self.log.info(f"System's admin_groups= {admin_groups}")
            self.log.info(
                f"{auth_state=} - {oauth_user=} - {groups=} - {admin_groups=}"
            )
            if groups & admin_groups:
                auth_model["admin"] = True
            self.log.info(
                "Admin check for '%s': groups=%s, admin=%s",
                auth_model.get("name", "?"),
                groups,
                auth_model.get("admin", False),
            )
            return auth_model

    c.JupyterHub.authenticator_class = KeycloakAuthenticator
    c.GenericOAuthenticator.allow_all = True
    c.GenericOAuthenticator.userdata_params = {"state": "state"}
    c.GenericOAuthenticator.login_service = "Keycloak"
    c.GenericOAuthenticator.authorize_url = get_env_variable("OAUTH_AUTHORIZE_URL")
    c.GenericOAuthenticator.token_url = get_env_variable("OAUTH_TOKEN_URL")
    c.GenericOAuthenticator.username_key = get_env_variable(
        "OAUTH_USERNAME_KEY", "preferred_username"
    )
    c.GenericOAuthenticator.scope = os.getenv(
        "OAUTH_SCOPE", "openid profile email"
    ).split()

    # 'oauth_user' is the decoded JWT returned by token_to_user above;
    # 'groups' is injected by Keycloak's oidc-group-membership-mapper.
    c.GenericOAuthenticator.claim_groups_key = get_env_variable(
        "OAUTH_GROUPS_KEY", "groups"
    )

    # define allowed and admin groups for Keycloak users based on environment variables
    c.GenericOAuthenticator.allowed_groups = get_env_variable(
        "OAUTH_ALLOWED_GROUPS", "jupyterhub_users,jupyterhub_admins"
    ).split(",")
    c.GenericOAuthenticator.admin_groups = get_env_variable(
        "OAUTH_ADMIN_GROUPS", "jupyterhub_admins"
    ).split(",")
    c.GenericOAuthenticator.manage_groups = True

    # Allow plain HTTP connections to Keycloak inside Docker (no TLS)
    c.GenericOAuthenticator.tls_verify = False

elif auth_provider == "dummy":
    c.JupyterHub.authenticator_class = "dummy"
else:
    c.JupyterHub.authenticator_class = GitHubOAuthenticator

c.Authenticator.admin_users = _csv_env("JUPYTERHUB_ADMIN_USERS")
allowed_users = _csv_env("OAUTH_ALLOWED_USERS")
if allowed_users:
    c.Authenticator.allowed_users = allowed_users

oauth_client_id = get_env_variable("OAUTH_CLIENT_ID")
oauth_client_secret = get_env_variable("OAUTH_CLIENT_SECRET")
oauth_callback_url = get_env_variable("OAUTH_CALLBACK_URL")

c.OAuthenticator.client_id = oauth_client_id
c.OAuthenticator.client_secret = oauth_client_secret
c.OAuthenticator.oauth_callback_url = oauth_callback_url

allowed_orgs = _csv_env("OAUTH_ALLOWED_ORGS")
if allowed_orgs:
    c.GitHubOAuthenticator.allowed_organizations = allowed_orgs

allowed_domains = _csv_env("OAUTH_ALLOWED_DOMAINS")
if allowed_domains:
    c.GoogleOAuthenticator.hosted_domain = list(allowed_domains)

tenant_id = os.environ.get("OAUTH_TENANT_ID", "")
if tenant_id:
    c.AzureAdOAuthenticator.tenant_id = tenant_id

# If no allowlist is defined, allow any authenticated user.
if not (allowed_users or allowed_orgs or allowed_domains or tenant_id):
    c.Authenticator.allow_all = True

c.JupyterHub.db_url = "sqlite:////srv/jupyterhub/data/jupyterhub.sqlite"
c.JupyterHub.cookie_secret_file = "/srv/jupyterhub/data/jupyterhub_cookie_secret"
c.JupyterHub.hub_connect_ip = "jupyterhub"
c.JupyterHub.hub_ip = "0.0.0.0"

c.JupyterHub.spawner_class = "dockerspawner.DockerSpawner"
c.DockerSpawner.use_internal_ip = True
c.DockerSpawner.network_name = "surimi-network"
c.DockerSpawner.image = os.environ.get(
    "JUPYTERHUB_NOTEBOOK_IMAGE", "jupyter/datascience-notebook:latest"
)
c.DockerSpawner.remove = False

# Root the file browser at the home directory so users see both work/ and shared/.
notebook_dir = os.environ.get("DOCKER_NOTEBOOK_DIR") or "/home/jovyan/work"
c.DockerSpawner.notebook_dir = notebook_dir

# Personal workspace: bind-mount a per-user subdirectory on the host so notebooks
# are saved directly to the host filesystem (visible under users/ in the project).
# JUPYTERHUB_USER_VOLUMES_PATH must be an absolute host path, e.g. d:/jupyterhub
users_host_path = os.environ.get("JUPYTERHUB_USER_VOLUMES_PATH", None)
if users_host_path:
    # DockerSpawner expands {username} in the source path at spawn time.
    personal_mount = f"{users_host_path}/jupyterhub-{{username}}"
else:
    # Fallback: named Docker volume (data stays in Docker's internal storage).
    personal_mount = "jupyterhub-user-{username}"
volumes = {
    personal_mount: {"bind": notebook_dir, "mode": "rw"},
}

# Shared data: host directory bind-mounted read-only for all users.
# SHARED_DATA_HOST_PATH must be an absolute host path.
shared_host_path = os.environ.get("JUPYTERHUB_SHARED_NOTEBOOKS_PATH", None)
if shared_host_path:
    volumes[shared_host_path] = {"bind": f"{notebook_dir}/shared-ro", "mode": "ro"}

# Shared notebooks: host directory bind-mounted read-write for all users so
# they can exchange notebooks. SHARED_NOTEBOOKS_HOST_PATH must be an absolute host path.
shared_notebooks_host_path = os.environ.get("JUPYTERHUB_SHARED_RW_NOTEBOOKS_PATH", None)
if shared_notebooks_host_path:
    volumes[shared_notebooks_host_path] = {
        "bind": f"{notebook_dir}/surimi-shared",
        "mode": "rw",
    }

c.DockerSpawner.volumes = volumes
# set the initial default url
c.Spawner.default_url = "/lab"
c.Spawner.http_timeout = 60

c.DockerSpawner.extra_create_kwargs = {"user": "root"}
c.DockerSpawner.environment = {
    "MINIO_ENDPOINT": os.environ.get("MINIO_ENDPOINT", "minio:9000"),
    "MINIO_BUCKET": os.environ.get("MINIO_BUCKET", "data"),
    "MINIO_SECURE": os.environ.get("MINIO_SECURE", "false"),
    "MINIO_CREDENTIALS_FILE": os.environ.get(
        "MINIO_CREDENTIALS_FILE", "/home/jovyan/.secrets/minio.env"
    ),
    "TRINO_HOST": os.environ.get("TRINO_HOST", "trino"),
    "TRINO_PORT": os.environ.get("TRINO_PORT", "8080"),
    #  to be able to save files in work dir
    "CHOWN_HOME": "yes",
    #!!! we could have define the `notebook_dir` also here
    "CHOWN_EXTRA": "/home/jovyan/work",
    "CHOWN_HOME_OPTS": "",
    "NB_UID": 1000,
    "NB_GID": 1000,
}


def _minio_access_key(username):
    safe = "".join(ch for ch in username.lower() if ch.isalnum())
    if not safe:
        safe = "user"
    digest = hashlib.sha1(username.encode("utf-8")).hexdigest()[:6]
    return f"jh{safe[:10]}{digest}"[:20]


def _minio_secret_key(username, salt):
    digest = hmac.new(salt.encode("utf-8"), username.encode("utf-8"), hashlib.sha256)
    return digest.hexdigest()[:32]


def _run_mc(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True)


def _setup_minio(spawner, username):
    """Create the MinIO user, attach policy, and bind-mount the credentials file."""
    endpoint = os.environ.get("MINIO_ENDPOINT", "minio:9000").strip()
    if not endpoint.startswith("http"):
        endpoint = f"http://{endpoint}"
    root_user = os.environ.get("MINIO_ROOT_USER", "")
    root_password = os.environ.get("MINIO_ROOT_PASSWORD", "")
    if not root_user or not root_password:
        raise RuntimeError("MINIO_ROOT_USER/MINIO_ROOT_PASSWORD not set in JupyterHub.")

    alias = "hubminio"
    _run_mc("mc", "alias", "set", alias, endpoint, root_user, root_password)

    access_key = _minio_access_key(username)
    salt = os.environ.get("MINIO_USER_SECRET_SALT", root_password)
    secret_key = _minio_secret_key(username, salt)

    try:
        _run_mc("mc", "admin", "user", "add", alias, access_key, secret_key)
    except RuntimeError:
        try:
            _run_mc("mc", "admin", "user", "remove", alias, access_key)
        except RuntimeError as exc:
            spawner.log.warning("MinIO user remove failed for %s: %s", access_key, exc)
        _run_mc("mc", "admin", "user", "add", alias, access_key, secret_key)

    try:
        _run_mc(
            "mc",
            "admin",
            "policy",
            "attach",
            alias,
            "minio-processed-readonly",
            "--user",
            access_key,
        )
    except RuntimeError as exc:
        spawner.log.warning("Failed to attach policy for %s: %s", access_key, exc)

    # Write credentials to host, bind-mount into container at /home/jovyan/.secrets (ro).
    if users_host_path:
        secrets_host_dir = os.path.join(
            users_host_path, f"jupyterhub-{username}", ".secrets"
        )
    else:
        secrets_base = os.environ.get("HUB_SECRETS_PATH", "/srv/jupyterhub/secrets")
        secrets_host_dir = os.path.join(secrets_base, username)

    os.makedirs(secrets_host_dir, mode=0o700, exist_ok=True)
    try:
        os.chown(secrets_host_dir, 1000, 100)
    except OSError as e:
        spawner.log.warning("Could not chown .secrets dir: %s", e)

    creds_path = os.path.join(secrets_host_dir, "minio.env")
    fd = os.open(creds_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(f"MINIO_ACCESS_KEY={access_key}\n")
        f.write(f"MINIO_SECRET_KEY={secret_key}\n")
    try:
        os.chown(creds_path, 1000, 100)
    except OSError as e:
        spawner.log.warning("Could not chown minio.env: %s", e)

    spawner.volumes[secrets_host_dir] = {"bind": "/home/jovyan/.secrets", "mode": "ro"}
    spawner.environment.update(
        {
            "MINIO_ACCESS_KEY": access_key,
            "MINIO_SECRET_KEY": secret_key,
            "MINIO_CREDENTIALS_FILE": "/home/jovyan/.secrets/minio.env",
        }
    )


async def _pre_spawn_hook(spawner):
    spawner.log.info(
        "Docker env  %s: %s", spawner.user.name, c.DockerSpawner.environment
    )
    spawner.log.info(
        "Docker volumes  %s: %s", spawner.user.name, c.DockerSpawner.volumes
    )
    username = spawner.user.name
    _setup_minio(spawner, username)


c.Spawner.pre_spawn_hook = _pre_spawn_hook
