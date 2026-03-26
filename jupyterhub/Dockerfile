FROM jupyterhub/jupyterhub:4.1.5

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL https://dl.min.io/client/mc/release/linux-amd64/mc -o /usr/local/bin/mc \
    && chmod +x /usr/local/bin/mc

RUN pip install --no-cache-dir \
    dockerspawner==13.0.0 \
    oauthenticator==16.1.0 \
    pyjwt==2.8.0
