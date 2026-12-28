# Build instructions

Sources: the `code-generation-plan.md`, `unit-test-instructions.md` and `code-summary.md` of `u1-report-to-split` and `u2-signin-and-exceptions`.

## What is needed

| Tool | For what |
|---|---|
| Docker Desktop, running | The service, NocoDB and all Python tests |
| Node 24 | Building and testing the n8n flows, leak check |
| PowerShell 7 | Set up, start, load, back up, restore |

Python, pytest and ruff are inside the image. Versions are pinned in `constraints.txt`, `Dockerfile` and the Compose files.

## Build

Run each command from the project folder.

```bash
docker compose -f compose.test.yaml build fast full
```

```bash
node flows/build.mjs
```

The second command writes the finished flows to `flows/ready/`. There is no other build step.

## Check the build

```bash
docker compose -f compose.test.yaml run --rm fast ruff check fairshare tests
```

```bash
node flows/build.mjs --check
```

The second command fails if a finished flow differs from its source.

## Run it

Settings, addresses, the Google sign-in and the import into n8n are in `docs/running-fairshare.md`. The tests need none of them.

## Common problems

| Problem | Solution |
|---|---|
| Docker does not answer | Start Docker Desktop and wait until it is ready |
| "no space left on device" | Remove old build data with `docker builder prune`. It leaves volumes and data alone |
| NocoDB in the tests does not become healthy | Run `docker compose -f compose.test.yaml down` and start again. It holds no data |
| `--check` reports a difference | Run `node flows/build.mjs` and look at the change |
