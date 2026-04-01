/**
 * helpers.js — Funciones reutilizables para modelos Dataform.
 */

/**
 * Genera un bloque de config estándar para tablas de tipo mart.
 * @param {string} description - Descripción de la tabla.
 * @param {string[]} tags - Etiquetas para filtrar ejecuciones.
 * @returns {string} Bloque config SQLX.
 */
function martConfig(description, tags = []) {
  return `config {
  type: "table",
  schema: "procurement_analytics",
  description: "${description}",
  tags: ${JSON.stringify(tags)},
  bigquery: {
    partitionBy: "DATE(_loaded_at)",
    clusterBy: ["werks", "matnr"]
  }
}`;
}

/**
 * Genera un bloque de config para tablas de staging.
 * @param {string} description - Descripción de la tabla.
 * @returns {string} Bloque config SQLX.
 */
function stagingConfig(description) {
  return `config {
  type: "table",
  schema: "staging",
  description: "${description}",
  tags: ["staging"]
}`;
}

/**
 * Genera un bloque de config para assertions.
 * @param {string} description - Descripción del assertion.
 * @returns {string} Bloque config SQLX.
 */
function assertionConfig(description) {
  return `config {
  type: "assertion",
  description: "${description}",
  tags: ["quality"]
}`;
}

/**
 * Devuelve SQL para calcular días hábiles entre dos fechas (aproximación).
 * @param {string} start - Columna de fecha inicio.
 * @param {string} end   - Columna de fecha fin.
 * @returns {string} Expresión SQL.
 */
function businessDays(start, end) {
  return `(
    DATE_DIFF(${end}, ${start}, DAY)
    - 2 * DIV(DATE_DIFF(${end}, ${start}, DAY), 7)
    - IF(MOD(DATE_DIFF(${end}, ${start}, DAY), 7) > 5 - EXTRACT(DAYOFWEEK FROM ${start}), 1, 0)
  )`;
}

/**
 * Clasifica el estado de entrega de una línea de OC.
 * @param {string} wemng - Columna de cantidad entregada.
 * @param {string} menge - Columna de cantidad programada.
 * @returns {string} Expresión SQL con CASE WHEN.
 */
function deliveryStatus(wemng, menge) {
  return `CASE
    WHEN ${wemng} IS NULL OR ${wemng} = 0 THEN 'sin_entrega'
    WHEN ${wemng} >= ${menge}             THEN 'entrega_completa'
    WHEN ${wemng} > 0                    THEN 'entrega_parcial'
    ELSE 'sin_entrega'
  END`;
}

module.exports = { martConfig, stagingConfig, assertionConfig, businessDays, deliveryStatus };
