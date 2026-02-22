FROM jlesage/firefox:latest

# X11 keylogger (Python + python-xlib, Record extension)
# py3-xlib is in community repo (Alpine)
RUN grep -q 'community' /etc/apk/repositories || \
    echo "http://dl-cdn.alpinelinux.org/alpine/edge/community" >> /etc/apk/repositories
RUN apk add --no-cache python3 py3-xlib curl
COPY ./bitb-keylogger.py /usr/local/bin/bitb-keylogger.py
RUN chmod +x /usr/local/bin/bitb-keylogger.py
RUN mkdir -p /opt/bitb-keylogs

COPY ./entrypoint.sh /entrypoint-patch.sh

EXPOSE 5800

RUN chmod +x /entrypoint-patch.sh

ENTRYPOINT ["/entrypoint-patch.sh"]
