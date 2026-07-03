# Devcontainer

This devcontainer installs Home Assistant Core `2025.12.5` and mounts this repository's `custom_components` directory into a local Home Assistant config directory.

## Start Home Assistant

```bash
python -m homeassistant -c .devcontainer/hass-config --debug
```

Open http://localhost:8123 and add the `LG ThinQ Connect` integration from Settings > Devices & services.

## Run tests

```bash
pytest tests
```

## Plain Docker CLI

Build the image:

```bash
docker build -f .devcontainer/Dockerfile -t lg-thinq-ha-dev .
```

Run Home Assistant:

```bash
docker run --rm -it \
  -p 8123:8123 \
  -v "$PWD":/workspaces/lg_thinq_api \
  -w /workspaces/lg_thinq_api \
  lg-thinq-ha-dev \
  sh -c 'sh .devcontainer/post-create.sh && python -m homeassistant -c .devcontainer/hass-config --debug'
```

Use `sh .devcontainer/post-create.sh` rather than executing the script directly so it works even when the mounted workspace does not allow script execution.

## Notes

- The HA config lives in `.devcontainer/hass-config`.
- `post-create.sh` creates `.devcontainer/hass-config/custom_components` as a symlink to this repo's `custom_components`.
- Runtime files such as `.storage`, logs, and databases are ignored by `.gitignore`.
