FROM ghcr.io/lavalink-devs/lavalink:4-alpine

WORKDIR /opt/Lavalink

COPY application.yml /opt/Lavalink/application.yml

EXPOSE 2333

# Support cloud platforms (Render/Railway) that inject $PORT
ENV SERVER_PORT=2333

CMD ["java", "-Xmx384m", "-XX:+UseSerialGC", "-jar", "Lavalink.jar"]
