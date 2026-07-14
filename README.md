# GUTIERREZ — Prueba Técnica UTL Senado 2026

## Candidato

**Nombre:** FERNEY DAVID GUTIERREZ SANDOVAL

**Correo:** fgutierrezs@unal.edu.co

**Repositorio:**
https://github.com/theKing2503/gutierrez_prueba_utl_2026

Este repositorio contiene el desarrollo de la prueba técnica para Analista de Datos de la UTL Senado 2026.

La solución implementa un pipeline completo para extracción, transformación, almacenamiento, análisis y visualización de resultados electorales correspondientes a Cámara de Representantes y Senado en cuatro municipios del departamento de Boyacá.

Tecnologías utilizadas:

- Python 3
- SQLite
- SQL
- Requests
- Pandas
- Matplotlib
- Plotly
- HTML
- JavaScript

---

## Instalación

### Requisitos

- Python 3.10 o superior
- Git
- Chrome o Firefox

### Clonar el repositorio

```bash
git clone https://github.com/theKing2503/gutierrez_prueba_utl_2026.git
cd gutierrez_prueba_utl_2026
```

### Crear entorno virtual

```powershell
python -m venv .venv
.\.venv\Scripts\activate
```

### Instalar dependencias

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Base de datos

La base SQLite completa supera los 50 MB sin comprimir.

Por esta razón se distribuye mediante GitHub Releases.

Descargar:

https://github.com/theKing2503/gutierrez_prueba_utl_2026/releases/download/v1.0-entrega/puestos_2026.zip

Después de descargar:

```
db/
    puestos_2026.db
```

---

## Pipeline de ejecución

### 1. Consultar nomenclátor

```powershell
python scraper.py --preflight
```

El modo preflight consulta la cantidad de puestos y mesas disponibles sin descargar resultados.

### 2. Descargar resultados

```powershell
python scraper.py
```

Para municipios específicos:

```powershell
python scraper.py --municipios TUNJA PAIPA
```

El scraper implementa:

- timeout
- retries
- backoff exponencial
- idempotencia
- registro de progreso

### 3. Ejecutar ETL

```powershell
python db\etl.py
```

El proceso normaliza candidatos, deduplica partidos y registra las estadísticas de carga.

### 4. Exportar datos del dashboard

```powershell
python dashboard\export_data.py
```

### 5. Abrir dashboard

```powershell
Start-Process dashboard\index.html
```

No requiere servidor web.

### 6. Generar visualizaciones

```powershell
python viz\heatmap.py
python viz\scatter.py
```

### 7. Ejecutar validación

```powershell
python outputs\generar_manifest.py
```

El manifest valida automáticamente la estructura completa del proyecto.
---

## API

### Fuente de información

Los datos utilizados en este proyecto provienen del portal oficial de resultados electorales de la Registraduría Nacional del Estado Civil.

Portal:

https://resultadospreccongreso2026.registraduria.gov.co

El scraper consulta directamente los servicios JSON publicados por la plataforma para Cámara de Representantes y Senado.

---

### Descubrimiento de la API

Para identificar los servicios se utilizó la inspección de tráfico HTTP desde las herramientas de desarrollo del navegador (DevTools → Network).

A partir del nomenclátor territorial se construye el identificador del ámbito correspondiente a cada mesa y posteriormente se consulta el servicio JSON asociado.

La descarga se realiza mesa por mesa para garantizar la trazabilidad y facilitar la recuperación ante errores temporales.

---

### Patrón general de consulta

El patrón utilizado por la API es:

```text
https://resultadospreccongreso2026.registraduria.gov.co/json/ACT/{corporacion}/{ambito}.json
```

Donde:

- `{corporacion}` corresponde a:
  - CA → Cámara
  - SE → Senado

- `{ambito}` identifica de forma única el puesto y la mesa.

---

### Construcción del ámbito

El ámbito se construye utilizando:

- Código del puesto.
- Número de mesa.
- Relleno a seis posiciones.

Ejemplo:

```text
codigo_puesto + numero_mesa.zfill(6)
```

Este identificador permite consultar individualmente los resultados de cada mesa.

---

### Campos procesados

Durante la extracción se procesan, entre otros, los siguientes campos:

