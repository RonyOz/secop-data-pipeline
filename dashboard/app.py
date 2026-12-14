"""Dashboard over the gold layer. Run with: uv run streamlit run dashboard/app.py"""

import os
from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import streamlit as st

DATABASE = Path(
    os.environ.get("SECOP_DB") or Path(__file__).parent.parent / "data" / "secop.duckdb"
)
ALL = "Todos"
BLUE = "#257de0"
TOP = 15

PERCENT = st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1)
COUNT = st.column_config.NumberColumn(format="localized")

# Some entities share a name; without the code their bars would be added together.
ENTITIES = """
    WITH entidades AS (
        SELECT entidad_id, sector,
            CASE WHEN count(*) OVER (PARTITION BY nombre) > 1
                THEN nombre || ' (' || entidad_id || ')' ELSE nombre END AS "Entidad"
        FROM gold.dim_entidad
        WHERE $sector = 'Todos' OR sector = $sector
    )
"""


@st.cache_data(show_spinner="Consultando…")
def run_query(sql, params, database, modified_at):
    # Open only while reading: DuckDB does not allow writes while another process holds the file.
    with duckdb.connect(database, read_only=True) as connection:
        return connection.execute(sql, params).df()


def query(sql, **params):
    return run_query(sql, params, str(DATABASE), DATABASE.stat().st_mtime_ns)


def spanish(number, decimals=1):
    return f"{number:,.{decimals}f}".translate(str.maketrans(",.", ".,"))


def money(value):
    # Spanish long scale: one billón is 10^12.
    size, unit = (1e12, "billones") if value >= 1e12 else (1e6, "millones")
    return f"${spanish(value / size)} {unit}"


def percent(value):
    return "–" if pd.isna(value) else f"{spanish(value * 100)}%"


def bars(data, x, y, label, tooltip, domain=None):
    """Horizontal bars in the order of the data, with the value at the end."""
    base = alt.Chart(data).encode(
        x=alt.X(f"{x}:Q", axis=None, scale=alt.Scale(domain=domain) if domain else alt.Scale()),
        y=alt.Y(f"{y}:N", sort=None, title=None, axis=alt.Axis(labelLimit=380, ticks=False)),
        tooltip=tooltip,
    )
    marks = base.mark_bar(color=BLUE, cornerRadiusEnd=4, height=16)
    values = base.mark_text(align="left", dx=6, color="gray").encode(text=f"{label}:N")
    st.altair_chart((marks + values).properties(height=28 * len(data) + 10), width="stretch")


def entity_ranking(data, share, title):
    """The biggest entities ordered by a share, and the full table below."""
    if data.empty:
        st.info("Ninguna entidad cumple los filtros. Prueba con un mínimo de contratos menor.")
        return
    top = data.nlargest(TOP, "Valor (millones)").sort_values(share, ascending=False)
    top = top.assign(etiqueta=top[share].map(percent), valor=top["Valor (millones)"] * 1e6)
    top["Valor"] = top["valor"].map(money)
    st.subheader(title)
    tooltip = ["Entidad", alt.Tooltip("etiqueta", title=share), "Valor", "Contratos"]
    bars(top, share, "Entidad", "etiqueta", tooltip, domain=[0, 1.1])
    st.caption(
        f"Las {len(top)} entidades con mayor valor en esta tabla, que se puede ordenar y buscar."
    )
    shares = {c: PERCENT for c in data.columns if c.startswith("%")}
    st.dataframe(
        data,
        hide_index=True,
        column_config=shares
        | {"Valor (millones)": COUNT, "Contratos": COUNT, "Proveedores": COUNT},
    )


def concentration(sector, minimum):
    data = query(
        ENTITIES
        + """
        SELECT "Entidad", contratos AS "Contratos", proveedores AS "Proveedores",
            round(valor_total / 1e6)::double AS "Valor (millones)",
            participacion_principal AS "% del principal",
            participacion_top_5 AS "% de los 5 principales"
        FROM gold.concentracion_proveedores JOIN entidades USING (entidad_id)
        WHERE contratos >= $minimo AND valor_total > 0
        ORDER BY valor_total DESC, entidad_id
        """,
        sector=sector,
        minimo=minimum,
    )
    entity_ranking(
        data, "% de los 5 principales", "¿Qué parte del valor va a los 5 principales proveedores?"
    )
    unknown = query(
        ENTITIES
        + """
        SELECT sum(valor_contrato) FILTER (proveedor_id = 'DESCONOCIDO')::double
            / nullif(sum(valor_contrato), 0)::double AS parte
        FROM gold.fct_contratos JOIN entidades USING (entidad_id)
        WHERE esta_firmado
        """,
        sector=sector,
    )["parte"].iloc[0]
    if pd.notna(unknown):
        st.caption(
            f"No incluye contratos sin proveedor identificado: {percent(unknown)} del valor "
            "firmado. Por eso pueden faltar entidades grandes."
        )
    st.caption("Una concentración alta puede deberse a un solo contrato grande y legítimo.")


def direct_contracting(sector, minimum):
    data = query(
        ENTITIES
        + """
        SELECT "Entidad", contratos AS "Contratos",
            round(valor_total / 1e6)::double AS "Valor (millones)",
            proporcion_contratos AS "% de los contratos",
            proporcion_valor AS "% del valor"
        FROM gold.contratacion_directa JOIN entidades USING (entidad_id)
        WHERE contratos >= $minimo AND valor_total > 0
        ORDER BY valor_total DESC, entidad_id
        """,
        sector=sector,
        minimo=minimum,
    )
    entity_ranking(data, "% del valor", "¿Qué parte del valor se contrata directamente?")
    st.caption("El régimen especial no se cuenta como contratación directa.")


