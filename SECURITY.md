# Seguridad

Este proyecto (RADARG) publica datos públicos del INDEC, el BCRA y otros organismos nacionales. No guarda datos personales, no tiene cuentas de usuario ni servidor propio. Igual se diseñó siguiendo el [OWASP Top 10 (2021)](https://owasp.org/Top10/) y el [OWASP API Security Top 10 (2023)](https://owasp.org/API-Security/editions/2023/en/0x11-t10/), porque la superficie que existe (el token de la API, el pipeline y el sitio) merece el mismo cuidado.

## Reportar una vulnerabilidad

Si encontrás un problema de seguridad, **no abras un issue público**. Usá *Security → Report a vulnerability* en este repositorio (reporte privado de GitHub). Respondo dentro de 7 días.

## Arquitectura en una línea

GitHub Actions baja los datos con el token (secreto del repo) y, sin token, las series de datos.gob.ar → los guarda en Parquet y en una base DuckDB de solo lectura → GitHub Pages sirve un sitio estático. **El navegador nunca ve el token ni habla con la API del INDEC.**

## Cómo se aplica OWASP Top 10 (2021)

| Riesgo | Cómo se mitiga acá |
|---|---|
| **A01 Control de acceso** | No hay áreas privadas ni datos de usuarios: todo lo publicado es público por diseño. Los workflows solo corren por horario o a mano (`workflow_dispatch`, que solo pueden disparar quienes tienen permisos de escritura); ninguno se ejecuta con `pull_request` de terceros, así que un fork no puede leer el secreto. Cada workflow pide el mínimo de permisos de `GITHUB_TOKEN`. |
| **A02 Fallas criptográficas / secretos** | El token JWT del INDEC vive solo en *Actions secrets* y en un `.env` local excluido por `.gitignore`. Nunca se imprime (el script lee su fecha de vencimiento sin mostrarlo) y GitHub lo enmascara en los logs. Secret scanning y push protection activados en el repositorio. HTTPS obligatorio (GitHub Pages). |
| **A03 Inyección (SQL, HTML, CSV)** | **SQL:** el explorador usa sentencias preparadas: todo valor elegido por el usuario va como parámetro `?`, nunca concatenado. Tablas y columnas salen de una lista blanca (`explorador.json`) y además se validan con `^[a-z][a-z0-9_]{0,62}$`. **HTML/XSS:** el texto que viene de los datos se inserta con `textContent` o se escapa con `esc()`. **CSV:** las celdas que empiezan con `= + - @` tab o CR se neutralizan con `'` (inyección de fórmulas). **Shell:** los inputs de los workflows llegan por variable de entorno, no interpolados. |
| **A04 Diseño inseguro** | Sin backend: no hay servidor, base de datos remota ni API propia que atacar. La base del explorador se abre en **solo lectura**; después se desactivan la carga de extensiones y el acceso a archivos externos (`enable_external_access = false`) y se bloquea la configuración (`lock_configuration = true`). Aun con una inyección, no se podría leer otra cosa ni cambiar esos ajustes. |
| **A05 Configuración insegura** | Content-Security-Policy estricta (`default-src 'none'`, scripts, estilos, conexiones y workers solo del propio sitio, sin `unsafe-inline` ni `unsafe-eval`; solo `wasm-unsafe-eval` para el motor WebAssembly), `base-uri 'none'`, `form-action 'none'`, `object-src 'none'` y `Referrer-Policy: no-referrer`. Sin estilos ni scripts en línea. |
| **A06 Componentes vulnerables** | Versiones fijadas: `pyindec==0.1.0`, `@duckdb/duckdb-wasm@1.32.0` (estable, no *dev*) y `esbuild` exacto, con `package-lock.json`. El build corre `npm audit` y falla ante vulnerabilidades altas. Dependabot abre PRs semanales para acciones, pip y npm. |
| **A07 Autenticación** | El sitio no tiene login. El único secreto (token del INDEC) se rota desde el perfil de la API; generar uno nuevo revoca el anterior. La corrida falla y avisa por mail 15 días antes de que venza. |
| **A08 Integridad de software y datos** | El motor del explorador (DuckDB-WASM) se **sirve desde el propio sitio**, construido en el pipeline con dependencias fijadas e `npm ci --ignore-scripts` (sin scripts de instalación de terceros). El build registra el SHA-256 de cada binario publicado. El navegador no descarga código de CDNs ni extensiones de terceros. |
| **A09 Registro y monitoreo** | Cada corrida deja un resumen (servicios OK, filas, último período) y un `estado.json`. Si falla un servicio o el token está por vencer, la corrida falla y GitHub envía un mail. |
| **A10 SSRF** | No aplica: no hay servidor que haga pedidos a URLs elegidas por el usuario. El motor del navegador solo lee `datos/explorador.duckdb`, registrado por el código. |

## OWASP API Security Top 10 (2023)

El proyecto **consume** una API (la del INDEC) y **expone** archivos estáticos.

| Riesgo | Cómo se mitiga |
|---|---|
| **API1 / API3 / API5 Autorización (objetos, propiedades, funciones)** | No hay API propia ni objetos por usuario: todo lo expuesto es público. |
| **API2 Autenticación rota** | El token se usa solo del lado del servidor (Actions), con esquema Bearer sobre HTTPS contra `https://api.indec.gob.ar/v1`. |
| **API4 Consumo de recursos sin límite** | Hacia el INDEC: ingesta incremental (solo desde el año anterior), una corrida por día hábil, reintentos con espera ante 429. En el explorador: tabla de a 100 filas, descarga máxima de 200.000 filas, una consulta a la vez. |
| **API6 Acceso irrestricto a flujos sensibles** | No hay flujos sensibles (sin compras, cuentas ni formularios). |
| **API7 SSRF** | Ver A10. |
| **API8 Configuración insegura** | Ver A05. |
| **API9 Inventario** | Los 19 servicios del INDEC están listados en `ingesta/ingestar.py` las series de datos.gob.ar en `ingesta/series.json` (lista blanca de IDs) y las planillas del INDEC en `ingesta/planillas.py` (lista fija de archivos); todo figura en la sección *Datos* del sitio con su estado. |
| **API10 Consumo inseguro de APIs** | Lo que devuelven la API del INDEC y la de datos.gob.ar se trata como no confiable: se valida (filas > 0, tipos), se guarda como datos y se escapa al mostrarlo. Si un servicio falla, se conserva la versión anterior. Las planillas Excel solo se bajan de `https://www.indec.gob.ar/ftp/cuadros/economia/`, con tope de 15 MB, verificación de la firma del archivo (xls/xlsx) y descarte de redirecciones fuera del dominio; se leen como datos, sin macros ni fórmulas. |

## Límites conocidos

- GitHub Pages no permite enviar cabeceras HTTP propias: la CSP va como `<meta>`, así que `frame-ancestors` (protección contra *clickjacking*) no se puede aplicar. El sitio no tiene acciones sensibles que se puedan secuestrar con un clic.
- El worker de DuckDB-WASM no hereda la CSP de la página. Por eso, además, se desactivan las extensiones y el acceso externo dentro del motor.
- `pyindec` es una librería de terceros que maneja el token mientras corre. Está fijada a una versión exacta (0.1.0); la 0.2 cambió su interfaz y no se adopta sin revisar el código.
- Los botones *Descargar CSV* y *Compartir* de cada gráfico trabajan solo en el navegador: el CSV se arma con los datos ya cargados (con neutralización de fórmulas) y el enlace es la dirección del propio sitio con el identificador del gráfico, validado contra una expresión fija antes de usarse.
- La calculadora de inflación acepta solo dígitos, puntos y comas; el resultado se escribe como texto, nunca como HTML.

## Animaciones

Las animaciones usan [anime.js](https://animejs.com) 5.1.0 (MIT), con versión fija, empaquetada con esbuild y servida desde el mismo sitio (`vendor/anim.js`): no se carga nada de un CDN y la política de contenido (`script-src 'self'`) no se relaja. El módulo no usa `eval` ni `new Function`. Si no carga, el sitio se ve igual sin animación, y con "reducir movimiento" activado en el sistema no se anima nada.

## Fuentes sumadas en diciembre de 2026

- **Presupuesto Abierto** (`ingesta/presupuesto.py`): un solo servidor permitido y nombres de archivo armados en el código (no sigue links); se descartan redirecciones fuera de ese servidor; tope de tamaño para la descarga y para el CSV descomprimido (contra "zip bombs"); se exige un ZIP con un único CSV, que se extrae con un nombre propio y no con el que trae el archivo; el contenido se lee como texto y solo se suman números.
- **BA Data** (`ingesta/otras.py`): dirección fija del archivo, sin consultar catálogos; mismo control de redirecciones y tope de tamaño.
- **Mapa** (`site/mapa.json`): es un archivo fijo del repositorio, generado una vez a partir de Georef. El sitio lo pide a su mismo origen; las provincias se dibujan con atributos SVG, sin estilos en línea, así que la política de contenido no cambia.
- Como en el resto de la ingesta, ninguna de estas fuentes corta la corrida: si una falla, se conservan los datos anteriores y el problema queda anotado para las alertas.
