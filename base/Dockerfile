FROM jlesage/firefox:v26.03.1

# Disable Firefox telemetry/data-sharing banner via enterprise policy
RUN mkdir -p /usr/lib/firefox/distribution && \
    printf '{"policies":{"DisableTelemetry":true,"DisableFirefoxStudies":true}}\n' \
        > /usr/lib/firefox/distribution/policies.json

# X11 keylogger (Python + python-xlib, Record extension)
# py3-xlib is in community repo (Alpine)
RUN grep -q 'community' /etc/apk/repositories || \
    echo "http://dl-cdn.alpinelinux.org/alpine/edge/community" >> /etc/apk/repositories
RUN apk add --no-cache python3 py3-xlib curl imagemagick
COPY ./carp-keylogger.py /usr/local/bin/carp-keylogger.py
COPY ./carp-cookie-extractor.py /usr/local/bin/carp-cookie-extractor.py
RUN chmod +x /usr/local/bin/carp-keylogger.py /usr/local/bin/carp-cookie-extractor.py
RUN mkdir -p /opt/carp-data

COPY ./entrypoint.sh /entrypoint-patch.sh
COPY ./carp-clipboard-stub.js /opt/carp-clipboard-stub.js

EXPOSE 5800

RUN chmod +x /entrypoint-patch.sh

ENTRYPOINT ["/entrypoint-patch.sh"]
