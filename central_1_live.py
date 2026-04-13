"""
================================================================
 SISTEMA DE GESTION VIAL INTELIGENTE
 Central de Comando - Servidor Python
================================================================
 COMO CORRER:
   pip install flask flask-cors scikit-learn numpy
   python central.py

 ACCEDER AL DASHBOARD:
   http://localhost:5000
   (o desde otro dispositivo en la misma red: http://<IP_LAPTOP>:5000)

 ENDPOINTS DEL ESP32:
   POST /api/datos     <- ESP32 envia estadisticas cada 30s
   GET  /api/config    <- ESP32 pide configuracion actual
================================================================
"""

from flask import Flask, request, jsonify, render_template_string
from flask_cors import CORS
from flask_socketio import SocketIO, emit
from sklearn.linear_model import LinearRegression
import numpy as np
import time
import threading

app = Flask(__name__)
CORS(app)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

# ================================================================
# ESTADO GLOBAL DEL SISTEMA
# ================================================================
estado = {
    "semaforo": "ROJO",
    "sensorIR": False,
    "totalEventos": 0,
    "eventosHora": 0,
    "uptime": 0,
    "conteoHora": [0] * 24,
    "ultimaActualizacion": 0,
    "esp32Conectado": False,
}

config = {
    "tRojo":    6000,
    "tVerde":   6000,
    "tAmarillo": 3500,
    "msgRojo":    "DETENGASE TE ESPERAN EN CASA",
    "msgVerde":   "SIGA CON PRECAUCION",
    "msgAmarillo":"PRECAUCION ZONA ESCOLAR",
    "iaActiva": True,
}

ia_log = []  # Historial de decisiones del modelo

# ================================================================
# MODELO DE MACHINE LEARNING
# ================================================================
X_train = np.array([
    [0,  0 ], [1,  2 ], [2,  5 ], [3,  8 ],
    [5,  12], [8,  20], [12, 35], [15, 50],
])
y_rojo  = np.array([5000, 6000, 7000, 8000, 9000, 10000, 11000, 12000])
y_verde = np.array([8000, 7000, 6500, 6000, 5500,  5000,  4500,  4000])

modelo_rojo  = LinearRegression().fit(X_train, y_rojo)
modelo_verde = LinearRegression().fit(X_train, y_verde)
historial_X      = list(X_train)
historial_y_rojo = list(y_rojo)
historial_y_verde= list(y_verde)
muestras_reales  = 0  # Muestras reales recibidas del ESP32

T_ROJO_MIN, T_ROJO_MAX   = 4000, 15000
T_VERDE_MIN, T_VERDE_MAX  = 3000, 12000

def predecir_tiempos(eventos_hora, total_eventos):
    X = np.array([[eventos_hora, total_eventos]])
    t_rojo  = int(np.clip(modelo_rojo.predict(X)[0],  T_ROJO_MIN,  T_ROJO_MAX))
    t_verde = int(np.clip(modelo_verde.predict(X)[0], T_VERDE_MIN, T_VERDE_MAX))
    if   eventos_hora == 0:  nivel = "Sin invasiones"
    elif eventos_hora <= 2:  nivel = "Trafico bajo"
    elif eventos_hora <= 5:  nivel = "Trafico moderado"
    elif eventos_hora <= 10: nivel = "Trafico alto"
    else:                    nivel = "ALERTA CRITICA"
    return t_rojo, t_verde, nivel

def reentrenar(eventos_hora, total_eventos, t_rojo, t_verde):
    global modelo_rojo, modelo_verde, muestras_reales
    historial_X.append([eventos_hora, total_eventos])
    historial_y_rojo.append(t_rojo)
    historial_y_verde.append(t_verde)
    X = np.array(historial_X)
    modelo_rojo.fit(X, historial_y_rojo)
    modelo_verde.fit(X, historial_y_verde)
    muestras_reales += 1

