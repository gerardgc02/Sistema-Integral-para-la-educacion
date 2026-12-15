DOCUMENTACIÓN TÉCNICA
Instalación y despliegue del Sistema Integral para la Educación

Versión: 1.0
Sistema operativo: Ubuntu Server
Backend: Python + FastAPI + SQLite
Frontend: HTML + CSS + JavaScript
Servidor ASGI: Uvicorn
Servidor web: Nginx
Administrador de servicios: systemd

1. Introducción

El presente documento describe el procedimiento técnico para instalar, configurar y desplegar el Sistema Integral para la Educación en una máquina virtual con Ubuntu Server.

La solución utiliza una arquitectura cliente-servidor compuesta por:

Frontend desarrollado con HTML, CSS y JavaScript.
Backend desarrollado en Python utilizando FastAPI.
Servidor ASGI Uvicorn.
Servidor web y proxy inverso Nginx.
Administración de procesos mediante systemd.
Base de datos SQLite.
Control de acceso basado en roles (RBAC).

El objetivo es mantener la aplicación disponible permanentemente, independientemente de que el administrador cierre su sesión SSH o reinicie la máquina virtual.

2. Arquitectura del proyecto

La estructura general del repositorio es:

```text
Sistema-Integral-para-la-educacion/
│
├── backend/
│   ├── .venv/
│   ├── database.db
│   ├── init_db.py
│   ├── main.py
│   ├── schema.sql
│   └── seed.sql
│
├── frontend/
│   ├── css/
│   │   └── styles.css
│   ├── js/
│   │   ├── api.js
│   │   ├── auth.js
│   │   ├── config.js
│   │   ├── dashboard.js
│   │   ├── grades.js
│   │   ├── login.js
│   │   ├── manage_grades.js
│   │   ├── manage_schedules.js
│   │   ├── manage_subjects.js
│   │   ├── manage_users.js
│   │   ├── schedule.js
│   │   ├── student_info.js
│   │   ├── subjects.js
│   │   └── ui.js
│   ├── login.html
│   ├── dashboard.html
│   ├── grades.html
│   ├── manage_grades.html
│   ├── manage_schedules.html
│   ├── manage_subjects.html
│   ├── manage_users.html
│   ├── portal.html
│   ├── schedule.html
│   ├── student_info.html
│   ├── subjects.html
│   └── work_in_progress.html
│
├── readme.md
└── tests/
```
3. Requisitos del servidor

Para realizar la instalación se requiere:

- Máquina virtual con Ubuntu Server.
- Acceso administrativo mediante SSH.
- Python 3.
- pip.
- Módulo venv para crear entornos virtuales.
- Git, para descargar el repositorio si corresponde.
- Nano, para editar archivos de configuración.
- Nginx.
- Conectividad a Internet durante la instalación.

Se recomienda utilizar una cuenta de usuario sin privilegios administrativos permanentes para ejecutar la aplicación.

En esta instalación se utiliza:

```text
Usuario: development

Directorio del proyecto:
/home/development/Sistema-Integral-para-la-educacion

Directorio del backend:
/home/development/Sistema-Integral-para-la-educacion/backend

Directorio del frontend:
/home/development/Sistema-Integral-para-la-educacion/frontend
```
4. Preparación inicial de Ubuntu Server
4.1. Actualizar los repositorios y paquetes

Ejecutar:
```bash
sudo apt update
sudo apt upgrade -y
```
4.2. Instalar las herramientas necesarias

Ubuntu Server puede instalarse sin algunas herramientas de administración y edición de archivos. Por ello, se deben instalar explícitamente.
```bash
sudo apt install -y nano git python3 python3-pip python3-venv nginx curl sqlite3
```

Descripción de los paquetes:

