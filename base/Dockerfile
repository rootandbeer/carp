FROM jlesage/firefox:latest

COPY ./firefox /config
COPY ./entrypoint.sh /entrypoint-patch.sh

EXPOSE 5800

RUN chmod +x /entrypoint-patch.sh

ENTRYPOINT ["/entrypoint-patch.sh"]

# CMD ["firefox"]
