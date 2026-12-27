# RADARG

**La economía argentina en datos oficiales.** Un tablero con precios, ingresos y empleo, actividad, dólar y tasas, y cuentas públicas y externas, más una calculadora de inflación. Cada gráfico se puede bajar en CSV y compartir con su propio enlace.

El nombre junta *radar* y *ARG*: la portada muestra los indicadores como ecos en una pantalla de radar. Antes se llamó *Dashboard INDEC*, *Termómetro económico argentino* y *Pizarra*. Junta el [Catálogo API-INDEC](https://api.indec.gob.ar/) (en beta), la API de Estadísticas Monetarias del BCRA, la API de Series de Tiempo de datos.gob.ar (Ministerio de Economía, Secretaría de Trabajo y Secretaría de Seguridad Social) y las planillas que el INDEC publica con sus informes. Se actualiza cada día hábil, después de que el INDEC publica sus informes (16:00, hora argentina).

Fuentes de los datos: INDEC, BCRA, Ministerio de Economía (incluida la Secretaría de Hacienda), Secretaría de Trabajo, Secretaría de Seguridad Social y Gobierno de la Ciudad de Buenos Aires. (El repo conserva el nombre `indec-dashboard` para no romper los enlaces.)

**Sitio:** https://lautarorodriguezlopez.github.io/indec-dashboard/

## Usalo vos

Hay tres formas, de la más simple a la más completa:

1. **Mirar el sitio:** https://lautarorodriguezlopez.github.io/indec-dashboard/. Debajo de cada gráfico hay un botón para bajar sus datos en CSV y otro para compartirlo (el enlace abre directo en ese gráfico, por ejemplo `#precios/c-ipc`). En *Precios* está la calculadora de inflación. En la pestaña *Datos*, el explorador te deja filtrar y graficar cualquiera de los datasets y bajar el resultado en CSV, todo dentro de tu navegador.
2. **Bajar los datos:** los 19 servicios están en Parquet en el [release `datos`](https://github.com/lautarorodriguezlopez/indec-dashboard/releases/tag/datos) y en la sección *Datos* del sitio. Se abren con pandas, R, DuckDB o Power BI, sin token:

   ```python
   import pandas as pd
   url = "https://lautarorodriguezlopez.github.io/indec-dashboard/datos/ipc.parquet"
   ipc = pd.read_parquet(url)
   ```

3. **Tener tu propia copia:** hacé un fork, sacá tu token gratis en [api.indec.gob.ar](https://api.indec.gob.ar/), cargalo como secreto `INDEC_API_TOKEN` (*Settings → Secrets and variables → Actions*), activá *Settings → Pages → Source: GitHub Actions* y habilitá los workflows en la pestaña *Actions*. Después corré **Actualización diaria** a mano con *Pasada completa* tildado.

Los datos son del INDEC, que permite copiarlos, reutilizarlos y redistribuirlos siempre que se cite la fuente.

## Cómo funciona

1. **Ingesta** (`.github/workflows/ingesta-semanal.yml`, "Actualización diaria"): cada día hábil baja los 19 servicios con `ingesta/ingestar.py`, en modo incremental (pasada completa el primer lunes de cada mes). Guarda los datos en Parquet en el release `datos`. Hay tres pasadas por día (17:13, 19:43 y 8:13 de la mañana siguiente, hora argentina) porque GitHub no garantiza la hora de las tareas programadas y las fuentes a veces fallan por un rato; si no hay datos nuevos, una pasada tarda 2 o 3 minutos.
2. **Más indicadores:** en la misma corrida, `ingesta/planillas.py` lee 33 series de las planillas Excel que el INDEC publica junto a sus informes: consumo (supermercados, mayoristas y shoppings), uso de la capacidad instalada, turismo internacional, servicios públicos, permisos de edificación, ocupación hotelera, confianza empresarial, balanza de pagos y deuda externa. Y `ingesta/series_tiempo.py` baja de la [API de Series de Tiempo de datos.gob.ar](https://datos.gob.ar/series/api), sin token, las que no salen de esas planillas (construcción, PIB, Gini; empleo registrado del SIPA; RIPTE, salario mínimo y jubilación mínima; recaudación y resultado primario del Ministerio de Economía). La lista está en `ingesta/series.json`; las marcadas `"respaldo"` duplican series de las planillas, que en datos.gob.ar llegan con 1 a 3 meses de atraso, y solo se usan si una planilla no se puede leer. Cada serie se marca como atrasada si su último dato es más viejo de lo esperable.
3. **BCRA** (`ingesta/bcra.py`): en la misma corrida baja 16 variables de la [API pública de Estadísticas Monetarias v4 del BCRA](https://www.bcra.gob.ar/en/central-bank-api-catalog/), sin token ni costo: dólar mayorista y minorista, bandas cambiarias, reservas, tasas (BADLAR, TAMAR, plazo fijo, préstamos personales), base monetaria, depósitos, préstamos, M2, inflación esperada (REM), UVA e ICL. La lista está en `ingesta/bcra.json`. El sitio las muestra en la pestaña *Dólar y tasas* con datos semanales para que cargue rápido.
4. **Publicación** (`.github/workflows/publicar.yml`): `ingesta/sitio.py` arma los JSON del sitio y lo publica en GitHub Pages.
3b. **Gasto del Estado** (`ingesta/presupuesto.py`): baja de [Presupuesto Abierto](https://www.presupuestoabierto.gob.ar/sici/datos-abiertos) (Secretaría de Hacienda) el gasto y los ingresos de la Administración Nacional, mes a mes, que Hacienda actualiza a diario. El archivo original trae unas 420.000 filas por año; se guarda resumido por función, tipo de gasto, organismo y provincia. El año en curso se vuelve a bajar cada día; los años anteriores quedan guardados y la historia se completa hacia atrás de a un año por corrida (hasta 2017). El servidor de Hacienda corta las conexiones si se le pide mucho: por eso hay pausas entre descargas y no se actualiza más de una vez cada 20 horas.
3c. **Otras fuentes** (`ingesta/otras.py`): el precio de los alquileres en la Ciudad de Buenos Aires, de [BA Data](https://data.buenosaires.gob.ar/dataset/alquileres) (Dirección General de Estadística y Censos del GCBA).
3d. **Mapa:** `site/mapa.json` es el contorno simplificado de las provincias (14 KB), generado una vez con `tools/mapa.py` a partir de la [API Georef](https://www.argentina.gob.ar/georef) (geometrías del Instituto Geográfico Nacional).
5. **Avisos:** si falla un servicio, una serie o una variable del BCRA, o al token le quedan menos de 15 días, la corrida falla y GitHub manda un mail. Las series atrasadas se avisan una vez por semana, los lunes. Si GitHub Pages falla al publicar, se reintenta una vez.

## Correr la prueba de ingesta en tu compu

1. Copiá `.env.example` como `.env` y pegá tu token después del `=`. El `.env` no se sube al repo.
2. Instalá las dependencias e iniciá la prueba:

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python ingesta/prueba_ingesta.py
   ```

La prueba baja IPC, EMAE e índice de salarios desde 2023. Los guarda en `data/indec.duckdb` y escribe un resumen en `salida/`. Las dos carpetas quedan fuera del repo.

## Correrla en GitHub

Pestaña **Actions** → **Prueba de ingesta INDEC** → **Run workflow**. Usa el secreto `INDEC_API_TOKEN` del repo, y los resultados quedan como artifact durante 7 días.

## Seguridad

El diseño sigue OWASP Top 10 y OWASP API Security Top 10: no hay servidor propio, el token nunca llega al navegador, las consultas del explorador están parametrizadas y el sitio tiene una Content-Security-Policy estricta. El detalle y cómo reportar vulnerabilidades están en [SECURITY.md](SECURITY.md).

## Licencia

El código está bajo licencia [MIT](LICENSE). Los datos son del INDEC, el BCRA y los demás organismos citados: se pueden reutilizar citando la fuente. RADARG es un proyecto independiente, sin relación con esos organismos.