|Paquete|	Función|
|-------|----------|
|nano	|Editor de archivos desde terminal.|
|git	|Administración y descarga del repositorio.|
|python3	|Intérprete de Python.|
|python3-pip	|Administrador de paquetes Python.|
python3-venv	|Creación de entornos virtuales.|
|nginx	|Servidor web y proxy inverso.|
|curl	|Pruebas de conectividad HTTP.|
|sqlite3	|Administración y consulta de SQLite.|

Comprobar la instalación:
```bash
python3 --version
pip3 --version
nano --version
nginx -v
```
5. Descarga y ubicación del proyecto

El proyecto debe encontrarse en:

```text
/home/development/Sistema-Integral-para-la-educacion
```

Si se utiliza Git, acceder al directorio donde se almacenará el repositorio y ejecutar:

```bash
git clone URL_DEL_REPOSITORIO
```

Si el proyecto ya se encuentra instalado, simplemente acceder a su directorio:
```bash
cd /home/development/Sistema-Integral-para-la-educacion
```
6. Instalación y configuración del backend

El backend está desarrollado en Python y utiliza FastAPI para proporcionar una API RESTful con SQLite.

6.1. Dependencias del proyecto

De acuerdo con los módulos importados en main.py, se identifican las siguientes dependencias externas:

|Librería|	Descripción|
|--------|-------------|
|fastapi	|Framework para desarrollar la API REST.|
|uvicorn	|Servidor ASGI para ejecutar FastAPI.|
|bcrypt	|Hash y verificación segura de contraseñas.|
|pydantic	|Validación y estructuración de datos.|

Los siguientes módulos pertenecen a la biblioteca estándar de Python y no requieren instalación adicional:

- hmac
- json
- logging
- sqlite3
- contextlib
- pathlib
- typing

6.2. Crear el entorno virtual de Python

Es importante utilizar un entorno virtual (venv) para mantener aisladas las dependencias del proyecto y evitar conflictos con los paquetes administrados por Ubuntu.

Acceder al directorio del backend:
```bash
cd /home/development/Sistema-Integral-para-la-educacion/backend
```

Crear el entorno virtual:
```bash
python3 -m venv .venv
```

La estructura resultante será:

```text
backend/
├── .venv/
├── database.db
├── init_db.py
├── main.py
├── schema.sql
└── seed.sql
```
6.3. Activar el entorno virtual

Ejecutar:
```bash
source .venv/bin/activate
```

Cuando el entorno esté activo, la terminal mostrará un indicador similar a:

```text
(.venv) development@development:~/Sistema-Integral-para-la-educacion/backend$
```

Comprobar que Python utiliza el entorno virtual:
```bash
which python
```

Resultado esperado:

```text
/home/development/Sistema-Integral-para-la-educacion/backend/.venv/bin/python
```
6.4. Actualizar pip

Con el entorno virtual activado:
```bash
python -m pip install --upgrade pip
```
6.5. Instalar las librerías de Python

Ejecutar:
```bash
python -m pip install fastapi uvicorn bcrypt pydantic python-multipart
```

Comprobar las dependencias instaladas:
```bash
python -m pip list
```

También se puede comprobar que las librerías puedan importarse correctamente:
```bash
python -c "import fastapi, uvicorn, bcrypt, pydantic; print('Dependencias instaladas correctamente')"
```

Importante: todas las instalaciones mediante pip deben realizarse con el entorno virtual activado. No se recomienda instalar estas dependencias directamente en el Python del sistema operativo.

6.6. Registrar las dependencias del proyecto

Para facilitar futuras instalaciones y permitir reproducir el entorno, se recomienda generar un archivo requirements.txt.

Ejecutar:
```bash
python -m pip freeze > requirements.txt
```

Este archivo contendrá las versiones exactas de las dependencias instaladas.

En futuras instalaciones será suficiente ejecutar:
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

El archivo requirements.txt debe mantenerse actualizado y versionado junto con el código del proyecto.

6.7. Inicialización de la base de datos

El proyecto utiliza SQLite y dispone de los siguientes archivos:

```text
database.db
init_db.py
schema.sql
seed.sql
```