- Código de elección.
- Código de ámbito.
- Código del municipio.
- Nombre del municipio.
- Código del puesto.
- Nombre del puesto.
- Número de mesa.
- Código del partido.
- Nombre del partido.
- Código del candidato.
- Nombre del candidato.
- Corporación.
- Total de votos.

---

### Cabeceras HTTP

El scraper utiliza una sesión persistente de `requests.Session()`.

Las solicitudes incluyen cabeceras compatibles con un navegador moderno para reducir bloqueos del servidor.

Entre ellas:

- User-Agent
- Accept
- Accept-Language
- Referer

---

### Estrategia de resiliencia

Para mejorar la confiabilidad del proceso se implementaron:

- timeout configurable;
- reintentos automáticos;
- backoff exponencial;
- validación del contenido JSON;
- reintento cuando la respuesta HTTP es 200 pero el contenido no puede interpretarse correctamente.

Esto permite continuar la descarga incluso cuando existen respuestas temporales inválidas.

---

### Idempotencia

La carga es completamente idempotente.

La tabla de resultados posee restricciones UNIQUE y el proceso utiliza inserciones que evitan duplicados cuando el scraper se ejecuta nuevamente sobre los mismos municipios.

Como resultado, múltiples ejecuciones producen exactamente la misma base de datos.

---

### Registro de ejecución

Cada ejecución registra:

- filas insertadas;
- filas omitidas;
- filas con error;
- estado final de la carga.

Esta información queda almacenada en la tabla `carga_log`.

---

### Desarrollo sin conexión

En caso de indisponibilidad temporal del servicio oficial, el proyecto puede desarrollarse utilizando los archivos contenidos en:

```text
sample_data/
```

Estos archivos permiten validar el parser y continuar el desarrollo sin modificar la estructura del pipeline.
---

## Municipios en la BD

La base de datos consolidada contiene la información correspondiente a los cuatro municipios solicitados en la prueba técnica.

| Municipio | Puestos | Mesas |
|-----------|--------:|------:|
| Tunja | 26 | 424 |
| Paipa | 7 | 95 |
| Sogamoso | 18 | 301 |
| Duitama | 22 | 287 |
| **Total** | **73** | **1107** |

La carga consolidada contiene aproximadamente:

- 4 municipios.
- 73 puestos de votación.
- 1107 mesas.
- 25 partidos políticos.
- Más de 1100 candidatos.
- Resultados de Cámara y Senado para la totalidad de las mesas.

Durante la carga se verificó:

- Integridad referencial mediante claves foráneas.
- Ausencia de registros duplicados.
- Restricciones UNIQUE para garantizar idempotencia.
- Restricciones NOT NULL sobre los campos esenciales.
- Registro detallado de cada ejecución en la tabla `carga_log`.

La segunda ejecución del scraper no genera registros adicionales, confirmando que el proceso es completamente idempotente.

---

## Hallazgos principales

### Arrastre electoral de Alianza Verde

Para medir el comportamiento electoral entre Cámara y Senado se homologó el partido Alianza Verde utilizando los códigos establecidos para cada corporación:

| Corporación | Código |
|-------------|-------:|
| Cámara | 5 |
| Senado | 57 |

El indicador utilizado fue:

```text
ratio = votos_SE_Verde / votos_CA_Verde
```

El cálculo se realizó para cada puesto de votación de los cuatro municipios.

Interpretación:

- Ratio mayor que 1: el partido obtuvo más votos en Senado que en Cámara.
- Ratio cercano a 1: comportamiento similar entre ambas corporaciones.
- Ratio menor que 1: la votación en Cámara fue superior.

Este indicador permite identificar posibles efectos de arrastre electoral entre listas.

---

### Dominancia extrema

Se construyó una consulta SQL para identificar mesas donde un candidato concentra más del 60 % de la votación obtenida por su partido.

La proporción utilizada fue:

```text
votos_candidato / votos_partido
```

Este indicador permite detectar mesas donde la votación del partido depende principalmente de un solo candidato.

Los resultados deben interpretarse considerando también el volumen absoluto de votos, ya que porcentajes elevados pueden presentarse en mesas con baja participación.

---

### Atribución determinística de Senado

La atribución consolidada de Senado se calculó utilizando la fórmula definida en la prueba técnica:

