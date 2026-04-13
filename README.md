# 🚦 Sistema de Gestión Vial Inteligente

> Semáforo ESP32 con Inteligencia Artificial, dashboard web en tiempo real y servidor central Python con Machine Learning adaptativo.

![ESP32](https://img.shields.io/badge/ESP32-Arduino-blue?logo=arduino)
![Python](https://img.shields.io/badge/Python-3.8+-yellow?logo=python)
![Flask](https://img.shields.io/badge/Flask-SocketIO-lightgrey?logo=flask)
![scikit-learn](https://img.shields.io/badge/scikit--learn-ML-orange?logo=scikit-learn)
![WebSocket](https://img.shields.io/badge/WebSocket-Real--Time-green)
![Bluetooth](https://img.shields.io/badge/Bluetooth-Classic-blueviolet)
![License](https://img.shields.io/badge/License-MIT-lightgrey)

---

## 📋 Tabla de Contenidos

- [Descripción General](#-descripción-general)
- [Arquitectura del Sistema](#-arquitectura-del-sistema)
- [Hardware Requerido](#-hardware-requerido)
- [Diagrama de Conexiones](#-diagrama-de-conexiones)
- [Servidor Central — Python](#-servidor-central--python)
- [Firmware ESP32](#-firmware-esp32)
- [Modelo de Machine Learning](#-modelo-de-machine-learning)
- [Dashboard Web](#-dashboard-web)
- [Configuración por Bluetooth](#-configuración-por-bluetooth)
- [Protocolo de Comunicación ESP32 ↔ Servidor](#-protocolo-de-comunicación-esp32--servidor)
- [Máquinas de Estado](#-máquinas-de-estado)
- [Instalación y Puesta en Marcha](#-instalación-y-puesta-en-marcha)
- [Flujo de Demo](#-flujo-de-demo)
- [Solución de Problemas](#-solución-de-problemas)
- [Estructura del Repositorio](#-estructura-del-repositorio)

---

## 🧠 Descripción General

Este proyecto implementa un **sistema de semáforo inteligente** compuesto por dos componentes que se comunican en red:

**1. Firmware ESP32 (`semaforo_hackathon_ult_edit.ino`)**  
Controla el semáforo físico, el sensor IR de detección vehicular, la pantalla OLED y el buzzer. Se conecta vía WiFi al servidor central para recibir instrucciones de la IA cada 30 segundos, enviando estadísticas de invasiones en tiempo real.

**2. Servidor Central Python (`central_1_live.py`)**  
Corre en una laptop en la misma red WiFi. Recibe datos del ESP32, ejecuta un modelo de **Regresión Lineal** con scikit-learn para ajustar los tiempos del semáforo según el nivel de tráfico, y expone un **dashboard web interactivo** con actualizaciones en tiempo real vía WebSocket.

**Lógica de la IA:** a mayor número de invasiones detectadas en el paso peatonal → mayor tiempo en rojo para proteger al peatón → menor tiempo en verde para vehículos. El modelo se re-entrena automáticamente con cada nueva muestra real recibida del ESP32.

---

## 🏗️ Arquitectura del Sistema

```
┌──────────────────────────────────────────────────────────────────────┐
│                     RED WiFi (hackathon / hotspot)                   │
│                                                                      │
│  ┌───────────────────────────┐    HTTP POST /api/datos (cada 30s)   │
│  │          ESP32            │ ──────────────────────────────────►  │
│  │                           │                                       │
│  │  • Semáforo no bloqueante │ ◄──────────────────────────────────  │
│  │  • Sensor IR GPIO 23      │   JSON: tRojo, tVerde, recomendacion  │
│  │  • OLED SSD1306           │                                       │
│  │  • Buzzer                 │   ┌──────────────────────────────┐    │
│  │  • Bluetooth Classic      │   │     Servidor Python          │    │
│  │  • WebSocket Dashboard    │   │     (laptop en la red)       │    │
│  │  • UDP Alert → ESP8266    │   │                              │    │
│  └───────────────────────────┘   │  Flask + Flask-SocketIO      │    │
│                                  │  LinearRegression (sklearn)  │    │
│  ┌──────────────┐                │  Dashboard HTML/JS/Chart.js  │    │
│  │   ESP8266    │ ◄─ UDP :4210   │  WebSocket → Browser         │    │
│  │  Receptor    │                └──────────────────────────────┘    │
│  │  Alerta LED  │                                                     │
│  └──────────────┘                                                     │
│                                                                      │
│  📱 Browser ──── WebSocket (SocketIO) ──── Dashboard http://IP:5000  │
└──────────────────────────────────────────────────────────────────────┘
```

---

## 🔧 Hardware Requerido

### Dispositivo Principal — ESP32

| Componente | Cantidad | GPIO | Notas |
|---|---|---|---|
| ESP32 DevKit v1 (38 pines) | 1 | — | Con soporte Bluetooth Classic |
| LED Verde | 1 | 2 | Con resistencia 220Ω |
| LED Amarillo | 1 | 5 | Con resistencia 220Ω |
| LED Rojo | 1 | 18 | Con resistencia 220Ω |
| Buzzer activo/pasivo | 1 | 15 | Control por LEDC |
| Sensor IR MH-B (módulo obstáculo) | 1 | 23 | Salida digital, LOW = detectado |
| Display OLED SSD1306 128x64 | 1 | 21/22 | I2C: SDA/SCL |
| Resistencias 220Ω | 3 | — | Una por cada LED |

### Dispositivo Secundario — ESP8266 (Receptor UDP)

| Componente | Cantidad | Notas |
|---|---|---|
| ESP8266 NodeMCU | 1 | Receptor de alertas vía UDP |
| LED o Buzzer | 1 | Indicador de alerta recibida |

### Laptop / PC (Servidor Central)

| Requisito | Detalle |
|---|---|
| Python 3.8+ | Con pip |
| Red WiFi compartida | ESP32 y laptop deben estar en la misma red |
| IP fija recomendada | Configurar en `SERVIDOR_IA` del firmware |

---

## 🔌 Diagrama de Conexiones

```
ESP32 GPIO  │  Componente              │  Notas
────────────┼──────────────────────────┼─────────────────────────
GPIO  2     │  LED Verde               │  → resistencia 220Ω → GND
GPIO  5     │  LED Amarillo            │  → resistencia 220Ω → GND
GPIO 18     │  LED Rojo                │  → resistencia 220Ω → GND
GPIO 15     │  Buzzer (+)              │  GND del buzzer a GND
GPIO 23     │  Sensor IR OUT           │  LOW = objeto detectado
GPIO 21     │  OLED SDA (I2C Data)     │  Pull-up 4.7kΩ recomendado
GPIO 22     │  OLED SCL (I2C Clock)    │  Pull-up 4.7kΩ recomendado
3.3V        │  VCC Sensor IR / OLED    │
GND         │  GND común               │
```

---

## 🐍 Servidor Central — Python

### Dependencias

```bash
pip install flask flask-cors flask-socketio scikit-learn numpy
```

### Arrancar el servidor

```bash
python central.py
```

Salida esperada:

```
=======================================================
  SISTEMA DE GESTION VIAL INTELIGENTE
  Central de Comando
=======================================================
  Dashboard : http://localhost:5000
  ESP32 POST : http://<IP_LAPTOP>:5000/api/datos
=======================================================
```

### Endpoints

| Método | Ruta | Actor | Descripción |
|---|---|---|---|
| `POST` | `/api/datos` | ESP32 | Recibe estadísticas cada 30s; responde con tiempos calculados por la IA |
| `GET` | `/api/config` | ESP32 | El ESP32 pide configuración al arrancar |
| `GET` | `/api/estado` | Browser | Estado completo para renderizar la UI |
| `POST` | `/api/config` | Browser | Actualiza tiempos, mensajes y toggle IA desde el dashboard |
| `POST` | `/api/simular` | Browser | Simula una invasión para demo sin hardware físico |
| `GET` | `/` | Browser | Sirve el dashboard HTML completo |

---

## 🔩 Firmware ESP32

### Librerías requeridas (Arduino IDE)

```
Wire.h                  → incluida en el core
Adafruit_GFX            → Library Manager
Adafruit_SSD1306        → Library Manager
BluetoothSerial.h       → incluida en core ESP32
Preferences.h           → incluida (NVS flash)
WiFi.h                  → incluida en core
WebServer.h             → incluida en core
WebSocketsServer.h      → Markus Sattler (Library Manager)
WiFiUdp.h               → incluida en core
ArduinoJson.h           → Library Manager
HTTPClient.h            → incluida en core
```

### Configuración antes de compilar

Editar estas constantes en el `.ino`:

```cpp
// IP de la laptop corriendo el servidor Python
#define SERVIDOR_IA     "http://10.89.94.231:5000/api/datos"
#define SERVIDOR_CONFIG "http://10.89.94.231:5000/api/config"

// Red WiFi a la que se conecta el ESP32 (misma que la laptop)
#define WIFI_SSID   "nombre_red"
#define WIFI_PASS   "contraseña"

// IP del ESP8266 receptor UDP (opcional)
#define ESP8266_IP  "192.168.x.x"
#define UDP_PORT    4210
```

> **¿Cómo saber la IP de la laptop?**  
> Windows: `cmd → ipconfig → IPv4 Address`  
> Linux/Mac: `ip addr` o `ifconfig`

### Esquema de particiones (OBLIGATORIO)

El firmware con WiFi + BT + WebSocket supera el tamaño de la partición por defecto:

```
Arduino IDE → Tools → Partition Scheme → Huge APP (3MB No OTA/1MB SPIFFS)
```

### Ciclo de consulta al servidor IA

El ESP32 consulta al servidor cada **30 segundos** (`IA_INTERVALO_MS = 30000`):

```cpp
if (millis() - tUltimaConsulta >= IA_INTERVALO_MS) {
    consultarServidorIA();
    tUltimaConsulta = millis();
}
```

Si el servidor responde con código 200, los tiempos `tRojo` y `tVerde` se actualizan en memoria y la IA queda marcada como activa (`iaActiva = true`). Si no hay respuesta, el ESP32 sigue con los tiempos actuales.

---

## 🤖 Modelo de Machine Learning

### Algoritmo

**Regresión Lineal** (`sklearn.linear_model.LinearRegression`) — dos modelos independientes entrenados en paralelo, uno para `tRojo` y otro para `tVerde`.

### Variables

| Tipo | Variable | Descripción |
|---|---|---|
| Entrada X₁ | `eventosHora` | Invasiones detectadas en la última hora |
| Entrada X₂ | `totalEventos` | Total acumulado de invasiones en la sesión |
| Salida Y₁ | `tRojo` (ms) | Tiempo recomendado para la fase roja |
| Salida Y₂ | `tVerde` (ms) | Tiempo recomendado para la fase verde |

### Dataset de arranque (8 muestras sintéticas)

```python
X_train = [[0,0], [1,2], [2,5], [3,8], [5,12], [8,20], [12,35], [15,50]]
y_rojo  = [5000, 6000, 7000, 8000,  9000, 10000, 11000, 12000]  # ms
y_verde = [8000, 7000, 6500, 6000,  5500,  5000,  4500,  4000]  # ms
```

Estos datos codifican la regla de negocio: más invasiones → más rojo → menos verde.

### Re-entrenamiento en tiempo real

Cada vez que el ESP32 reporta datos, el servidor agrega la muestra al historial y re-entrena ambos modelos:

```python
def reentrenar(eventos_hora, total_eventos, t_rojo, t_verde):
    historial_X.append([eventos_hora, total_eventos])
    historial_y_rojo.append(t_rojo)
    historial_y_verde.append(t_verde)
    modelo_rojo.fit(np.array(historial_X),  historial_y_rojo)
    modelo_verde.fit(np.array(historial_X), historial_y_verde)
    muestras_reales += 1
```

### Límites de seguridad (clipping)

| Parámetro | Mínimo | Máximo |
|---|---|---|
| `tRojo` | 4 000 ms | 15 000 ms |
| `tVerde` | 3 000 ms | 12 000 ms |

### Niveles de riesgo calculados

| Invasiones/hora | Nivel | Efecto en tiempos |
|---|---|---|
| 0 | Sin invasiones | Tiempos base |
| 1–2 | Tráfico bajo | Ajuste mínimo |
| 3–5 | Tráfico moderado | Incremento moderado en rojo |
| 6–10 | Tráfico alto | Protección máxima |
| >10 | ⚠️ ALERTA CRÍTICA | `tRojo = MAX (15s)` |
| IR activo en consulta | VEHÍCULO DETECTADO | `tRojo = MAX` forzado |

---

## 🌐 Dashboard Web

Accesible desde cualquier dispositivo en la misma red que el servidor.

**URL:** `http://<IP_LAPTOP>:5000`

### Tab 📡 Monitor

- Semáforo animado en tiempo real con efecto glow CSS por fase
- Estado del sensor IR: libre o vehículo detectado (animación de pulso rojo)
- Tiempos actuales ajustados por la IA (rojo, verde, amarillo)
- Última decisión del modelo con hora y nivel de riesgo
- Gráfica de barras: invasiones por hora del día (0h–23h)
- Botón "Simular invasión" para demo sin hardware físico
- Indicador de nivel de riesgo con color adaptativo

### Tab ⚙️ Configuración

- Sliders para ajustar tiempos de cada fase (3–30 segundos)
- Campos de texto para mensajes del OLED por fase (hasta 60 caracteres)
- Toggle ON/OFF para activar o desactivar la IA (modo manual vs. automático)
- Panel de estado de conexión del ESP32 y timestamp de última actualización

### Tab 🧠 Inteligencia Artificial

- Ficha técnica: algoritmo, muestras totales, muestras reales del ESP32, variables de entrada y salida
- Explicación de la lógica del modelo en lenguaje natural
- Gráfica de línea en tiempo real: evolución de `tRojo` y `tVerde` por decisión
- Log de las últimas 10 decisiones del modelo con nivel de riesgo codificado por color

### Tab 📊 Estadísticas

- Totales de sesión: invasiones acumuladas, última hora, hora pico, uptime del ESP32
- Distribución de invasiones por hora del día (gráfica con color por intensidad)
- Índice de peligrosidad (barra de progreso 0–100%)
- Proyección de invasiones en las próximas 24 horas
- Eficiencia estimada del modelo basada en muestras reales acumuladas

### Actualización en tiempo real

```
Browser ◄──── WebSocket (SocketIO) ──── Servidor Python
                                               ▲
                        ESP32 ─── POST /api/datos (30s) ───┘
```

El servidor emite un evento `update` a todos los clientes conectados cada vez que recibe datos del ESP32. No es necesario recargar la página. Un polling de respaldo cada 10 segundos cubre caídas de la conexión WebSocket.

---

## 🔵 Configuración por Bluetooth

El ESP32 expone un menú de configuración por **Bluetooth Classic** accesible desde la app **Serial Bluetooth Terminal** (Android/iOS).

**Nombre del dispositivo BT:** `ESP32_SEMAFORO`

### Comandos principales

```
menu    → Abrir el menú de configuración jerárquico
ayuda   → Ver lista de comandos rápidos
```

### Estructura del menú

```
MENÚ PRINCIPAL
├── [1] Tiempos del semáforo
│   ├── Tiempo Rojo     (ms)
│   ├── Tiempo Verde    (ms)
│   └── Tiempo Amarillo (ms)
├── [2] Mensajes OLED por fase
│   ├── Mensaje Rojo    (hasta 60 caracteres)
│   ├── Mensaje Verde
│   └── Mensaje Amarillo
├── [3] Parámetros del buzzer
│   ├── Duración de beep (ms)
│   ├── Pausa entre beeps (ms)
│   └── Frecuencia (Hz)
├── [4] Parámetros de alarma IR
│   ├── Número de beeps de alarma
│   ├── Frecuencia de alarma (Hz)
│   └── Cooldown entre alarmas (ms)
└── [5] Velocidad de scroll OLED
```

Todos los parámetros se guardan en **NVS (Non-Volatile Storage)** y sobreviven a reinicios del ESP32.

---

## 📡 Protocolo de Comunicación ESP32 ↔ Servidor

### ESP32 → Servidor (`POST /api/datos` cada 30 segundos)

```json
{
  "estado":        "ROJO",
  "totalEventos":  12,
  "eventosHora":   3,
  "sensorIR":      false,
  "uptime":        1842,
  "conteoHora":    [0,0,0,0,0,0,0,0,2,5,3,2,0,0,0,0,0,0,0,0,0,0,0,0]
}
```

### Servidor → ESP32 (respuesta HTTP 200)

```json
{
  "tRojo":         8000,
  "tVerde":        5500,
  "tAmarillo":     3500,
  "msgRojo":       "DETENGASE TE ESPERAN EN CASA",
  "msgVerde":      "SIGA CON PRECAUCION",
  "msgAmarillo":   "PRECAUCION ZONA ESCOLAR",
  "recomendacion": "Trafico moderado",
  "iaActiva":      true
}
```

### ESP32 → ESP8266 (UDP al detectar invasión en fase roja)

```
IP destino : 192.168.x.x (ESP8266 receptor)
Puerto     : 4210
Payload    : texto plano o JSON con evento de invasión
```

---

## 🔄 Máquinas de Estado

### Ciclo del Semáforo (no bloqueante con `millis()`)

```
          tRojo (ajustado por IA)
  ┌───────────────────────────────┐
  │                               │
  ▼                               │
🔴 ROJO ──────────────────────► 🟢 VERDE
  ▲                                  │
  │                        tVerde    │
  │                           │      ▼
  │         tAmarillo    🟢✨ VERDE_PARPADEANDO
  └──────── 🟡 AMARILLO ◄────────────┘
```

- En **VERDE_PARPADEANDO** (últimos 3 ciclos de parpadeo) la luz parpadea antes de pasar a amarillo.
- Los tiempos de ROJO y VERDE son ajustados dinámicamente por el servidor IA cada 30 segundos.
- El sensor IR solo opera durante la fase ROJA.

### Máquina de Estados — Alarma IR

```
              Fase ROJA activa
                    │
             IR detecta objeto
                    │
                    ▼
  ┌──────────── INACTIVA ◄─────────────────┐
  │                                        │
  │ objeto detectado en ROJO               │ cooldown completado
  ▼                                        │
SONANDO ──────────────────────────────► ENFRIANDO
(buzzer ON,                            (sin re-disparar,
 OLED "!!! VEHICULO EN PASO !!!",       esperando timeout)
 registrarEvento(),
 UDP al ESP8266)

* Si la fase cambia a VERDE o AMARILLO → alarma cancelada inmediatamente
* ALARMA_BEEP_ON_MS  = 150 ms
* ALARMA_BEEP_OFF_MS = 100 ms
* Cooldown configurable por Bluetooth (default: 5000 ms)
```

---

## ⚙️ Instalación y Puesta en Marcha

### 1. Clonar el repositorio

```bash
git clone https://github.com/tu-usuario/semaforo-vial-inteligente.git
cd semaforo-vial-inteligente
```

### 2. Configurar y arrancar el servidor Python

```bash
cd servidor
pip install flask flask-cors flask-socketio scikit-learn numpy
python central.py
```

Anotar la IP de la laptop que aparece en el output (o con `ipconfig` / `ip addr`).

### 3. Configurar el firmware ESP32

Abrir `firmware/semaforo_hackathon_ult_edit.ino` y editar:

```cpp
#define SERVIDOR_IA  "http://<IP_LAPTOP>:5000/api/datos"
#define WIFI_SSID    "<nombre_red_wifi>"
#define WIFI_PASS    "<contraseña_wifi>"
```

### 4. Seleccionar partición y cargar

```
Tools → Board → ESP32 Dev Module
Tools → Partition Scheme → Huge APP (3MB No OTA/1MB SPIFFS)
Tools → Port → (COM del ESP32)
→ Upload
```

### 5. Verificar en Serial Monitor (115200 baud)

```
Conectado al WiFi
[IA] Consultando servidor...
[IA] Trafico bajo | Rojo=7s Verde=6s | Invasiones/h=1
```

---

## 🎬 Flujo de Demo

```
1. Arrancar el servidor Python en la laptop
        │
        ▼
2. Encender el ESP32 y esperar que se conecte al WiFi
        │
        ▼
3. Abrir http://<IP_LAPTOP>:5000 en el navegador
        → Tab Monitor: semáforo animado, sensor libre, tiempos base
        │
        ▼
4. (Opcional) Conectar "Serial Bluetooth Terminal" al "ESP32_SEMAFORO"
        → Ajustar mensajes del OLED antes del demo
        │
        ▼
5. Acercar un objeto al sensor IR durante la fase ROJA
        → Buzzer activo, OLED muestra "!!! VEHICULO EN PASO !!!"
        → Contador de invasiones sube en el dashboard
        → UDP enviado al ESP8266 receptor
        │
        ▼
6. Generar varias invasiones y observar el tab "Inteligencia Artificial"
        → La gráfica muestra cómo tRojo sube y tVerde baja
        → El log registra cada decisión con nivel de riesgo
        │
        ▼
7. Usar "Simular invasión" en el dashboard para demo sin hardware físico
        │
        ▼
8. Ir al tab "Estadísticas" para mostrar el análisis de seguridad vial
        → Índice de peligrosidad, proyección 24h, eficiencia del modelo
```

---

## 🛠️ Solución de Problemas

| Síntoma | Causa probable | Solución |
|---|---|---|
| `Sketch too large` al compilar | Partición por defecto | Cambiar a **Huge APP (3MB)** en Tools |
| Dashboard no carga en el browser | IP incorrecta o servidor no arrancado | Verificar `python central.py` y la IP configurada en el firmware |
| `[IA] Sin respuesta: -1` en Serial | IP del servidor mal configurada | Actualizar `SERVIDOR_IA` con la IP correcta |
| WebSocket se desconecta | Red inestable | El polling de respaldo de 10s retoma automáticamente |
| Sensor IR siempre detecta / nunca detecta | Sensibilidad del módulo | Ajustar el potenciómetro del módulo MH-B |
| `ledcAttach` no reconocido | Core 3.x vs 2.x API | Verificar versión del ESP32 Arduino Core instalado |
| Buzzer no suena | GPIO o tipo de buzzer incorrecto | Verificar `#define BUZZER` y compatibilidad con LEDC PWM |
| OLED no enciende | Dirección I2C incorrecta | Usar I2C scanner — confirmar 0x3C o 0x3D |
| IA no ajusta tiempos | Servidor no responde 200 | Verificar red, IP y que el servidor esté corriendo |
| ESP32 no se conecta al WiFi | SSID/PASS incorrectos | Verificar credenciales en `#define WIFI_SSID / WIFI_PASS` |

---

## 📁 Estructura del Repositorio

```
semaforo-vial-inteligente/
│
├── firmware/
│   └── semaforo_hackathon_ult_edit.ino    # Firmware principal ESP32
│
├── servidor/
│   └── central_1_live.py                  # Servidor Flask + ML + Dashboard
│
├── receptor_esp8266/
│   └── receptor_udp.ino                   # Firmware ESP8266 receptor UDP
│
├── docs/
│   └── dashboard_ia.jpg                   # Captura del dashboard IA
│
└── README.md
```

---

## 🛰️ Stack Tecnológico

| Capa | Tecnología |
|---|---|
| Microcontrolador | ESP32 (Arduino framework) |
| ML / Backend | Python, Flask, Flask-SocketIO, scikit-learn, NumPy |
| Protocolo IoT | HTTP REST (ESP32 → servidor), WebSocket (servidor → browser) |
| Alertas locales | UDP unicast (ESP32 → ESP8266) |
| Configuración | Bluetooth Classic + NVS flash |
| Frontend | HTML5 + CSS3 + JavaScript vanilla + Chart.js 4 |
| Display físico | OLED SSD1306 I2C (Adafruit GFX) |

---

## 🤝 Créditos

Desarrollado por **Jose** — Proyecto Hackathon.  
Basado en el ecosistema Arduino para ESP32/ESP8266 y librerías de la comunidad open source.

---

> *"Un semáforo que aprende del tráfico para proteger al peatón."*