Antes de inicializar la base de datos, revisar init_db.py para identificar el procedimiento de creación de tablas y carga de información inicial.

Ejecutar el procedimiento correspondiente:
```bash
python init_db.py --reset
```

Este comando debe ejecutarse únicamente cuando corresponda inicializar una base de datos nueva.

Advertencia: no ejecutar repetidamente el proceso de inicialización en una instalación que ya contiene información sin verificar previamente si elimina, reemplaza o modifica registros existentes.

6.8. Prueba manual del backend

Con el entorno virtual activado:
```bash
uvicorn main:app --host 127.0.0.1 --port 8000
```

Comprobar que el backend responde:
```bash
curl http://localhost:8000
```

Si la documentación interactiva está habilitada:

```text
http://IP_PUBLICA:8000/docs
```

Una vez realizada la prueba, detener el proceso con Ctrl + C.

7. Configuración del backend como servicio systemd

Para mantener el backend funcionando sin depender de una sesión SSH, se utiliza systemd.

7.1. Crear el archivo del servicio
```bash
sudo nano /etc/systemd/system/educacion.service
```

Agregar:
```text
ini
[Unit]
Description=Sistema Integral para la Educacion - FastAPI
After=network.target

[Service]
User=development
Group=development

WorkingDirectory=/home/development/Sistema-Integral-para-la-educacion/backend

ExecStart=/home/development/Sistema-Integral-para-la-educacion/backend/.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000

Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```
7.2. Registrar el servicio
```bash
sudo systemctl daemon-reload
```
7.3. Habilitar el inicio automático
```bash
sudo systemctl enable educacion
```
7.4. Iniciar el backend
```bash
sudo systemctl start educacion
```
7.5. Comprobar el funcionamiento
```bash
sudo systemctl status educacion
```

El estado esperado es:

```text
Active: active (running)
```
7.6. Administración del servicio

Iniciar:
```bash
sudo systemctl start educacion
```

Detener:
```bash
sudo systemctl stop educacion
```

Reiniciar:
```bash
sudo systemctl restart educacion
```

Consultar estado:
```bash
sudo systemctl status educacion
```

Consultar registros:
```bash
sudo journalctl -u educacion -f
```
8. Instalación y configuración de Nginx

Nginx funciona como servidor web para el frontend y como proxy inverso para el backend.

8.1. Instalar Nginx

Si no se instaló durante la preparación inicial:
```bash
sudo apt install nginx -y
```
8.2. Habilitar el servicio

```bash
sudo systemctl enable nginx
sudo systemctl start nginx
```
8.3. Crear la configuración del sitio
```bash
sudo nano /etc/nginx/sites-available/educacion
```