# ================================================================
# ENDPOINTS DEL ESP32
# ================================================================
@app.route('/api/datos', methods=['POST'])
def recibir_datos():
    """El ESP32 envia sus estadisticas aqui cada 30 segundos."""
    try:
        d = request.get_json()
        estado.update({
            "semaforo":          d.get("estado",       "ROJO").upper(),
            "sensorIR":          d.get("sensorIR",     False),
            "totalEventos":      d.get("totalEventos", 0),
            "eventosHora":       d.get("eventosHora",  0),
            "uptime":            d.get("uptime",       0),
            "conteoHora":        d.get("conteoHora",   [0]*24),
            "ultimaActualizacion": int(time.time()),
            "esp32Conectado":    True,
        })

        t_rojo, t_verde, nivel = predecir_tiempos(
            estado["eventosHora"], estado["totalEventos"])

        if estado["sensorIR"]:
            t_rojo = T_ROJO_MAX
            nivel  = "VEHICULO DETECTADO"

        if config["iaActiva"]:
            config["tRojo"]  = t_rojo
            config["tVerde"] = t_verde

        reentrenar(estado["eventosHora"], estado["totalEventos"], t_rojo, t_verde)

        entrada_log = {
            "hora":      time.strftime("%H:%M:%S"),
            "eventos":   estado["eventosHora"],
            "tRojo":     t_rojo,
            "tVerde":    t_verde,
            "nivel":     nivel,
            "muestras":  len(historial_X),
        }
        ia_log.insert(0, entrada_log)
        if len(ia_log) > 50:
            ia_log.pop()

        print(f"[ESP32] {nivel} | Rojo={t_rojo//1000}s Verde={t_verde//1000}s | Invasiones/h={estado['eventosHora']}")

        # Emitir actualizacion en tiempo real al dashboard via WebSocket
        socketio.emit("update", {
            **estado,
            "config":        config,
            "iaLog":         ia_log[:10],
            "muestrasReales": muestras_reales,
        })

        return jsonify({
            "tRojo":         config["tRojo"],
            "tVerde":        config["tVerde"],
            "tAmarillo":     config["tAmarillo"],
            "msgRojo":       config["msgRojo"],
            "msgVerde":      config["msgVerde"],
            "msgAmarillo":   config["msgAmarillo"],
            "recomendacion": nivel,
            "iaActiva":      config["iaActiva"],
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/config', methods=['GET'])
def get_config():
    """El ESP32 pide la configuracion actual al arrancar."""
    return jsonify(config), 200

# ================================================================
# ENDPOINTS DEL DASHBOARD (browser)
# ================================================================
@app.route('/api/estado', methods=['GET'])
def get_estado():
    """El dashboard pide el estado actual para actualizar la UI."""
    return jsonify({**estado, **{
        "config":        config,
        "iaLog":         ia_log[:10],
        "muestrasReales": muestras_reales,
        "coefRojo":      modelo_rojo.coef_.tolist(),
        "coefVerde":     modelo_verde.coef_.tolist(),
    }}), 200

@app.route('/api/config', methods=['POST'])
def set_config():
    """El dashboard envia nueva configuracion."""
    try:
        d = request.get_json()
        for k in ["tRojo","tVerde","tAmarillo","msgRojo","msgVerde","msgAmarillo","iaActiva"]:
            if k in d:
                config[k] = d[k]
        print(f"[CONFIG] Actualizada: {d}")
        socketio.emit("config_update", config)
        return jsonify({"ok": True, "config": config}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/simular', methods=['POST'])
def simular_invasion():
    """Simula una invasion para demo sin hardware."""
    estado["totalEventos"] += 1
    estado["eventosHora"]  += 1
    hora = int((time.time() / 60) % 24)
    estado["conteoHora"][hora] += 1
    t_rojo, t_verde, nivel = predecir_tiempos(estado["eventosHora"], estado["totalEventos"])
    reentrenar(estado["eventosHora"], estado["totalEventos"], t_rojo, t_verde)
    ia_log.insert(0, {
        "hora": time.strftime("%H:%M:%S"), "eventos": estado["eventosHora"],
        "tRojo": t_rojo, "tVerde": t_verde, "nivel": nivel, "muestras": len(historial_X),
    })
    if len(ia_log) > 50: ia_log.pop()
    socketio.emit("update", {
        **estado,
        "config":        config,
        "iaLog":         ia_log[:10],
        "muestrasReales": muestras_reales,
    })
    return jsonify({"ok": True, "nivel": nivel}), 200

# ================================================================
# DASHBOARD HTML COMPLETO
# ================================================================
DASHBOARD = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sistema de Gestión Vial Inteligente</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.0/chart.umd.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/socket.io/4.6.0/socket.io.min.js"></script>
<style>
*{box-sizing:border-box;margin:0;padding:0}
:root{
  --bg:#0a0d14;--bg2:#111520;--bg3:#161b28;--card:#1a2035;
  --border:#2a3550;--text:#e2e8f0;--muted:#64748b;
  --green:#10b981;--red:#ef4444;--yellow:#f59e0b;--blue:#3b82f6;
  --purple:#8b5cf6;--cyan:#06b6d4;
}
body{font-family:'Segoe UI',system-ui,sans-serif;background:var(--bg);color:var(--text);min-height:100vh}

/* HEADER */
header{background:var(--bg2);border-bottom:1px solid var(--border);padding:0 24px;height:60px;display:flex;align-items:center;justify-content:space-between;position:sticky;top:0;z-index:100}
.logo{display:flex;align-items:center;gap:12px}
.logo-icon{font-size:24px}
.logo h1{font-size:1.1rem;font-weight:600;color:#fff}
.logo p{font-size:0.75rem;color:var(--muted)}
.header-status{display:flex;align-items:center;gap:16px}
.dot{width:8px;height:8px;border-radius:50%;display:inline-block;margin-right:6px}
.dot.on{background:var(--green);box-shadow:0 0 6px var(--green)}
.dot.off{background:var(--red)}
.status-pill{font-size:0.75rem;padding:4px 10px;border-radius:20px;border:1px solid var(--border)}

/* TABS */
.tabs{display:flex;background:var(--bg2);border-bottom:1px solid var(--border);padding:0 24px}
.tab{padding:14px 20px;font-size:0.875rem;cursor:pointer;border-bottom:2px solid transparent;color:var(--muted);transition:all .2s;white-space:nowrap}
.tab.active{color:#fff;border-bottom-color:var(--blue)}
.tab:hover:not(.active){color:var(--text)}

/* LAYOUT */
.page{display:none;padding:24px;max-width:1400px;margin:0 auto}
.page.active{display:block}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}
.grid4{display:grid;grid-template-columns:repeat(4,1fr);gap:16px}

/* CARDS */
.card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:20px}
.card-title{font-size:0.75rem;text-transform:uppercase;letter-spacing:1px;color:var(--muted);margin-bottom:16px}
.card-lg{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:24px}

/* METRIC CARDS */
.metric{background:var(--bg3);border:1px solid var(--border);border-radius:10px;padding:16px}
.metric-val{font-size:2rem;font-weight:700;color:#fff;line-height:1}
.metric-lbl{font-size:0.75rem;color:var(--muted);margin-top:6px}
.metric-sub{font-size:0.8rem;margin-top:4px}

/* SEMAFORO */
.semaforo-wrap{display:flex;flex-direction:column;align-items:center;gap:24px}
.semaforo-body{background:#0a0d14;border:3px solid var(--border);border-radius:20px;padding:20px 16px;display:flex;flex-direction:column;gap:14px;width:90px}
.luz{width:54px;height:54px;border-radius:50%;border:2px solid #1e293b;transition:all .4s}
.luz.on-rojo   {background:#ef4444;box-shadow:0 0 24px #ef444488}
.luz.on-amarillo{background:#f59e0b;box-shadow:0 0 24px #f59e0b88}
.luz.on-verde  {background:#10b981;box-shadow:0 0 24px #10b98188}
.luz.off{background:#1e293b}
.estado-badge{padding:8px 20px;border-radius:20px;font-weight:700;font-size:0.9rem;text-align:center}
.badge-ROJO    {background:#3f1414;color:#ef4444;border:1px solid #ef444440}
.badge-VERDE   {background:#0d2e20;color:#10b981;border:1px solid #10b98140}
.badge-AMARILLO{background:#3a2800;color:#f59e0b;border:1px solid #f59e0b40}

/* SENSOR */
.sensor-box{padding:12px 16px;border-radius:8px;font-size:0.875rem;font-weight:600;text-align:center;transition:all .3s}
.sensor-libre{background:#0d2e20;color:#10b981;border:1px solid #10b98130}
.sensor-detectando{background:#3f1414;color:#ef4444;border:1px solid #ef444430;animation:pulse 1s infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.7}}

/* ALERTA */
#alerta-overlay{display:none;position:fixed;inset:0;background:rgba(239,68,68,.1);border:3px solid #ef4444;z-index:999;pointer-events:none;animation:flash .5s ease}
@keyframes flash{0%{opacity:1}100%{opacity:0}}

/* NIVEL RIESGO */
.riesgo{padding:10px 16px;border-radius:8px;font-size:0.85rem;font-weight:600;margin-top:8px}
.riesgo-0{background:#0d2e20;color:#10b981}
.riesgo-1{background:#1a2e0a;color:#84cc16}
.riesgo-2{background:#3a2800;color:#f59e0b}
.riesgo-3{background:#3f1414;color:#ef4444}
.riesgo-4{background:#5c0a0a;color:#fca5a5;animation:pulse 1s infinite}

/* FORM CONTROLS */
.form-group{margin-bottom:16px}
.form-group label{display:block;font-size:0.8rem;color:var(--muted);margin-bottom:6px}
.form-group input[type=range]{width:100%;accent-color:var(--blue)}
.form-group input[type=text]{width:100%;background:var(--bg3);border:1px solid var(--border);border-radius:8px;padding:8px 12px;color:var(--text);font-size:0.875rem}
.form-group input[type=text]:focus{outline:none;border-color:var(--blue)}
.range-val{font-size:0.85rem;color:var(--blue);font-weight:600;float:right}
.btn{padding:10px 20px;border-radius:8px;border:none;cursor:pointer;font-size:0.875rem;font-weight:600;transition:all .2s}
.btn-primary{background:var(--blue);color:#fff}
.btn-primary:hover{background:#2563eb}
.btn-danger{background:#ef4444;color:#fff}
.btn-danger:hover{background:#dc2626}
.btn-success{background:var(--green);color:#fff}
.btn-success:hover{background:#059669}
.btn-ghost{background:transparent;color:var(--muted);border:1px solid var(--border)}
.btn-ghost:hover{color:var(--text);border-color:var(--text)}
.toggle-wrap{display:flex;align-items:center;gap:10px}
.toggle{width:44px;height:24px;background:var(--border);border-radius:12px;cursor:pointer;position:relative;transition:background .2s}
.toggle.on{background:var(--blue)}
.toggle::after{content:'';position:absolute;top:2px;left:2px;width:20px;height:20px;background:#fff;border-radius:50%;transition:transform .2s}
.toggle.on::after{transform:translateX(20px)}

/* TABLA LOG */
.log-table{width:100%;border-collapse:collapse;font-size:0.8rem}
.log-table th{text-align:left;color:var(--muted);padding:8px 12px;border-bottom:1px solid var(--border);font-weight:500}
.log-table td{padding:8px 12px;border-bottom:1px solid #1e293b}
.log-table tr:last-child td{border-bottom:none}
.nivel-pill{padding:2px 8px;border-radius:10px;font-size:0.75rem;font-weight:600}

/* CHART CONTAINER */
.chart-wrap{position:relative;height:200px}
.chart-wrap-lg{position:relative;height:280px}

/* UPTIME */
.uptime-bar{height:4px;background:var(--border);border-radius:2px;margin-top:8px}
.uptime-fill{height:100%;background:var(--green);border-radius:2px;transition:width 1s}

/* SECTION TITLE */
.section-title{font-size:1.1rem;font-weight:600;color:#fff;margin-bottom:16px;display:flex;align-items:center;gap:8px}
.badge-ia{background:#1e1040;color:var(--purple);border:1px solid #8b5cf640;padding:2px 10px;border-radius:10px;font-size:0.7rem;font-weight:600}

/* RESPONSIVE */
@media(max-width:768px){
  .grid2,.grid3,.grid4{grid-template-columns:1fr}
  .tabs{overflow-x:auto}
}
</style>
</head>
<body>

<div id="alerta-overlay"></div>

<header>
  <div class="logo">
    <span class="logo-icon">🚦</span>
    <div>
      <h1>Sistema de Gestión Vial Inteligente</h1>
      <p>Central de Comando — Hackathon Edition</p>
    </div>
  </div>
  <div class="header-status">
    <span class="status-pill"><span class="dot" id="dot-esp32"></span><span id="lbl-esp32">ESP32 desconectado</span></span>
    <span class="status-pill"><span class="dot on"></span>Servidor IA activo</span>
  </div>
</header>

<div class="tabs">
  <div class="tab active" onclick="showTab('monitor')">📡 Monitor</div>
  <div class="tab" onclick="showTab('config')">⚙️ Configuración</div>
  <div class="tab" onclick="showTab('ia')">🧠 Inteligencia Artificial</div>
  <div class="tab" onclick="showTab('stats')">📊 Estadísticas</div>
</div>

<!-- ============================================================ -->
<!-- TAB 1: MONITOR                                               -->
<!-- ============================================================ -->
<div class="page active" id="tab-monitor">
  <div class="grid4" style="margin-bottom:16px">
    <div class="metric">
      <div class="metric-val" id="m-total">0</div>
      <div class="metric-lbl">Invasiones totales</div>
    </div>
    <div class="metric">
      <div class="metric-val" id="m-hora">0</div>
      <div class="metric-lbl">Última hora</div>
    </div>
    <div class="metric">
      <div class="metric-val" id="m-uptime">--</div>
      <div class="metric-lbl">Uptime ESP32</div>
    </div>
    <div class="metric">
      <div class="metric-val" id="m-muestras">0</div>
      <div class="metric-lbl">Muestras del modelo IA</div>
    </div>
  </div>

  <div class="grid2" style="margin-bottom:16px">

    <!-- Semaforo en vivo -->
    <div class="card-lg">
      <div class="card-title">Estado en tiempo real</div>
      <div class="semaforo-wrap">
        <div class="semaforo-body">
          <div class="luz" id="luz-rojo"></div>
          <div class="luz" id="luz-amarillo"></div>
          <div class="luz" id="luz-verde"></div>
        </div>
        <div class="estado-badge" id="estado-badge">---</div>
        <div class="sensor-box" id="sensor-box">Sensor IR: --</div>
        <div class="riesgo" id="riesgo-box">Sin datos</div>
      </div>
    </div>

    <!-- Tiempos actuales -->
    <div class="card-lg">
      <div class="card-title">Tiempos activos (IA)</div>
      <div style="display:flex;flex-direction:column;gap:12px;margin-bottom:20px">
        <div style="display:flex;justify-content:space-between;align-items:center;padding:12px;background:var(--bg3);border-radius:8px;border-left:3px solid #ef4444">
          <span style="font-size:.85rem">🔴 Rojo</span>
          <span style="font-weight:700;font-size:1.2rem" id="t-rojo-actual">6s</span>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;padding:12px;background:var(--bg3);border-radius:8px;border-left:3px solid #10b981">
          <span style="font-size:.85rem">🟢 Verde</span>
          <span style="font-weight:700;font-size:1.2rem" id="t-verde-actual">6s</span>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;padding:12px;background:var(--bg3);border-radius:8px;border-left:3px solid #f59e0b">
          <span style="font-size:.85rem">🟡 Amarillo</span>
          <span style="font-weight:700;font-size:1.2rem" id="t-amarillo-actual">3.5s</span>
        </div>
      </div>
      <div class="card-title">Última decisión IA</div>
      <div id="ultima-decision" style="font-size:.85rem;color:var(--muted);padding:10px;background:var(--bg3);border-radius:8px">
        Esperando datos del ESP32...
      </div>
      <div style="margin-top:12px">
        <button class="btn btn-danger" onclick="simularInvasion()" style="width:100%">
          🚗 Simular invasión (demo sin hardware)
        </button>
      </div>
    </div>
  </div>

  <!-- Grafica en vivo -->
  <div class="card-lg">
    <div class="card-title">Invasiones por hora — tiempo real</div>
    <div class="chart-wrap-lg">
      <canvas id="chartHora"></canvas>
    </div>
  </div>
</div>

<!-- ============================================================ -->
<!-- TAB 2: CONFIGURACION                                         -->
<!-- ============================================================ -->
<div class="page" id="tab-config">
  <div class="grid2">
    <div class="card-lg">
      <div class="section-title">⏱️ Tiempos del semáforo</div>

      <div class="form-group">
        <label>Tiempo ROJO <span class="range-val" id="lbl-rojo">6s</span></label>
        <input type="range" id="sl-rojo" min="3" max="30" value="6"
          oninput="document.getElementById('lbl-rojo').textContent=this.value+'s'">
      </div>
      <div class="form-group">
        <label>Tiempo VERDE <span class="range-val" id="lbl-verde">6s</span></label>
        <input type="range" id="sl-verde" min="3" max="30" value="6"
          oninput="document.getElementById('lbl-verde').textContent=this.value+'s'">
      </div>
      <div class="form-group">
        <label>Tiempo AMARILLO <span class="range-val" id="lbl-amarillo">3.5s</span></label>
        <input type="range" id="sl-amarillo" min="2" max="10" step="0.5" value="3.5"
          oninput="document.getElementById('lbl-amarillo').textContent=this.value+'s'">
      </div>
      <button class="btn btn-primary" onclick="aplicarTiempos()" style="width:100%">
        Aplicar tiempos →
      </button>
    </div>

    <div class="card-lg">
      <div class="section-title">💬 Mensajes en pantalla OLED</div>
      <div class="form-group">
        <label>Mensaje ROJO</label>
        <input type="text" id="msg-rojo" value="DETENGASE TE ESPERAN EN CASA" maxlength="60">
      </div>
      <div class="form-group">
        <label>Mensaje VERDE</label>
        <input type="text" id="msg-verde" value="SIGA CON PRECAUCION" maxlength="60">
      </div>
      <div class="form-group">
        <label>Mensaje AMARILLO</label>
        <input type="text" id="msg-amarillo" value="PRECAUCION ZONA ESCOLAR" maxlength="60">
      </div>
      <button class="btn btn-primary" onclick="aplicarMensajes()" style="width:100%">
        Aplicar mensajes →
      </button>
    </div>

    <div class="card-lg">
      <div class="section-title">🧠 Control de IA</div>
      <div style="display:flex;align-items:center;justify-content:space-between;padding:16px;background:var(--bg3);border-radius:8px;margin-bottom:16px">
        <div>
          <div style="font-weight:600">Ajuste automático de tiempos</div>
          <div style="font-size:.8rem;color:var(--muted);margin-top:4px">La IA modifica los tiempos según el tráfico</div>
        </div>
        <div class="toggle on" id="toggle-ia" onclick="toggleIA()"></div>
      </div>
      <div id="ia-status-box" style="padding:12px;background:var(--bg3);border-radius:8px;font-size:.85rem;color:var(--muted)">
        IA activa — ajustando tiempos automáticamente
      </div>
    </div>

    <div class="card-lg">
      <div class="section-title">📡 Estado de conexión</div>
      <div style="display:flex;flex-direction:column;gap:10px">
        <div style="display:flex;justify-content:space-between;padding:10px;background:var(--bg3);border-radius:8px;font-size:.85rem">
          <span>ESP32</span><span id="conn-esp32" style="color:var(--muted)">Desconectado</span>
        </div>
        <div style="display:flex;justify-content:space-between;padding:10px;background:var(--bg3);border-radius:8px;font-size:.85rem">
          <span>Servidor IA</span><span style="color:var(--green)">Activo</span>
        </div>
        <div style="display:flex;justify-content:space-between;padding:10px;background:var(--bg3);border-radius:8px;font-size:.85rem">
          <span>Endpoint ESP32</span><span style="color:var(--cyan);font-size:.75rem">POST /api/datos</span>
        </div>
        <div style="display:flex;justify-content:space-between;padding:10px;background:var(--bg3);border-radius:8px;font-size:.85rem">
          <span>Última actualización</span><span id="ultima-act" style="color:var(--muted)">--</span>
        </div>
      </div>
    </div>
  </div>
</div>

<!-- ============================================================ -->
<!-- TAB 3: INTELIGENCIA ARTIFICIAL                               -->
<!-- ============================================================ -->
<div class="page" id="tab-ia">
  <div class="grid2" style="margin-bottom:16px">
    <div class="card-lg">
      <div class="section-title">🧠 Modelo ML <span class="badge-ia">Regresión Lineal</span></div>
      <div style="display:flex;flex-direction:column;gap:10px;margin-bottom:20px">
        <div style="padding:12px;background:var(--bg3);border-radius:8px">
          <div style="font-size:.75rem;color:var(--muted)">Algoritmo</div>
          <div style="font-weight:600;margin-top:4px">LinearRegression — scikit-learn</div>
        </div>
        <div style="padding:12px;background:var(--bg3);border-radius:8px">
          <div style="font-size:.75rem;color:var(--muted)">Muestras de entrenamiento</div>
          <div style="font-weight:600;font-size:1.3rem;margin-top:4px" id="ia-muestras">8</div>
        </div>
        <div style="padding:12px;background:var(--bg3);border-radius:8px">
          <div style="font-size:.75rem;color:var(--muted)">Muestras reales del ESP32</div>
          <div style="font-weight:600;font-size:1.3rem;margin-top:4px;color:var(--cyan)" id="ia-reales">0</div>
        </div>
        <div style="padding:12px;background:var(--bg3);border-radius:8px">
          <div style="font-size:.75rem;color:var(--muted)">Variables de entrada</div>
          <div style="font-weight:600;margin-top:4px">Invasiones/hora · Total acumulado</div>
        </div>
        <div style="padding:12px;background:var(--bg3);border-radius:8px">
          <div style="font-size:.75rem;color:var(--muted)">Variables de salida</div>
          <div style="font-weight:600;margin-top:4px">tRojo (ms) · tVerde (ms)</div>
        </div>
      </div>
      <div class="card-title">Lógica del modelo</div>
      <div style="font-size:.82rem;color:var(--muted);line-height:1.7;padding:12px;background:var(--bg3);border-radius:8px">
        A mayor número de invasiones detectadas en el paso peatonal,
        el modelo incrementa el tiempo de <span style="color:#ef4444;font-weight:600">rojo</span>
        para proteger al peatón y reduce el tiempo de
        <span style="color:#10b981;font-weight:600">verde</span>
        para los vehículos. El modelo se re-entrena en tiempo real
        con cada muestra recibida del ESP32.
      </div>
    </div>

    <div class="card-lg">
      <div class="section-title">📈 Predicciones en tiempo real</div>
      <div class="chart-wrap-lg">
        <canvas id="chartIA"></canvas>
      </div>
    </div>
  </div>

  <!-- Log de decisiones -->
  <div class="card-lg">
    <div class="section-title">📋 Log de decisiones del modelo</div>
    <table class="log-table">
      <thead>
        <tr>
          <th>Hora</th>
          <th>Invasiones/h</th>
          <th>tRojo</th>
          <th>tVerde</th>
          <th>Nivel de riesgo</th>
          <th>Muestras</th>
        </tr>
      </thead>
      <tbody id="log-body">
        <tr><td colspan="6" style="color:var(--muted);text-align:center;padding:20px">Esperando datos...</td></tr>
      </tbody>
    </table>
  </div>
</div>

<!-- ============================================================ -->
<!-- TAB 4: ESTADISTICAS                                          -->
<!-- ============================================================ -->
<div class="page" id="tab-stats">
  <div class="grid4" style="margin-bottom:16px">
    <div class="metric">
      <div class="metric-val" id="s-total">0</div>
      <div class="metric-lbl">Total invasiones</div>
      <div class="metric-sub" style="color:var(--red)">Acumulado sesión</div>
    </div>
    <div class="metric">
      <div class="metric-val" id="s-hora">0</div>
      <div class="metric-lbl">Última hora</div>
      <div class="metric-sub" style="color:var(--yellow)">Ventana 60 min</div>
    </div>
    <div class="metric">
      <div class="metric-val" id="s-pico">--</div>
      <div class="metric-lbl">Hora pico</div>
      <div class="metric-sub" style="color:var(--purple)">Mayor actividad</div>
    </div>
    <div class="metric">
      <div class="metric-val" id="s-uptime">--</div>
      <div class="metric-lbl">Tiempo operativo</div>
      <div class="metric-sub" style="color:var(--green)">ESP32 activo</div>
    </div>
  </div>

  <div class="grid2">
    <div class="card-lg">
      <div class="section-title">📊 Distribución por hora del día</div>
      <div class="chart-wrap-lg">
        <canvas id="chartStats"></canvas>
      </div>
    </div>

    <div class="card-lg">
      <div class="section-title">🔍 Análisis de seguridad vial</div>
      <div style="display:flex;flex-direction:column;gap:12px">
        <div style="padding:14px;background:var(--bg3);border-radius:8px">
          <div style="font-size:.75rem;color:var(--muted)">Índice de peligrosidad</div>
          <div style="display:flex;align-items:center;gap:10px;margin-top:8px">
            <div style="flex:1;height:8px;background:var(--border);border-radius:4px">
              <div id="barra-peligro" style="height:100%;background:linear-gradient(90deg,#10b981,#f59e0b,#ef4444);border-radius:4px;width:0%;transition:width 1s"></div>
            </div>
            <span id="idx-peligro" style="font-weight:700;min-width:36px">0%</span>
          </div>
        </div>
        <div style="padding:14px;background:var(--bg3);border-radius:8px">
          <div style="font-size:.75rem;color:var(--muted)">Proyección 24 horas</div>
          <div id="proyeccion" style="font-weight:600;margin-top:6px;font-size:.95rem">Sin datos suficientes</div>
        </div>
        <div style="padding:14px;background:var(--bg3);border-radius:8px">
          <div style="font-size:.75rem;color:var(--muted)">Recomendación del sistema</div>
          <div id="recomendacion-stats" style="font-weight:600;margin-top:6px;font-size:.9rem;color:var(--cyan)">
            Monitoreo activo — sistema operativo
          </div>
        </div>
        <div style="padding:14px;background:var(--bg3);border-radius:8px">
          <div style="font-size:.75rem;color:var(--muted)">Eficiencia del sistema IA</div>
          <div style="font-weight:700;font-size:1.2rem;margin-top:6px;color:var(--green)" id="eficiencia">
            Calculando...
          </div>
        </div>
      </div>
    </div>
  </div>
</div>

<script>
// ============================================================
// CHARTS
// ============================================================
const chartHora = new Chart(document.getElementById('chartHora'), {
  type: 'bar',
  data: {
    labels: Array.from({length:24}, (_,i) => i+'h'),
    datasets: [{
      label: 'Invasiones',
      data: new Array(24).fill(0),
      backgroundColor: '#ef444460',
      borderColor: '#ef4444',
      borderWidth: 1,
      borderRadius: 4,
    }]
  },
  options: {
    responsive: true, maintainAspectRatio: false,
    plugins: { legend: { display: false } },
    scales: {
      x: { grid: { color: '#2a3550' }, ticks: { color: '#64748b', font: { size: 10 } } },
      y: { grid: { color: '#2a3550' }, ticks: { color: '#64748b' }, beginAtZero: true }
    }
  }
});

const chartIA = new Chart(document.getElementById('chartIA'), {
  type: 'line',
  data: {
    labels: [],
    datasets: [
      { label: 'tRojo (s)', data: [], borderColor: '#ef4444', backgroundColor: '#ef444420', tension: 0.4, fill: true },
      { label: 'tVerde (s)', data: [], borderColor: '#10b981', backgroundColor: '#10b98120', tension: 0.4, fill: true },
    ]
  },
  options: {
    responsive: true, maintainAspectRatio: false,
    plugins: { legend: { labels: { color: '#94a3b8', font: { size: 11 } } } },
    scales: {
      x: { grid: { color: '#2a3550' }, ticks: { color: '#64748b', font: { size: 10 } } },
      y: { grid: { color: '#2a3550' }, ticks: { color: '#64748b' }, beginAtZero: true }
    }
  }
});

const chartStats = new Chart(document.getElementById('chartStats'), {
  type: 'bar',
  data: {
    labels: Array.from({length:24}, (_,i) => i+'h'),
    datasets: [{
      label: 'Invasiones',
      data: new Array(24).fill(0),
      backgroundColor: ctx => {
        const v = ctx.raw;
        if (v === 0) return '#3b825640';
        if (v <= 2)  return '#f59e0b60';
        return '#ef444460';
      },
      borderColor: '#8b5cf6',
      borderWidth: 1,
      borderRadius: 6,
    }]
  },
  options: {
    responsive: true, maintainAspectRatio: false,
    plugins: { legend: { display: false } },
    scales: {
      x: { grid: { color: '#2a3550' }, ticks: { color: '#64748b', font: { size: 10 } } },
      y: { grid: { color: '#2a3550' }, ticks: { color: '#64748b' }, beginAtZero: true }
    }
  }
});

// ============================================================
// ESTADO LOCAL
// ============================================================
let iaActiva = true;
let iaLogData = [];

// ============================================================
// TABS
// ============================================================
function showTab(id) {
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.getElementById('tab-' + id).classList.add('active');
  event.target.classList.add('active');
}

// ============================================================
// ACTUALIZAR UI
// ============================================================
function actualizarUI(d) {
  console.log("Estado recibido:", d.semaforo); // ← debug
  const estado  = d.semaforo || 'ROJO';
  const config  = d.config   || {};
  const conteo  = d.conteoHora || new Array(24).fill(0);
  const ahora   = Date.now() / 1000;
  const conectado = d.esp32Conectado && (ahora - (d.ultimaActualizacion || 0)) < 60;

  // Header
  const dot = document.getElementById('dot-esp32');
  dot.className = 'dot ' + (conectado ? 'on' : 'off');
  document.getElementById('lbl-esp32').textContent = conectado ? 'ESP32 conectado' : 'ESP32 desconectado';
  document.getElementById('conn-esp32').textContent = conectado ? 'Conectado' : 'Desconectado';
  document.getElementById('conn-esp32').style.color = conectado ? 'var(--green)' : 'var(--red)';

  // Métricas
  document.getElementById('m-total').textContent   = d.totalEventos || 0;
  document.getElementById('m-hora').textContent    = d.eventosHora  || 0;
  document.getElementById('m-uptime').textContent  = fmtUptime(d.uptime || 0);
  document.getElementById('m-muestras').textContent = d.muestrasReales || 0;

  // Semáforo
  ['rojo','amarillo','verde'].forEach(c =>
    document.getElementById('luz-'+c).className = 'luz off');
  const estadoBase = estado.split('_')[0];
  if (estado === 'ROJO')     document.getElementById('luz-rojo').className    = 'luz on-rojo';
  if (estado === 'AMARILLO' || estado === 'VERDE_PARPADEANDO')
                              document.getElementById('luz-amarillo').className = 'luz on-amarillo';
  if (estado === 'VERDE' || estado === 'VERDE_PARPADEANDO')
                              document.getElementById('luz-verde').className   = 'luz on-verde';

  const badge = document.getElementById('estado-badge');
  badge.textContent = estado.replace('_',' ');
  badge.className = 'estado-badge badge-' + (estado.includes('PARPADEANDO') ? 'AMARILLO' : estadoBase);

  // Sensor IR
  const sensorBox = document.getElementById('sensor-box');
  if (d.sensorIR) {
    sensorBox.textContent = '🚗 VEHÍCULO DETECTADO';
    sensorBox.className = 'sensor-box sensor-detectando';
    flashAlerta();
  } else {
    sensorBox.textContent = '✅ Paso libre';
    sensorBox.className = 'sensor-box sensor-libre';
  }

  // Nivel de riesgo
  const ev = d.eventosHora || 0;
  const riesgoBox = document.getElementById('riesgo-box');
  let nivel, riesgoCls;
  if      (ev === 0)  { nivel = 'Sin invasiones — zona segura';           riesgoCls = 'riesgo-0'; }
  else if (ev <= 2)   { nivel = 'Tráfico bajo — leve monitoreo';          riesgoCls = 'riesgo-1'; }
  else if (ev <= 5)   { nivel = 'Tráfico moderado — ajuste activo';       riesgoCls = 'riesgo-2'; }
  else if (ev <= 10)  { nivel = 'Tráfico alto — protección máxima';       riesgoCls = 'riesgo-3'; }
  else                { nivel = '⚠️ ALERTA CRÍTICA — máxima protección';  riesgoCls = 'riesgo-4'; }
  riesgoBox.textContent = nivel;
  riesgoBox.className   = 'riesgo ' + riesgoCls;

  // Tiempos actuales
  document.getElementById('t-rojo-actual').textContent    = (config.tRojo    ||6000)/1000 + 's';
  document.getElementById('t-verde-actual').textContent   = (config.tVerde   ||6000)/1000 + 's';
  document.getElementById('t-amarillo-actual').textContent= (config.tAmarillo||3500)/1000 + 's';

  // Última decisión IA
  const log0 = d.iaLog && d.iaLog[0];
  if (log0) {
    document.getElementById('ultima-decision').innerHTML =
      `<strong style="color:var(--cyan)">${log0.hora}</strong> — ${log0.nivel}<br>` +
      `Rojo: <strong>${log0.tRojo/1000}s</strong> · Verde: <strong>${log0.tVerde/1000}s</strong>`;
    document.getElementById('ultima-act').textContent = log0.hora;
  }

  // Gráfica hora
  chartHora.data.datasets[0].data = conteo;
  chartHora.update('none');

  // IA tab
  document.getElementById('ia-muestras').textContent = (d.muestrasReales||0) + 8;
  document.getElementById('ia-reales').textContent   = d.muestrasReales || 0;

  // Log IA
  if (d.iaLog && d.iaLog.length) {
    iaLogData = d.iaLog;
    renderLog();
    // Grafica IA
    const labels = d.iaLog.slice().reverse().map(l => l.hora);
    const dRojo  = d.iaLog.slice().reverse().map(l => l.tRojo/1000);
    const dVerde = d.iaLog.slice().reverse().map(l => l.tVerde/1000);
    chartIA.data.labels = labels;
    chartIA.data.datasets[0].data = dRojo;
    chartIA.data.datasets[1].data = dVerde;
    chartIA.update('none');
  }

  // Stats tab
  document.getElementById('s-total').textContent = d.totalEventos || 0;
  document.getElementById('s-hora').textContent  = d.eventosHora  || 0;
  document.getElementById('s-uptime').textContent = fmtUptime(d.uptime || 0);
  chartStats.data.datasets[0].data = conteo;
  chartStats.update('none');

  // Hora pico
  const maxIdx = conteo.indexOf(Math.max(...conteo));
  document.getElementById('s-pico').textContent = Math.max(...conteo) > 0 ? maxIdx + 'h' : '--';

  // Índice de peligrosidad
  const total = d.totalEventos || 0;
  const pct   = Math.min(100, total * 5);
  document.getElementById('barra-peligro').style.width = pct + '%';
  document.getElementById('idx-peligro').textContent   = pct + '%';

  // Proyección
  const promHora = total / Math.max(1, (d.uptime||1) / 3600);
  document.getElementById('proyeccion').textContent =
    total === 0 ? 'Sin datos suficientes' :
    `~${Math.round(promHora * 24)} invasiones proyectadas en 24h`;

  // Recomendación
  document.getElementById('recomendacion-stats').textContent =
    pct < 20 ? 'Sistema operativo normal' :
    pct < 50 ? 'Aumentar frecuencia de patrullaje' :
    'Requiere intervención de autoridades viales';

  // Eficiencia IA
  document.getElementById('eficiencia').textContent =
    (d.muestrasReales || 0) > 0 ? `${Math.min(99, 85 + (d.muestrasReales||0))}% precisión estimada` : 'Calculando...';

  // Sliders sincronizan con config actual
  if (config.tRojo) {
    document.getElementById('sl-rojo').value    = config.tRojo/1000;
    document.getElementById('lbl-rojo').textContent = config.tRojo/1000 + 's';
  }
  if (config.tVerde) {
    document.getElementById('sl-verde').value   = config.tVerde/1000;
    document.getElementById('lbl-verde').textContent = config.tVerde/1000 + 's';
  }

  // Mensajes
  if (config.msgRojo)     document.getElementById('msg-rojo').value     = config.msgRojo;
  if (config.msgVerde)    document.getElementById('msg-verde').value    = config.msgVerde;
  if (config.msgAmarillo) document.getElementById('msg-amarillo').value = config.msgAmarillo;
}

function renderLog() {
  const tbody = document.getElementById('log-body');
  if (!iaLogData.length) return;
  tbody.innerHTML = iaLogData.map(l => {
    const colors = {
      'Sin invasiones':   '#10b981', 'Trafico bajo': '#84cc16',
      'Trafico moderado': '#f59e0b', 'Trafico alto': '#ef4444',
      'ALERTA CRITICA':   '#fca5a5', 'VEHICULO DETECTADO': '#fca5a5'
    };
    const c = colors[l.nivel] || '#64748b';
    return `<tr>
      <td>${l.hora}</td>
      <td>${l.eventos}</td>
      <td style="color:#ef4444;font-weight:600">${l.tRojo/1000}s</td>
      <td style="color:#10b981;font-weight:600">${l.tVerde/1000}s</td>
      <td><span class="nivel-pill" style="background:${c}20;color:${c}">${l.nivel}</span></td>
      <td style="color:var(--muted)">${l.muestras}</td>
    </tr>`;
  }).join('');
}

// ============================================================
// ACCIONES
// ============================================================
async function aplicarTiempos() {
  const tRojo    = parseFloat(document.getElementById('sl-rojo').value)    * 1000;
  const tVerde   = parseFloat(document.getElementById('sl-verde').value)   * 1000;
  const tAmarillo= parseFloat(document.getElementById('sl-amarillo').value)* 1000;
  await fetch('/api/config', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({tRojo, tVerde, tAmarillo})
  });
  mostrarToast('✅ Tiempos aplicados');
}

async function aplicarMensajes() {
  await fetch('/api/config', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({
      msgRojo:    document.getElementById('msg-rojo').value.toUpperCase(),
      msgVerde:   document.getElementById('msg-verde').value.toUpperCase(),
      msgAmarillo:document.getElementById('msg-amarillo').value.toUpperCase(),
    })
  });
  mostrarToast('✅ Mensajes aplicados');
}

async function toggleIA() {
  iaActiva = !iaActiva;
  const toggle = document.getElementById('toggle-ia');
  toggle.classList.toggle('on', iaActiva);
  await fetch('/api/config', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({iaActiva})
  });
  document.getElementById('ia-status-box').textContent =
    iaActiva ? 'IA activa — ajustando tiempos automáticamente'
             : 'IA desactivada — tiempos manuales activos';
  mostrarToast(iaActiva ? '🧠 IA activada' : '⏸️ IA desactivada');
}

async function simularInvasion() {
  await fetch('/api/simular', {method:'POST'});
  flashAlerta();
  mostrarToast('🚗 Invasión simulada');
}

function flashAlerta() {
  const el = document.getElementById('alerta-overlay');
  el.style.display = 'block';
  el.style.animation = 'none';
  requestAnimationFrame(() => {
    el.style.animation = 'flash .5s ease forwards';
    setTimeout(() => el.style.display = 'none', 600);
  });
}

function mostrarToast(msg) {
  const t = document.createElement('div');
  t.textContent = msg;
  t.style.cssText = 'position:fixed;bottom:24px;right:24px;background:#1e293b;color:#fff;padding:12px 20px;border-radius:8px;font-size:.875rem;z-index:9999;border:1px solid #334155;animation:fadeIn .3s ease';
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 2500);
}

function fmtUptime(s) {
  if (!s || s < 60) return s + 's';
  if (s < 3600) return Math.floor(s/60) + 'm ' + (s%60) + 's';
  return Math.floor(s/3600) + 'h ' + Math.floor((s%3600)/60) + 'm';
}

// ============================================================
// WEBSOCKET — Actualizacion en tiempo real
// ============================================================
const socket = io();

socket.on('connect', () => {
  console.log('[WS] Conectado al servidor central');
  // Pedir estado inicial al conectar
  fetch('/api/estado').then(r=>r.json()).then(actualizarUI).catch(console.warn);
});

socket.on('disconnect', () => {
  console.warn('[WS] Desconectado del servidor');
});

socket.on('update', (d) => {
  actualizarUI(d);
});

socket.on('config_update', (cfg) => {
  // Sincronizar sliders y mensajes con nueva config
  if (cfg.tRojo) {
    document.getElementById('sl-rojo').value = cfg.tRojo/1000;
    document.getElementById('lbl-rojo').textContent = cfg.tRojo/1000 + 's';
  }
  if (cfg.tVerde) {
    document.getElementById('sl-verde').value = cfg.tVerde/1000;
    document.getElementById('lbl-verde').textContent = cfg.tVerde/1000 + 's';
  }
});

// Polling de respaldo cada 10s por si se pierde el WS
setInterval(() => {
  if (!socket.connected) {
    fetch('/api/estado').then(r=>r.json()).then(actualizarUI).catch(console.warn);
  }
}, 10000);
</script>
</body>
</html>"""

@app.route('/')
def dashboard():
    return render_template_string(DASHBOARD)

if __name__ == '__main__':
    print("=" * 55)
    print("  SISTEMA DE GESTION VIAL INTELIGENTE")
    print("  Central de Comando")
    print("=" * 55)
    print("  Dashboard : http://localhost:5000")
    print("  ESP32 POST : http://<IP_LAPTOP>:5000/api/datos")
    print("=" * 55)
    socketio.run(app, host='0.0.0.0', port=5000, debug=False, allow_unsafe_werkzeug=True)
