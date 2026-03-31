"""
Herramienta MPS + MRP + Capacidad
Versión diaria — Horizonte móvil 90 días
Totalmente en español
Autogenerado para Juan Carlos
"""

import argparse
import pandas as pd
import numpy as np
import streamlit as st

# ======================================================
# CARGA DE ARCHIVOS
# ======================================================

def cargar_excel(path):
    xls = pd.ExcelFile(path)
    return {
        "inputs": pd.read_excel(xls, "Inputs"),
        "routing": pd.read_excel(xls, "Routing"),
        "bom": pd.read_excel(xls, "BOM"),
        "mps": pd.read_excel(xls, "MPS")
    }

# ======================================================
# MPS DIARIO (90 días)
# ======================================================

def calcular_mps_diario(df_inputs, df_mps):
    df = df_mps.copy()

    inv_init = dict(zip(df_inputs["Código Producto"], df_inputs["Inventario Inicial"]))
    safety = dict(zip(df_inputs["Código Producto"], df_inputs["Inventario Seguridad"]))
    lot_min = dict(zip(df_inputs["Código Producto"], df_inputs["Lote Mínimo"]))
    lot_mult = dict(zip(df_inputs["Código Producto"], df_inputs["Múltiplo Lote"]))

    dias = [c for c in df.columns if c.startswith("Demanda Día")]

    # Crear columnas de cálculo
    for d in dias:
        df["Inv Proy " + d] = 0
        df["Req Neto " + d] = 0
        df["MPS " + d] = 0

    # Calcular por SKU
    for idx, row in df.iterrows():
        sku = row["Código Producto"]
        inv = inv_init[sku]

        for d in dias:
            demanda = row[d]

            col_proj = "Inv Proy " + d
            col_req = "Req Neto " + d
            col_mps = "MPS " + d

            inv_sin = inv - demanda
            req_neto = max(0, safety[sku] - inv_sin)

            # Producción (lote mínimo + múltiplos)
            if req_neto == 0:
                mps_val = 0
            else:
                mps_val = max(req_neto, lot_min[sku])
                if lot_mult[sku] > 0:
                    mps_val = int(np.ceil(mps_val / lot_mult[sku]) * lot_mult[sku])

            inv_final = inv_sin + mps_val

            df.at[idx, col_proj] = inv_final
            df.at[idx, col_req] = req_neto
            df.at[idx, col_mps] = mps_val

            inv = inv_final

    return df

# ======================================================
# CAPACIDAD DIARIA
# ======================================================

def calcular_capacidad_diaria(df_mps, df_routing):
    mps_cols = [c for c in df_mps.columns if c.startswith("MPS Día")]

    capacidad = []

    for _, row in df_mps.iterrows():
        sku = row["Código Producto"]

        rt = df_routing[df_routing["Código Producto"] == sku]
        if rt.empty:
            continue

        linea = rt["Línea"].iloc[0]
        velocidad = rt["Unidades/Hora"].iloc[0]
        horas_dia = rt["Horas por Día"].sum()

        for d in mps_cols:
            produccion = row[d]
            hrs_req = produccion / velocidad if velocidad > 0 else 0
            uso = hrs_req / horas_dia if horas_dia > 0 else 0

            # Semáforo
            if uso <= 0.85:
                estado = "🟢 OK"
            elif uso <= 1.0:
                estado = "🟡 Alto"
            else:
                estado = "🔴 Excedido"

            capacidad.append({
                "SKU": sku,
                "Línea": linea,
                "Día": d.replace("MPS ", ""),
                "Producción": produccion,
                "Horas Requeridas": round(hrs_req, 2),
                "Horas Disponibles": horas_dia,
                "Uso (%)": round(uso * 100, 1),
                "Estado": estado
            })

    return pd.DataFrame(capacidad)

# ======================================================
# MRP DIARIO
# ======================================================

def calcular_mrp(df_mps, df_bom, df_inputs):
    dias = [c for c in df_mps.columns if c.startswith("MPS Día")]
    invent = dict(zip(df_inputs["Código Producto"], df_inputs["Inventario Inicial"]))

    componentes = df_bom["Componente"].unique()
    df_res = pd.DataFrame({"Componente": componentes})

    # Crear columnas de requerimiento bruto
    for d in dias:
        df_res["Req Bruto " + d] = 0

    # Explosión de materiales
    for _, row in df_bom.iterrows():
        padre = row["Padre"]
        comp = row["Componente"]
        cantidad = row["Cantidad por"]

        fila_padre = df_mps[df_mps["Código Producto"] == padre]
        if fila_padre.empty:
            continue

        for d in dias:
            requerido = fila_padre[d].iloc[0] * cantidad
            df_res.loc[df_res["Componente"] == comp, "Req Bruto " + d] += requerido

    # Inventario y faltantes
    for d in dias:
        rb = "Req Bruto " + d
        inv = "Inventario Disponible " + d
        falta = "Faltante " + d

        df_res[inv] = df_res["Componente"].map(lambda x: invent.get(x, 0))
        df_res[falta] = df_res[rb] - df_res[inv]
        df_res[falta] = df_res[falta].apply(lambda x: max(0, x))

    return df_res

# ======================================================
# INTERFAZ STREAMLIT
# ======================================================

def interfaz_streamlit():
    st.title("🛠 MPS + MRP + Capacidad — Horizonte Diario (90 días)")

    archivo = st.file_uploader("Cargar plantilla Excel (90 días)", type="xlsx")

    if archivo:
        datos = cargar_excel(archivo)

        st.subheader("Inputs")
        st.dataframe(datos["inputs"])

        st.subheader("Routing")
        st.dataframe(datos["routing"])

        st.subheader("BOM")
        st.dataframe(datos["bom"])

        st.subheader("MPS - Demanda original")
        st.dataframe(datos["mps"])

        if st.button("▶ Ejecutar MPS/MRP/Capacidad (90 días)"):
            mps = calcular_mps_diario(datos["inputs"], datos["mps"])
            capacidad = calcular_capacidad_diaria(mps, datos["routing"])
            mrp = calcular_mrp(mps, datos["bom"], datos["inputs"])

            st.success("Cálculos completados")

            st.subheader("📊 MPS Diario Calculado")
            st.dataframe(mps)

            st.subheader("🏭 Capacidad Diario por Línea")
            st.dataframe(capacidad)

            st.subheader("📦 MRP Diario (Requerimientos de Materiales)")
            st.dataframe(mrp)

# ======================================================
# MODO CONSOLA
# ======================================================

def modo_consola(path):
    datos = cargar_excel(path)

    mps = calcular_mps_diario(datos["inputs"], datos["mps"])
    capacidad = calcular_capacidad_diaria(mps, datos["routing"])
    mrp = calcular_mrp(mps, datos["bom"], datos["inputs"])

    salida = "resultado_90dias.xlsx"
    with pd.ExcelWriter(salida) as writer:
        mps.to_excel(writer, sheet_name="MPS Diario", index=False)
        capacidad.to_excel(writer, sheet_name="Capacidad Diario", index=False)
        mrp.to_excel(writer, sheet_name="MRP Diario", index=False)

    print("Archivo generado:", salida)

# ======================================================
# MAIN
# ======================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="MPS/MRP Diario 90 días")
    parser.add_argument("--cli", help="Ejecutar en consola")
    parser.add_argument("--streamlit", action="store_true")

    args = parser.parse_args()

    if args.cli:
        modo_consola(args.cli)
    else:
        interfaz_streamlit()
