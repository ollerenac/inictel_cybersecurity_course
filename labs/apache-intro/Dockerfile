# Laboratorio base: Ubuntu 22.04 limpio. Apache NO viene instalado.
# El alumno lo instala dentro del contenedor con apt, siguiendo la guía.
FROM ubuntu:22.04

# Comodidad de la shell, ajena a la lección: autocompletado con Tab para apt, service, etc.
# La imagen base no trae el paquete y /etc/bash.bashrc lo deja desactivado.
RUN apt-get update \
 && apt-get install -y --no-install-recommends bash-completion \
 && echo '. /etc/bash_completion' >> /etc/bash.bashrc \
 && rm -rf /var/lib/apt/lists/*
# La última línea borra los índices de apt-get update (78 MB) para no engordar la imagen;
# el alumno vuelve a ejecutar apt update dentro del contenedor antes de instalar apache2.

# La salida a internet (para apt) la da Docker por defecto; no requiere configuración.
# EXPOSE solo documenta el puerto; se publica al ejecutar con -p 127.0.0.1:8080:80.
EXPOSE 80

# El contenedor arranca en una shell, no en un servidor.
CMD ["bash"]
