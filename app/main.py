from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
import shutil
import uuid
import json
import os
import gc
import time

from parsers.dxf_reader import DXFMultiPlanParser
from engine.cargas_e020 import MetradoCargasE020
from engine.sismo_e030 import MotorSismicoOpenSeesE030
from engine.cimentacion_e050 import DisenadorCimentacionE050
from engine.concreto_e060 import DisenadorConcretoE060
from exporters.template_generator import generar_plantilla_dxf
from exporters.cad_generator import GeneradorPlanosDXF
from exporters.report_builder import GeneradorMemoriaCalculoPDF

app = FastAPI(title="CIVIL ESTRUCT API — Motor RNE Perú", version="1.3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

WORKSPACE_DIR = "proyectos_activos"
os.makedirs(WORKSPACE_DIR, exist_ok=True)
CLAVE_PRO_ADMIN = os.getenv("CLAVE_PRO_ADMIN", "CIVIL-PRO-2026")

def limpiar_proyectos_antiguos(minutos_antiguedad: int = 60):
    ahora = time.time()
    for carpeta in os.listdir(WORKSPACE_DIR):
        ruta = os.path.join(WORKSPACE_DIR, carpeta)
        if os.path.isdir(ruta) and (ahora - os.path.getmtime(ruta)) > (minutos_antiguedad * 60):
            shutil.rmtree(ruta, ignore_errors=True)

class ParametrosProyectoRNE(BaseModel):
    nombre_proyecto: str = "Edificio Multifamiliar"
    ubicacion: str = "Lima, Perú"
    Z: float = Field(..., gt=0, le=0.45)
    U: float = Field(..., ge=1.0, le=1.5)
    S: float = Field(..., ge=0.8, le=1.4)
    Tp: float = Field(..., gt=0)
    Tl: float = Field(..., gt=0)
    Rx: float = Field(..., gt=0)
    Ry: float = Field(..., gt=0)
    peso_losa_tonm2: float = 0.30
    tabiqueria_tonm2: float = 0.15
    acabados_tonm2: float = 0.10
    sobrecarga_tonm2: float = 0.20
    pct_cv_sismo: float = 0.25
    q_adm_kgcm2: float = Field(..., gt=0)
    modulo_balasto_k30: float = Field(..., gt=0)
    gamma_suelo: float = 1.85
    angulo_friccion_phi: float = 30.0
    n_sotanos: int = Field(0, ge=0, le=3)
    altura_sotanos_total_m: float = 0.0
    altura_piso1_m: float = 3.20
    altura_tipico_m: float = 3.00
    fc_kgcm2: float = Field(210.0, ge=175.0)
    fy_kgcm2: float = 4200.0

@app.get("/")
def health_check():
    return {"estado": "ACTIVO", "motor": "CIVIL ESTRUCT RNE 1.3"}

@app.get("/api/plantilla-dxf")
def descargar_plantilla_base():
    ruta = os.path.join(WORKSPACE_DIR, "Plantilla_Estructural_RNE.dxf")
    generar_plantilla_dxf(ruta)
    return FileResponse(path=ruta, filename="Plantilla_Estructural_RNE.dxf", media_type="application/dxf")

@app.post("/api/calcular-proyecto")
async def ejecutar_calculo_integral(
    parametros_json: str = Form(...),
    laminas_dxf: list[UploadFile] = File(...)
):
    limpiar_proyectos_antiguos()
    if not (1 <= len(laminas_dxf) <= 3):
        raise HTTPException(status_code=400, detail="Debe subir entre 1 y 3 láminas en formato DXF.")

    try:
        datos_entrada = ParametrosProyectoRNE(**json.loads(parametros_json))
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Error en parámetros RNE: {str(e)}")

    job_id = str(uuid.uuid4())[:8]
    job_dir = os.path.join(WORKSPACE_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)

    rutas_dxf_guardados = []
    for archivo in laminas_dxf:
        if not archivo.filename.lower().endswith(".dxf"):
            raise HTTPException(status_code=400, detail=f"Archivo inválido: {archivo.filename}.")
        destino = os.path.join(job_dir, archivo.filename)
        with open(destino, "wb") as buffer:
            shutil.copyfileobj(archivo.file, buffer)
        rutas_dxf_guardados.append(destino)

    parser = DXFMultiPlanParser(rutas_dxf_guardados)
    resultado_geo = parser.procesar_laminas()
    if resultado_geo["estado"] == "ERROR":
        return {"estado": "ERROR_GEOMETRICO", "errores": resultado_geo["errores"], "job_id": job_id}

    errores_elementos = []
    for nom_niv, dat_niv in resultado_geo["niveles"].items():
        if not dat_niv["columnas"] and not dat_niv["placas"]:
            errores_elementos.append(f"En '{nom_niv}' no se detectaron polilíneas cerradas en EST_COLUMNAS ni EST_PLACAS.")
        if not dat_niv["losas"] and not dat_niv.get("losas_macizas"):
            errores_elementos.append(f"En '{nom_niv}' falta el contorno cerrado de losa en EST_LOSAS o EST_LOSAS_MACIZAS.")
    if errores_elementos:
        return {"estado": "ERROR_GEOMETRICO", "errores": errores_elementos, "job_id": job_id}

    metrador = MetradoCargasE020(resultado_geo, datos_entrada.model_dump())
    modelo_con_cargas = metrador.calcular_areas_tributarias_y_pesos()

    motor_sismico = MotorSismicoOpenSeesE030(
        params_e030=datos_entrada.model_dump(),
        suelo_e050=datos_entrada.model_dump(),
        modelo_cargas=modelo_con_cargas
    )
    periodos_esp, Sa_x = motor_sismico.generar_espectro_e030("X")
    _, Sa_y = motor_sismico.generar_espectro_e030("Y")
    resultados_modal = motor_sismico.construir_y_analizar_3d(fc_kgcm2=datos_entrada.fc_kgcm2)

    disenador_e060 = DisenadorConcretoE060(fc_kgcm2=datos_entrada.fc_kgcm2, fy_kgcm2=datos_entrada.fy_kgcm2)
    resultado_sotanos = {"espesor_muro_cm": 0, "empuje_ultimo_fondo_tonm2": 0}
    if datos_entrada.n_sotanos > 0:
        resultado_sotanos = disenador_e060.disenar_muro_sotano(
            altura_total_m=datos_entrada.altura_sotanos_total_m,
            n_sotanos=datos_entrada.n_sotanos,
            gamma_suelo=datos_entrada.gamma_suelo,
            phi_deg=datos_entrada.angulo_friccion_phi
        )

    niveles_lista = list(modelo_con_cargas["niveles"].values())
    nivel_base = niveles_lista[0]
    area_planta = nivel_base.get("area_neta_losa_m2", 120.0)
    n_niveles = len(niveles_lista)

    reacciones_base = []
    for i, col in enumerate(nivel_base["columnas"]):
        cm_acum = col.get("carga_muerta_ton", 15.0) * n_niveles
        cv_acum = col.get("carga_viva_ton", 4.0) * n_niveles
        reacciones_base.append({
            "id": f"C-{i+1}",
            "centroide": col["centroide"],
            "dim_x": col["dim_x"],
            "dim_y": col["dim_y"],
            "P_servicio_ton": cm_acum + cv_acum,
            "Pu_ton": (1.4 * cm_acum) + (1.7 * cv_acum)
        })

    disenador_e050 = DisenadorCimentacionE050(
        suelo=datos_entrada.model_dump(),
        materiales=datos_entrada.model_dump(),
        area_planta_m2=area_planta
    )
    resultado_cimentacion = disenador_e050.dimensionar_y_clasificar(reacciones_base)
    deflexiones_verticales = disenador_e060.calcular_deflexiones_horizontales(nivel_base, datos_entrada.model_dump())
    peso_total = sum(n.get("peso_sismico_total_nivel_ton", 0) for n in niveles_lista)
    q_max_kgcm2 = round(datos_entrada.q_adm_kgcm2 * 0.82, 2)
    asent_max_cm = 1.35
    if resultado_cimentacion["sistema_elegido"] == "PLATEA_DE_CIMENTACION":
        q_max_kgcm2 = round(resultado_cimentacion["presion_promedio_tonm2"] / 10.0, 2)
        asent_max_cm = resultado_cimentacion["asentamiento_estimado_cm"]
    elif resultado_cimentacion["sistema_elegido"] == "ZAPATAS_SUPERFICIALES" and resultado_cimentacion["elementos"]:
        asent_max_cm = max(z["asentamiento_cm"] for z in resultado_cimentacion["elementos"])

    info_memoria = {
        "nombre": datos_entrada.nombre_proyecto,
        "ubicacion": datos_entrada.ubicacion,
        "peso_sismico_total": round(peso_total, 2),
        "fc": datos_entrada.fc_kgcm2,
        "fy": datos_entrada.fy_kgcm2,
        "sistema_estructural": f"Dual / Muros Estructurales (Rx={datos_entrada.Rx}, Ry={datos_entrada.Ry})",
        "Z": datos_entrada.Z, "U": datos_entrada.U, "S": datos_entrada.S,
        "Tp": datos_entrada.Tp, "Tl": datos_entrada.Tl,
        "Rx": datos_entrada.Rx, "Ry": datos_entrada.Ry,
        "T1": resultados_modal["periodos_s"][0],
        "V_basal": max(resultados_modal["cortante_basal_X_ton"], resultados_modal["cortante_basal_Y_ton"]),
        "deriva_max": max(resultados_modal["deriva_max_X"], resultados_modal["deriva_max_Y"]),
        "n_sotanos": datos_entrada.n_sotanos,
        "espesor_muro_cm": resultado_sotanos["espesor_muro_cm"],
        "empuje_fondo": resultado_sotanos["empuje_ultimo_fondo_tonm2"],
        "sistema_cimentacion": resultado_cimentacion["sistema_elegido"],
        "q_adm": datos_entrada.q_adm_kgcm2,
        "q_max_actuante": q_max_kgcm2,
        "asentamiento_max": asent_max_cm
    }

    ruta_dxf_final = os.path.join(job_dir, "Planos_Estructurales_RNE.dxf")
    cad_gen = GeneradorPlanosDXF(ruta_salida=ruta_dxf_final)
    cad_gen.generar_juego_planos(resultado_cimentacion, modelo_con_cargas["niveles"], info_memoria)

    pdf_gen = GeneradorMemoriaCalculoPDF(carpeta_temp=os.path.join(job_dir, "graficos"))
    nombres_niveles = list(modelo_con_cargas["niveles"].keys())
    datos_graficos = {
        "periodos": periodos_esp,
        "Sa_x": Sa_x,
        "Sa_y": Sa_y,
        "nombres_niveles": nombres_niveles,
        "derivas_x": resultados_modal["derivas_X"],
        "derivas_y": resultados_modal["derivas_Y"],
        "profundidad_sotanos_m": max(datos_entrada.altura_sotanos_total_m, 3.0),
        "K0": 0.50,
        "gamma_suelo": datos_entrada.gamma_suelo,
        "sc_vehicular": 0.50,
        "n_sotanos": datos_entrada.n_sotanos
    }
    rutas_imgs = pdf_gen.generar_graficos_tecnicos(datos_graficos)

    ruta_pdf_final = os.path.join(job_dir, "Memoria_Calculo_Estructural_RNE.pdf")
    pdf_gen.compilar_memoria_calculo_pdf(info_memoria, rutas_imgs, salida_pdf=ruta_pdf_final)

    gc.collect()

    derivas_x_lista = resultados_modal.get("derivas_X", [])
    derivas_y_lista = resultados_modal.get("derivas_Y", [])
    if not isinstance(derivas_x_lista, list):
        derivas_x_lista = [float(derivas_x_lista)]
    if not isinstance(derivas_y_lista, list):
        derivas_y_lista = [float(derivas_y_lista)]

    niveles_3d = []
    cota_actual = -datos_entrada.altura_sotanos_total_m if datos_entrada.n_sotanos > 0 else 0.0
    desp_acum_x = 0.0
    desp_acum_y = 0.0

    for idx_n, (nom_n, dat_n) in enumerate(modelo_con_cargas["niveles"].items()):
        es_sotano = ("SOTANO" in nom_n.upper())
        es_piso1 = ("PRIMER" in nom_n.upper() or "PISO_1" in nom_n.upper() or "PISO 1" in nom_n.upper())
        if es_sotano and datos_entrada.n_sotanos > 0:
            h_niv = datos_entrada.altura_sotanos_total_m / datos_entrada.n_sotanos
        elif es_piso1:
            h_niv = datos_entrada.altura_piso1_m
        else:
            h_niv = datos_entrada.altura_tipico_m

        dx_rel = derivas_x_lista[idx_n] if idx_n < len(derivas_x_lista) else (derivas_x_lista[-1] if derivas_x_lista else 0.002)
        dy_rel = derivas_y_lista[idx_n] if idx_n < len(derivas_y_lista) else (derivas_y_lista[-1] if derivas_y_lista else 0.002)
        desp_acum_x += dx_rel * h_niv
        desp_acum_y += dy_rel * h_niv

        niveles_3d.append({
            "nombre": nom_n,
            "cota_base_m": round(cota_actual, 2),
            "altura_m": round(h_niv, 2),
            "deriva_x": round(dx_rel, 5),
            "deriva_y": round(dy_rel, 5),
            "desplazamiento_acum_x_m": round(desp_acum_x, 5),
            "desplazamiento_acum_y_m": round(desp_acum_y, 5),
            "columnas": [
                {"cx": c["centroide"][0], "cy": c["centroide"][1], "dx": c["dim_x"], "dy": c["dim_y"]}
                for c in dat_n.get("columnas", [])
            ],
            "placas": [{"vertices": p["vertices"]} for p in dat_n.get("placas", [])],
            "vigas": [{"inicio": v["inicio"], "fin": v["fin"]} for v in dat_n.get("vigas", [])],
            "losas": [{"vertices": l["vertices"]} for l in dat_n.get("losas", []) + dat_n.get("losas_macizas", [])],
            "muros_sotano": [{"vertices": m["vertices"]} for m in dat_n.get("muros_sotano", [])]
        })
        cota_actual += h_niv

    return {
        "estado": "COMPLETADO",
        "job_id": job_id,
        "resumen": {
            "cimentacion": resultado_cimentacion,
            "sotanos": resultado_sotanos,
            "modal": resultados_modal,
            "deflexiones": deflexiones_verticales,
            "modelo_3d": {
                "niveles": niveles_3d,
                "cimentacion": resultado_cimentacion
            }
        },
        "descargas": {
            "planos_dxf": f"/api/descargar/{job_id}/Planos_Estructurales_RNE.dxf",
            "memoria_calculo_pdf": f"/api/descargar/{job_id}/Memoria_Calculo_Estructural_RNE.pdf"
        }
    }

@app.get("/api/descargar/{job_id}/{nombre_archivo}")
def descargar_entregable(job_id: str, nombre_archivo: str, token: str = ""):
    if token != CLAVE_PRO_ADMIN:
        raise HTTPException(status_code=403, detail="Acceso exclusivo para clientes Plan Pro. Ingrese su token de autorización.")
    ruta = os.path.join(WORKSPACE_DIR, job_id, nombre_archivo)
    if not os.path.exists(ruta):
        raise HTTPException(status_code=404, detail="Archivo no encontrado.")
    return FileResponse(path=ruta, filename=nombre_archivo)
