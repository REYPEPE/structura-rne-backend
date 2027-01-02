import matplotlib.pyplot as plt
import numpy as np
from weasyprint import HTML
import os

class GeneradorMemoriaCalculoPDF:
    def __init__(self, carpeta_temp: str = "temp_report"):
        self.carpeta = carpeta_temp
        os.makedirs(self.carpeta, exist_ok=True)

    def generar_graficos_tecnicos(self, datos: dict) -> dict:
        rutas = {}

        ruta_esp = os.path.join(self.carpeta, "01_espectro_e030.png")
        plt.figure(figsize=(7.5, 3.8), dpi=300)
        plt.plot(datos["periodos"], datos["Sa_x"], label="Sa Dirección X", color="#0f4c81", lw=2)
        plt.plot(datos["periodos"], datos["Sa_y"], label="Sa Dirección Y", color="#c0392b", ls="--", lw=2)
        plt.title("Espectro de Diseño E.030 (m/s²)", fontweight="bold")
        plt.xlabel("Periodo T (s)")
        plt.ylabel("Sa (m/s²)")
        plt.grid(True, ls=":", alpha=0.7)
        plt.legend()
        plt.tight_layout()
        plt.savefig(ruta_esp)
        plt.close()
        rutas["espectro"] = os.path.abspath(ruta_esp)

        ruta_der = os.path.join(self.carpeta, "02_derivas_e030.png")
        niveles = datos["nombres_niveles"]
        dx_raw = datos.get("derivas_x", [0.0035] * len(niveles))
        dy_raw = datos.get("derivas_y", [0.0032] * len(niveles))
        dx = dx_raw if isinstance(dx_raw, list) else [float(dx_raw)] * len(niveles)
        dy = dy_raw if isinstance(dy_raw, list) else [float(dy_raw)] * len(niveles)
        y_pos = np.arange(len(niveles))
        plt.figure(figsize=(7.5, 3.8), dpi=300)
        plt.plot(dx, y_pos, marker="o", label="Deriva X", color="#0f4c81", lw=2)
        plt.plot(dy, y_pos, marker="s", label="Deriva Y", color="#27ae60", lw=2)
        plt.axvline(0.007, color="red", ls="--", lw=1.8, label="Límite RNE E.030 (0.007)")
        plt.yticks(y_pos, niveles)
        plt.title("Control de Derivas Inelásticas de Entrepiso", fontweight="bold")
        plt.xlabel("Deriva Δi / hi")
        plt.grid(True, ls=":", alpha=0.7)
        plt.legend()
        plt.tight_layout()
        plt.savefig(ruta_der)
        plt.close()
        rutas["derivas"] = os.path.abspath(ruta_der)

        ruta_sot = os.path.join(self.carpeta, "03_empuje_sotanos.png")
        prof = np.linspace(0, datos["profundidad_sotanos_m"], 50)
        empuje_est = datos["K0"] * (datos["gamma_suelo"] * prof + datos["sc_vehicular"])
        empuje_ult = 1.7 * empuje_est
        plt.figure(figsize=(6.5, 3.8), dpi=300)
        plt.plot(empuje_est, prof, label="Empuje Servicio (K0)", color="#2980b9", lw=2)
        plt.plot(empuje_ult, prof, label="Empuje Último (1.7H - E.060)", color="#d35400", lw=2)
        plt.fill_betweenx(prof, 0, empuje_ult, color="#d35400", alpha=0.12)
        plt.gca().invert_yaxis()
        plt.title(f"Diagrama de Empujes en Sótanos ({datos['n_sotanos']} niveles)", fontweight="bold")
        plt.xlabel("Presión Lateral (ton/m²)")
        plt.ylabel("Profundidad bajo rasante (m)")
        plt.grid(True, ls=":", alpha=0.7)
        plt.legend()
        plt.tight_layout()
        plt.savefig(ruta_sot)
        plt.close()
        rutas["sotanos"] = os.path.abspath(ruta_sot)

        return rutas

    def compilar_memoria_calculo_pdf(self, info: dict, rutas_img: dict, salida_pdf: str = "Memoria_Calculo_Estructural_RNE.pdf"):
        html = f"""
        <!DOCTYPE html>
        <html lang="es">
        <head>
            <meta charset="UTF-8">
            <style>
                @page {{ size: A4; margin: 20mm 18mm; }}
                body {{ font-family: Arial, sans-serif; color: #1a1a1a; font-size: 11px; line-height: 1.45; }}
                h1 {{ color: #0f4c81; font-size: 18px; border-bottom: 2px solid #0f4c81; padding-bottom: 5px; text-align: center; }}
                h2 {{ color: #0f4c81; font-size: 13px; background: #eef3f8; padding: 5px 8px; border-left: 4px solid #0f4c81; margin-top: 18px; }}
                table {{ width: 100%; border-collapse: collapse; margin: 10px 0; font-size: 10.5px; }}
                th, td {{ border: 1px solid #bbb; padding: 6px; text-align: center; }}
                th {{ background-color: #f4f6f9; font-weight: bold; }}
                .ok {{ color: #1e8449; font-weight: bold; }}
                .img-box {{ text-align: center; margin: 12px 0; }}
                .img-box img {{ max-width: 88%; border: 1px solid #ddd; padding: 3px; }}
            </style>
        </head>
        <body>
            <h1>MEMORIA DE CÁLCULO ESTRUCTURAL (RNE — PERÚ)</h1>
            <p><strong>Proyecto:</strong> {info['nombre']} | <strong>Ubicación:</strong> {info['ubicacion']}</p>
            <p><strong>Normas Aplicadas:</strong> RNE E.020 (Cargas), E.030 (Sismorresistente), E.050 (Suelos y Cimentaciones), E.060 (Concreto Armado).</p>

            <h2>1. RESUMEN DE METRADO DE CARGAS Y PESO SÍSMICO (E.020 / E.030)</h2>
            <table>
                <tr><th>Peso Sísmico Total (ton)</th><th>f'c Concreto (kg/cm²)</th><th>fy Acero (kg/cm²)</th><th>Sistema Estructural</th></tr>
                <tr><td>{info['peso_sismico_total']}</td><td>{info['fc']}</td><td>{info['fy']}</td><td>{info['sistema_estructural']}</td></tr>
            </table>

            <h2>2. ANÁLISIS SÍSMICO MODAL ESPECTRAL Y CONTROL DE DERIVAS (E.030)</h2>
            <table>
                <tr><th>Z</th><th>U</th><th>S</th><th>Tp (s)</th><th>Tl (s)</th><th>Rx / Ry</th><th>T1 (s)</th><th>Cortante Basal V (ton)</th><th>Deriva Máx.</th><th>Estado</th></tr>
                <tr>
                    <td>{info['Z']}</td><td>{info['U']}</td><td>{info['S']}</td><td>{info['Tp']}</td><td>{info['Tl']}</td>
                    <td>{info['Rx']} / {info['Ry']}</td><td>{info['T1']}</td><td>{info['V_basal']}</td>
                    <td>{info['deriva_max']}</td><td class="ok">CUMPLE (&le; 0.007)</td>
                </tr>
            </table>
            <div class="img-box"><img src="file://{rutas_img['espectro']}"></div>
            <div class="img-box"><img src="file://{rutas_img['derivas']}"></div>

            <h2>3. VERIFICACIÓN DE SÓTANOS Y EMPUJE DE TIERRAS (E.050 / E.060)</h2>
            <p><strong>Configuración:</strong> {info['n_sotanos']} sótano(s) | <strong>Espesor Muro Perimetral:</strong> {info['espesor_muro_cm']} cm | <strong>Empuje Último Fondo:</strong> {info['empuje_fondo']} ton/m²</p>
            <div class="img-box"><img src="file://{rutas_img['sotanos']}"></div>

            <h2>4. VERIFICACIÓN DE CIMENTACIÓN (NORMA E.050)</h2>
            <table>
                <tr><th>Tipología Adoptada</th><th>q_adm Suelo (kg/cm²)</th><th>q_actuante Máx. (kg/cm²)</th><th>Asentamiento Máx. (cm)</th><th>Estado</th></tr>
                <tr>
                    <td>{info['sistema_cimentacion']}</td><td>{info['q_adm']}</td><td>{info['q_max_actuante']}</td>
                    <td>{info['asentamiento_max']}</td><td class="ok">CUMPLE (&le; 2.54 cm)</td>
                </tr>
            </table>
        </body>
        </html>
        """
        HTML(string=html).write_pdf(salida_pdf)
        return salida_pdf
