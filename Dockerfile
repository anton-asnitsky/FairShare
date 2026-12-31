FROM python:3.14.11-slim-trixie AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_ROOT_USER_ACTION=ignore
WORKDIR /app
COPY pyproject.toml constraints.txt ./

FROM base AS test
RUN pip install --no-cache-dir --group test -c constraints.txt
COPY fairshare ./fairshare
COPY experiment ./experiment
COPY tests ./tests
# The flows and the service are tested with the same alerts.
COPY flows/tests/u2/alert-samples.json ./flows/tests/u2/
# A test reads who gets the key of the experiment (BR15.10).
COPY compose.yaml compose.experiment.yaml ./
CMD ["pytest", "tests", "-m", "not nocodb"]

FROM base AS service
RUN pip install --no-cache-dir --group runtime -c constraints.txt \
  && useradd --uid 10001 --no-create-home fairshare \
  && mkdir /data /backups \
  && chown fairshare /data /backups
COPY fairshare ./fairshare
USER fairshare
# One worker only: one process is the one writer (BR11.9).
CMD ["python", "-m", "fairshare.api"]

# A program of its own. It has the invented building, and no way to the real tables (BR15.11).
FROM base AS experiment
RUN pip install --no-cache-dir --group runtime -c constraints.txt \
  && useradd --uid 10001 --no-create-home fairshare
COPY fairshare ./fairshare
COPY experiment ./experiment
USER fairshare
ENTRYPOINT ["python", "-m", "experiment"]