Agregar:
```
nginx
server {
    listen 80;
    server_name agora-cloud.net;

    client_max_body_size 550M;
    client_body_timeout 10m;

    root /home/development/Sistema-Integral-para-la-educacion/frontend;
    index login.html;

    location / {
        try_files $uri $uri/ =404;
    }

    location /api/ {
        proxy_pass http://127.0.0.1:8000/api/;
        proxy_read_timeout 10m;

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

La configuración supone que el backend utiliza el prefijo /api/. Debe verificarse que coincida con las rutas reales de FastAPI.
El límite de la aplicación es 500 MiB (524,288,000 bytes) para los PDF de biblioteca y entregas de tareas; Nginx permite 550 MiB para incluir el encabezado multipart de la subida. Asegúrate de contar con al menos 1.5 GB libres por cada subida máxima concurrente para los archivos temporales de Nginx y FastAPI. Los PDF entregados por alumnos se guardan en `backend/uploads/tasks/`; inclúyelos en los respaldos.

8.4. Habilitar el sitio
```bash
sudo ln -s /etc/nginx/sites-available/educacion /etc/nginx/sites-enabled/
```

Deshabilitar la configuración predeterminada si existe:

```bash
sudo rm /etc/nginx/sites-enabled/default
```
8.5. Validar la configuración
```bash
sudo nginx -t
```

Resultado esperado:

```
nginx: configuration file /etc/nginx/nginx.conf syntax is ok
nginx: configuration file /etc/nginx/nginx.conf test is successful
```
8.6. Recargar Nginx
```bash
sudo systemctl reload nginx
```
9. Configuración de permisos del frontend

Nginx normalmente ejecuta sus procesos utilizando el usuario www-data.

Este usuario necesita permisos de acceso a los directorios y lectura de los archivos del frontend.

La ruta utilizada es:

```text
/home/development/Sistema-Integral-para-la-educacion/frontend
```

Comprobar los permisos:

```bash
namei -l /home/development/Sistema-Integral-para-la-educacion/frontend/login.html
```

En la instalación inicial, el directorio personal de development tiene permisos restrictivos.

Una corrección mínima para permitir el acceso de Nginx es:

```bash
sudo chmod o+x /home/development
```

Esto permite atravesar el directorio sin conceder permisos de listado.

Comprobar el acceso:

```bash
sudo -u www-data test -r /home/development/Sistema-Integral-para-la-educacion/frontend/login.html && echo "Acceso correcto" || echo "Sin acceso"
```

Para una instalación de producción se recomienda trasladar el frontend a /var/www/educacion, de manera que los archivos públicos estén separados del directorio personal del usuario.

10. Comunicación entre frontend y backend

El frontend debe comunicarse con FastAPI mediante Nginx.

Se recomienda utilizar una dirección relativa para las solicitudes HTTP:

```javascript
const API_URL = "/api";
```

Esta configuración evita depender de direcciones IP fijas y permite utilizar el mismo dominio para frontend y backend.

Los archivos que deben revisarse son:

```text
frontend/js/config.js
frontend/js/api.js
```

Se debe comprobar que las rutas utilizadas por JavaScript coincidan con los endpoints registrados en FastAPI.

11. Configuración del firewall

Comprobar el estado de UFW:

```bash
sudo ufw status
```

Permitir SSH:

```bash
sudo ufw allow OpenSSH
```

Permitir HTTP:

```bash
sudo ufw allow 80/tcp
```

Permitir HTTPS:

```bash
sudo ufw allow 443/tcp
```

Si se requiere activar UFW:

```bash
sudo ufw enable
```

Antes de activarlo, verificar que SSH esté permitido para evitar perder el acceso remoto.

No es necesario exponer públicamente el puerto 8000 cuando FastAPI escucha únicamente en 127.0.0.1.

También deben revisarse las reglas de seguridad de red del proveedor de la máquina virtual.

12. Pruebas de funcionamiento
12.1. Comprobar Nginx
```bash
sudo systemctl status nginx
```
12.2. Comprobar FastAPI
```bash
sudo systemctl status educacion
```
12.3. Probar la página principal
```bash
curl -I http://localhost
```
12.4. Probar el inicio de sesión
```bash
curl -I http://localhost/login.html
```

Se espera una respuesta HTTP 200 OK.

12.5. Probar el backend
```bash
curl http://localhost:8000
```

La respuesta dependerá de la ruta raíz definida en FastAPI.

12.6. Probar el proxy inverso
```bash
curl http://localhost/api/
```

La ruta debe sustituirse por un endpoint existente en la API.

12.7. Acceder desde el navegador

Abrir:

```text
http://IP_PUBLICA_DE_LA_VM
```

Se debe visualizar la pantalla de inicio de sesión.

13. Solución de problemas
13.1. Error 404 Not Found

Verificar que exista el archivo:

```bash
ls -la /home/development/Sistema-Integral-para-la-educacion/frontend/
```

Revisar la configuración:

```bash
sudo cat /etc/nginx/sites-available/educacion
```

Comprobar los permisos:

```bash
namei -l /home/development/Sistema-Integral-para-la-educacion/frontend/login.html
```
13.2. Error 403 Forbidden

Verificar los permisos de acceso:

```bash
sudo -u www-data test -r /home/development/Sistema-Integral-para-la-educacion/frontend/login.html
```
13.3. Error 502 Bad Gateway

Comprobar el estado del backend:

```bash
sudo systemctl status educacion
```

Consultar los registros:

```bash
sudo journalctl -u educacion -n 100 --no-pager
```

Comprobar el puerto:

```bash
sudo ss -lntp | grep 8000
```
13.4. Conflicto de server_name

Buscar configuraciones duplicadas:

```bash
grep -R "server_name _;" /etc/nginx/sites-enabled/
```

Validar nuevamente:

```bash
sudo nginx -t
```
13.5. Consultar errores de Nginx
```bash
sudo tail -n 100 /var/log/nginx/error.log
```

Consultar accesos:

```bash
sudo tail -n 100 /var/log/nginx/access.log
```
14. Seguridad y recomendaciones para producción

Antes de publicar definitivamente el sistema, se recomienda:

Configurar HTTPS mediante un certificado TLS válido.
Mantener actualizado Ubuntu.
No exponer directamente el puerto 8000.
Proteger las credenciales y secretos de la aplicación.
Configurar copias de seguridad periódicas de SQLite.
Verificar los mecanismos de autenticación y autorización RBAC.
Almacenar las contraseñas utilizando hash seguro.
Configurar permisos restrictivos sobre el backend y la base de datos.
Evitar exponer archivos internos mediante Nginx.
Configurar políticas de respaldo y recuperación.
Revisar CORS y las cabeceras de seguridad.
Configurar registros y supervisión del servidor.

Para habilitar HTTPS se puede utilizar Certbot con Let's Encrypt una vez que el dominio esté apuntando a la IP pública de la máquina virtual.

15. Mantenimiento del sistema

|Operación	|Comando|
|-----------|-------|
|Iniciar backend	|sudo systemctl start educacion|
|Detener backend	|sudo systemctl stop educacion|
|Reiniciar backend	|sudo systemctl restart educacion|
|Estado backend	|sudo systemctl status educacion|
|Reiniciar Nginx	|sudo systemctl restart nginx|
|Recargar Nginx	|sudo systemctl reload nginx|
|Validar Nginx	|sudo nginx -t|
|Ver registros backend	|sudo journalctl -u educacion -f|
|Ver errores Nginx	|sudo tail -f /var/log/nginx/error.log|
16. Lista de verificación de instalación

- Ubuntu actualizado.
- Nano instalado.
- Python 3 instalado.
- pip instalado.
- Módulo venv instalado.
- Entorno virtual creado.
- Entorno virtual activado.
- Dependencias Python instaladas.
- Archivo requirements.txt generado.
- Base de datos inicializada y verificada.
- Backend ejecutándose correctamente.
- Servicio systemd habilitado.
- Nginx instalado y habilitado.
- Configuración de Nginx validada.
- Permisos del frontend configurados.
- Frontend accesible desde el navegador.
- Comunicación entre frontend y backend verificada.
- Firewall configurado.
- HTTPS configurado.
- Copias de seguridad configuradas.

17. Conclusión

La arquitectura implementada permite ejecutar el Sistema Integral para la Educación de manera independiente de las sesiones SSH, utilizando servicios administrados por Ubuntu.

Nginx funciona como servidor web y proxy inverso, mientras que Uvicorn ejecuta la aplicación FastAPI mediante systemd.

El uso de un entorno virtual de Python garantiza el aislamiento de las dependencias y facilita la instalación, actualización y mantenimiento del backend.

El archivo requirements.txt permite reproducir las dependencias necesarias en futuras instalaciones.

Esta documentación constituye la guía de referencia para instalar y administrar el sistema en nuevas máquinas virtuales.

Nota: antes de considerar completada la puesta en producción, deben verificarse las rutas reales de la API, la configuración de autenticación, los permisos de SQLite, HTTPS y las políticas de respaldo.