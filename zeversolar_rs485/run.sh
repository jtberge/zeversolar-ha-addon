#!/usr/bin/with-contenv bashio
# shellcheck shell=bash
set -euo pipefail

# Read MQTT service credentials from Supervisor when manual host is not set
MQTT_HOST="$(bashio::config 'mqtt_host')"
if [ -z "${MQTT_HOST}" ] || [ "${MQTT_HOST}" = "null" ]; then
    if bashio::services.available "mqtt"; then
        MQTT_SERVICE_HOST="$(bashio::services mqtt 'host')"
        MQTT_SERVICE_PORT="$(bashio::services mqtt 'port')"
        MQTT_SERVICE_USER="$(bashio::services mqtt 'username')"
        MQTT_SERVICE_PASSWORD="$(bashio::services mqtt 'password')"
        export MQTT_SERVICE_HOST MQTT_SERVICE_PORT MQTT_SERVICE_USER MQTT_SERVICE_PASSWORD
        bashio::log.info "Using MQTT broker from Home Assistant Supervisor (${MQTT_SERVICE_HOST}:${MQTT_SERVICE_PORT})"
    else
        bashio::log.error "No manual mqtt_host configured and no MQTT service available from Supervisor."
        exit 1
    fi
fi

# Pass container local timezone (if provided by Supervisor)
if [ -n "${TZ:-}" ]; then
    export TZ
fi

exec python3 -m app --options /data/options.json --state /data/state.json
