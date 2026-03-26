FROM jupyter/datascience-notebook:latest

USER root
COPY notebook-requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm -f /tmp/requirements.txt
USER ${NB_UID}