def changes(sector):
    data = query(
        ENTITIES
        + """
        SELECT c.detectado_en::date AS "Detectado", "Entidad", id_contrato AS "Contrato",
            estado_anterior AS "Estado anterior", estado_nuevo AS "Estado nuevo",
            (valor_anterior / 1e6)::double AS "Valor anterior (millones)",
            (valor_nuevo / 1e6)::double AS "Valor nuevo (millones)",
            fecha_fin_anterior AS "Fin anterior", fecha_fin_nueva AS "Fin nuevo"
        FROM gold.cambios_contratos c
        JOIN gold.fct_contratos USING (id_contrato)
        JOIN entidades USING (entidad_id)
        ORDER BY c.detectado_en DESC, abs(c.variacion_valor) DESC
        LIMIT 1000
        """,
        sector=sector,
    )
    st.subheader("¿Qué contratos cambiaron de valor, fechas o estado?")
    if data.empty:
        st.info("Todavía no hay cambios. Aparecen al ejecutar `uv run secop diario`.")
        return
    amounts = {c: COUNT for c in data.columns if c.startswith("Valor")}
    st.dataframe(data, hide_index=True, column_config=amounts)
    st.caption("Los 1.000 cambios más recientes. La fecha indica cuándo los vio el pipeline.")


def quality(sector, minimum):
    rules = query("""
        SELECT replace(regla, '_', ' ') || ' (' || severidad || ')' AS "Regla",
            contratos AS "Contratos"
        FROM silver.calidad_reglas ORDER BY contratos DESC, regla
    """)
    st.subheader("¿Qué problemas tienen los datos?")
    if not rules.empty:
        rules["etiqueta"] = rules["Contratos"].map(lambda n: spanish(n, 0))
        bars(rules, "Contratos", "Regla", "etiqueta", ["Regla", "Contratos"])
    st.caption("Contratos por regla, en todos los sectores. Los errores se apartan del análisis.")

    entities = query(
        ENTITIES
        + """
        SELECT "Entidad", contratos AS "Contratos", con_errores AS "Con errores",
            con_advertencias AS "Con advertencias",
            proporcion_con_problemas AS "% con problemas"
        FROM gold.calidad_por_entidad JOIN entidades USING (entidad_id)
        WHERE contratos >= $minimo AND proporcion_con_problemas > 0
        ORDER BY proporcion_con_problemas DESC, contratos DESC
        """,
        sector=sector,
        minimo=minimum,
    )
    st.subheader("¿Qué entidades reportan peores datos?")
    if entities.empty:
        st.info("Ninguna entidad con problemas cumple los filtros.")
        return
    st.dataframe(
        entities, hide_index=True, column_config={"% con problemas": PERCENT, "Contratos": COUNT}
    )


def main():
    st.set_page_config(page_title="Contratos públicos 2026", page_icon="📄", layout="wide")
    st.title("Contratos públicos de Colombia, 2026")

    sectors = query("SELECT DISTINCT sector FROM gold.dim_entidad WHERE sector IS NOT NULL")
    names = sorted(sectors["sector"], key=str.casefold)
    left, right = st.columns(2)
    sector = left.selectbox("Sector", [ALL, *names], key="sector")
    minimum = right.selectbox(
        "Mínimo de contratos por entidad",
        [1, 10, 50, 200, 1000],
        index=2,
        key="minimo",
        help="Con pocos contratos, los porcentajes dicen poco. No afecta los totales.",
    )

    total = query(
        ENTITIES
        + """
        SELECT coalesce(sum(contratos), 0)::bigint AS contratos,
            coalesce(sum(valor_total), 0)::double AS valor,
            sum(contratos_directos)::double / sum(contratos) AS directos,
            sum(valor_directo)::double / nullif(sum(valor_total), 0)::double AS valor_directo
        FROM gold.contratacion_directa JOIN entidades USING (entidad_id)
        """,
        sector=sector,
    ).iloc[0]
    cards = st.columns(4)
    cards[0].metric("Contratos firmados", spanish(total.contratos, 0))
    cards[1].metric("Valor contratado", money(total.valor))
    cards[2].metric("Contratación directa, en número", percent(total.directos))
    cards[3].metric("Contratación directa, en valor", percent(total.valor_directo))

    tabs = st.tabs(["Concentración", "Contratación directa", "Cambios", "Calidad"])
    with tabs[0]:
        concentration(sector, minimum)
    with tabs[1]:
        direct_contracting(sector, minimum)
    with tabs[2]:
        changes(sector)
    with tabs[3]:
        quality(sector, minimum)

    st.caption(
        "Fuente: SECOP II, Colombia Compra Eficiente (CC BY-SA 4.0). El valor es lo contratado, "
        "no lo pagado. Un dato inconsistente no es prueba de irregularidad."
    )


if not DATABASE.exists():
    st.error("No encuentro la base. Constrúyela con `uv run dbt build` desde la carpeta `dbt`.")
    st.stop()
try:
    main()
except duckdb.IOException:
    st.warning("La base se está actualizando. Recarga la página cuando termine.")
