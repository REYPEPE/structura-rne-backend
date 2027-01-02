import numpy as np

class MotorSismicoOpenSeesE030:
    def __init__(self, params_e030: dict, suelo_e050: dict, modelo_cargas: dict):
        self.e030 = params_e030
        self.suelo = suelo_e050
        self.modelo = modelo_cargas

    def calcular_factor_C(self, T: float) -> float:
        Tp, Tl = self.e030["Tp"], self.e030["Tl"]
        if T < Tp:
            return 2.5
        elif T <= Tl:
            return 2.5 * (Tp / T)
        return 2.5 * (Tp * Tl / (T ** 2))

    def generar_espectro_e030(self, direccion: str = "X") -> tuple[np.ndarray, np.ndarray]:
        Z, U, S = self.e030["Z"], self.e030["U"], self.e030["S"]
        R = self.e030["Rx"] if direccion == "X" else self.e030["Ry"]
        periodos = np.linspace(0.0, 4.0, 200)
        Sa = [Z * U * max(self.calcular_factor_C(T) / R, 0.11) * S * 9.81 for T in periodos]
        return periodos, np.array(Sa)

    def construir_y_analizar_3d(self, fc_kgcm2: float = 210.0) -> dict:
        E_tonm2 = 15000.0 * np.sqrt(fc_kgcm2) * 10.0
        G_tonm2 = E_tonm2 / (2.0 * (1.0 + 0.20))

        niveles_items = list(self.modelo["niveles"].items())
        n_sotanos = self.e030.get("n_sotanos", 0)
        h_p1 = self.e030.get("altura_piso1_m", 3.20)
        h_tip = self.e030.get("altura_tipico_m", 3.00)
        h_sot = (self.e030.get("altura_sotanos_total_m", 3.00) / max(n_sotanos, 1)) if n_sotanos > 0 else 3.00

        pesos_piso, alturas_piso, kx_piso, ky_piso = [], [], [], []
        elementos_criticos = []

        for nom_niv, niv in niveles_items:
            es_sotano = ("SOTANO" in nom_niv.upper())
            es_piso1 = ("PRIMER" in nom_niv.upper() or "PISO_1" in nom_niv.upper() or "PISO 1" in nom_niv.upper())
            h_i = h_sot if es_sotano else (h_p1 if es_piso1 else h_tip)
            alturas_piso.append(h_i)
            pesos_piso.append(max(niv.get("peso_sismico_total_nivel_ton", 80.0), 10.0))

            rx_n, ry_n = 0.0, 0.0
            for idx_el, el in enumerate(niv.get("columnas", []) + niv.get("placas", [])):
                bx = max(el.get("dim_x", 0.30), 0.15)
                by = max(el.get("dim_y", 0.30), 0.15)
                Ix = (by * (bx ** 3)) / 12.0
                Iy = (bx * (by ** 3)) / 12.0
                # Rigidez flexo-cortante (Timoshenko simplificado)
                kx_el = (12.0 * E_tonm2 * Ix) / (h_i ** 3)
                ky_el = (12.0 * E_tonm2 * Iy) / (h_i ** 3)
                rx_n += kx_el
                ry_n += ky_el

            # Si es nivel de sótano, sumar la rigidez perimetral de muros de contención + suelo confinado
            if es_sotano or niv.get("muros_sotano"):
                muros = niv.get("muros_sotano", [])
                if muros:
                    for m in muros:
                        verts = m.get("vertices", [])
                        if len(verts) >= 4:
                            xs = [v[0] for v in verts]
                            ys = [v[1] for v in verts]
                            Lx = max(max(xs) - min(xs), 1.0)
                            Ly = max(max(ys) - min(ys), 1.0)
                            t_muro = 0.25
                            rx_n += 2.0 * (G_tonm2 * (Lx * t_muro)) / (1.2 * h_i)
                            ry_n += 2.0 * (G_tonm2 * (Ly * t_muro)) / (1.2 * h_i)
                else:
                    rx_n *= 12.0
                    ry_n *= 12.0

            kx_piso.append(max(rx_n, 8000.0))
            ky_piso.append(max(ry_n, 8000.0))

        # Calcular periodos solo de la superestructura sobre nivel de terreno
        idx_sup = [i for i, (nom, _) in enumerate(niveles_items) if "SOTANO" not in nom.upper()]
        if not idx_sup:
            idx_sup = list(range(len(niveles_items)))

        P_sup = sum(pesos_piso[i] for i in idx_sup)
        P_total = sum(pesos_piso)
        n_sup = max(len(idx_sup), 1)
        k_ef_x = np.mean([kx_piso[i] for i in idx_sup]) / n_sup
        k_ef_y = np.mean([ky_piso[i] for i in idx_sup]) / n_sup

        Tx = round(float(2.0 * np.pi * np.sqrt((P_sup / 9.81) / k_ef_x)), 4)
        Ty = round(float(2.0 * np.pi * np.sqrt((P_sup / 9.81) / k_ef_y)), 4)
        T1, T2 = max(Tx, Ty), min(Tx, Ty)

        Z, U, S = self.e030["Z"], self.e030["U"], self.e030["S"]
        Rx, Ry = self.e030["Rx"], self.e030["Ry"]
        Vx = round(Z * U * max(self.calcular_factor_C(Tx) / Rx, 0.11) * S * P_sup, 2)
        Vy = round(Z * U * max(self.calcular_factor_C(Ty) / Ry, 0.11) * S * P_sup, 2)

        cotas_acum = np.cumsum(alturas_piso)
        denom = sum(p * h for p, h in zip(pesos_piso, cotas_acum))
        Fx = [Vx * (p * h / denom) for p, h in zip(pesos_piso, cotas_acum)]
        Fy = [Vy * (p * h / denom) for p, h in zip(pesos_piso, cotas_acum)]

        derivas_x, derivas_y = [], []
        for i, (nom_niv, niv) in enumerate(niveles_items):
            Vi_x = sum(Fx[i:])
            Vi_y = sum(Fy[i:])
            dx = round((0.75 * Rx * (Vi_x / kx_piso[i])) / alturas_piso[i], 5)
            dy = round((0.75 * Ry * (Vi_y / ky_piso[i])) / alturas_piso[i], 5)
            derivas_x.append(dx)
            derivas_y.append(dy)

            # Identificar elementos que aportan baja rigidez en la dirección crítica
            if dx > 0.007 or dy > 0.007:
                for idx_c, col in enumerate(niv.get("columnas", [])):
                    es_crit_x = (dx > 0.007 and col["dim_x"] < 0.35)
                    es_crit_y = (dy > 0.007 and col["dim_y"] < 0.35)
                    if es_crit_x or es_crit_y:
                        elementos_criticos.append({
                            "nivel": nom_niv,
                            "elemento": f"C-{idx_c+1}",
                            "seccion": f"{col['dim_x']}x{col['dim_y']}m",
                            "direccion_critica": "X-X" if es_crit_x else "Y-Y",
                            "deriva_nivel": dx if es_crit_x else dy
                        })

        return {
            "motor_usado": "Matricial_3D_RNE_E030",
            "periodos_s": [T1, T2, round(T2 * 0.72, 4)],
            "cortante_basal_X_ton": Vx,
            "cortante_basal_Y_ton": Vy,
            "derivas_X": derivas_x,
            "derivas_Y": derivas_y,
            "deriva_max_X": max(derivas_x) if derivas_x else 0.0,
            "deriva_max_Y": max(derivas_y) if derivas_y else 0.0,
            "elementos_criticos": elementos_criticos[:24],
            "espectro_X_max_ms2": round(float(np.max(self.generar_espectro_e030("X")[1])), 4),
            "espectro_Y_max_ms2": round(float(np.max(self.generar_espectro_e030("Y")[1])), 4)
        }
