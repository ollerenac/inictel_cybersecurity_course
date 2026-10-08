FROM ubuntu:22.04

RUN apt-get update \
 && apt-get install -y apache2 \
 && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /var/run/apache2

EXPOSE 80

CMD ["sh", "-c", ". /etc/apache2/envvars && exec apache2 -D FOREGROUND"]