```text
Aij =
(votos_candidato_CA / votos_partido_CA)
× votos_partido_SE
```

Este procedimiento distribuye proporcionalmente la votación del partido en Senado utilizando la participación relativa obtenida por cada candidato en Cámara.

El resultado genera un ranking consolidado de candidatos según la contribución estimada al desempeño electoral del partido.

Es importante resaltar que el candidato con mayor votación directa en Cámara no necesariamente ocupa el primer lugar en la atribución de Senado, ya que la fórmula depende simultáneamente de:

- participación del candidato dentro de su partido;
- votación total del partido en Cámara;
- votación obtenida por el partido homologado en Senado.

---

### Relación entre Cámara y Senado

La visualización tipo Scatter compara la votación total de Cámara frente a la votación total de Senado para cada una de las 1107 mesas.

Cada punto representa una mesa.

Sobre la nube de puntos se ajustó una regresión lineal por mínimos cuadrados ordinarios (OLS).

El script calcula automáticamente:

- coeficiente de correlación de Pearson;
- pendiente de la regresión;
- número total de mesas analizadas.

Estas métricas permiten evaluar el grado de asociación lineal entre el comportamiento electoral observado en ambas corporaciones.

---

### Visualización Heatmap

El mapa de calor resume el porcentaje de votación obtenido por los ocho candidatos con mayor votación de Cámara en cada uno de los cuatro municipios.

Esta representación facilita la comparación visual del comportamiento electoral entre municipios y permite identificar concentraciones regionales de apoyo para los principales candidatos.
---

## Bonus implementados

Durante el desarrollo se implementaron funcionalidades adicionales que mejoran la robustez, reproducibilidad y usabilidad del proyecto.

### Scraper

- Modo `--preflight` para consultar el número de puestos y mesas sin descargar resultados.
- Reintentos automáticos con backoff exponencial.
- Validación de respuestas JSON.
- Descarga idempotente mediante restricciones UNIQUE.
- Registro detallado del proceso de carga.

### Base de datos

Se implementaron índices adicionales para optimizar las consultas analíticas más frecuentes.

Índices utilizados:

- `idx_resultados_mesa`
- `idx_resultados_candidato`
- `idx_puestos_municipio`
- `idx_candidatos_partido`
- `idx_partidos_corporacion_codpar`

Estos índices reducen el tiempo de ejecución de las consultas de agregación utilizadas en los retos SQL y en la exportación del dashboard.

### Dashboard

El dashboard fue desarrollado como un único archivo HTML autocontenido.

Características implementadas:

- Selector de municipio.
- Comparativo de votación de Cámara.
- Top 10 candidatos por municipio.
- Partido líder de Senado.
- Indicador de arrastre de Alianza Verde.
- Línea de referencia en 1.0 para el ratio.
- Modo oscuro.
- Exportación de datos en formato CSV.
- Funcionamiento sin servidor web.

### Visualizaciones

Se desarrollaron dos visualizaciones en Python:

**Heatmap**

- Comparación de los ocho candidatos con mayor votación en Cámara.
- Valores expresados como porcentaje del total municipal.
- Anotaciones sobre cada celda.

**Scatter**

- Comparación entre votación de Cámara y Senado.
- Regresión lineal por mínimos cuadrados ordinarios.
- Cálculo del coeficiente de correlación de Pearson.
- Cálculo de la pendiente de la regresión.
- Total de mesas analizadas.

### Reproducibilidad

Todo el pipeline puede ejecutarse nuevamente siguiendo el orden:

1. Instalar dependencias.
2. Ejecutar el scraper.
3. Ejecutar el ETL.
4. Exportar los datos del dashboard.
5. Generar las visualizaciones.
6. Ejecutar el manifest de validación.

El proyecto fue estructurado para que cada etapa pueda ejecutarse de forma independiente y repetible sin generar inconsistencias en la base de datos.

---

## Observaciones finales

La solución implementa un flujo completo de adquisición, almacenamiento, transformación, análisis y visualización de información electoral.

El diseño prioriza la reproducibilidad del proceso, la integridad de los datos, la trazabilidad de las cargas y la automatización de las validaciones mediante el archivo `evaluation_manifest.json`.
