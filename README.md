# 🚦 Semáforo Inteligente con ESP32

> Sistema de semáforo IoT con detección de invasiones, dashboard web en tiempo real, alertas UDP y configuración Bluetooth.

![ESP32](https://img.shields.io/badge/ESP32-Arduino-blue?logo=arduino)
![WiFi](https://img.shields.io/badge/WiFi-AP%20Mode-green)
![WebSocket](https://img.shields.io/badge/WebSocket-Real--Time-orange)
![Bluetooth](https://img.shields.io/badge/Bluetooth-Classic-blueviolet)
![License](https://img.shields.io/badge/License-MIT-lightgrey)

---

## 📋 Tabla de Contenidos

- [Descripción General](#-descripción-general)
- [Características](#-características)
- [Hardware Requerido](#-hardware-requerido)
- [Arquitectura del Sistema](#-arquitectura-del-sistema)
- [Diagrama de Conexiones](#-diagrama-de-conexiones)
- [Flujo de la Máquina de Estados](#-flujo-de-la-máquina-de-estados)
- [Dashboard Web](#-dashboard-web)
- [Configuración por Bluetooth](#-configuración-por-bluetooth)
- [Protocolo UDP (ESP8266 Receptor)](#-protocolo-udp-esp8266-receptor)
- [Instalación y Configuración](#-instalación-y-configuración)
- [Flujo de Demo Recomendado](#-flujo-de-demo-recomendado)
- [Solución de Problemas](#-solución-de-problemas)
- [Créditos](#-créditos)

---

## 🧠 Descripción General

Este proyecto implementa un **semáforo inteligente** basado en el microcontrolador **ESP32**, diseñado para un entorno de hackathon. Va más allá de un semáforo tradicional: incorpora detección de invasiones vehiculares en fase roja, un sistema de alarma no bloqueante, un dashboard web accesible desde cualquier dispositivo conectado a su red WiFi, comunicación en tiempo real vía WebSocket, alertas inalámbricas a un dispositivo secundario ESP8266 por UDP y configuración dinámica por Bluetooth Classic.

Toda la lógica de temporización utiliza `millis()` en lugar de `delay()`, garantizando un sistema **100% no bloqueante** y responsivo.

---

## ✨ Características

| Característica | Descripción |
|---|---|
| 🚦 Semáforo no bloqueante | Ciclo Rojo → Verde → Amarillo con tiempos configurables vía NVS |
| 📡 WiFi AP Mode | Genera su propia red `Semaforo_Demo` (sin contraseña) |
| 🌐 Dashboard Web | Interfaz HTML/JS con estadísticas de invasiones por hora |
| ⚡ WebSocket | Actualizaciones en tiempo real del estado del semáforo |
| 🔵 Bluetooth Classic | Menú de configuración jerárquico por terminal serial |
| 🔴 Detección IR | Sensor MH-B en GPIO 23 detecta vehículos en fase roja |
| 🔔 Alarma | Máquina de estados INACTIVA → SONANDO → ENFRIANDO |
| 📤 Alertas UDP | Envía notificaciones al ESP8266 receptor en tiempo real |
| 💾 Persistencia NVS | Los parámetros se guardan en flash y sobreviven reinicios |
| 🖥️ OLED Display | Pantalla SSD1306 con mensajes configurables y scroll horizontal |

---

## 🔧 Hardware Requerido

### Dispositivo Principal — ESP32

| Componente | Cantidad | Notas |
|---|---|---|
| ESP32 DevKit (38 pines) | 1 | Con soporte BT Classic |
| LEDs (Rojo, Verde, Amarillo) | 3 | O módulo semáforo |
| Sensor IR MH-B | 1 | Módulo obstáculo infrarrojo |
| Buzzer activo/pasivo | 1 | Para alarma sonora |
| Display OLED SSD1306 | 1 | 128x64, I2C |
| Resistencias 220Ω | 3 | Para los LEDs |
| Protoboard + Jumpers | — | — |

### Dispositivo Secundario — ESP8266 (Receptor UDP)

| Componente | Cantidad | Notas |
|---|---|---|
| ESP8266 NodeMCU | 1 | Receptor de alertas |
| LED o Buzzer | 1 | Indicador de alerta |

---

## 🏗️ Arquitectura del Sistema

```
┌─────────────────────────────────────────────────────────┐
│                     ESP32 Principal                     │
│                                                         │
│  ┌──────────────┐   ┌──────────────┐  ┌─────────────┐  │
│  │  Semáforo    │   │  WiFi AP     │  │  Bluetooth  │  │
│  │  (millis)    │   │  WebServer   │  │  Classic    │  │
│  │  R→V→A→...  │   │  WebSocket   │  │  Menú Cfg   │  │
│  └──────┬───────┘   └──────┬───────┘  └──────┬──────┘  │
│         │                  │                  │         │
│  ┌──────▼───────┐   ┌──────▼───────┐         │         │
│  │  Sensor IR   │   │  Dashboard   │         │         │
│  │  GPIO 23     │   │  HTML/JS     │         │         │
│  │  Detección   │   │  Estadísticas│         │         │
│  └──────┬───────┘   └──────────────┘         │         │
│         │                                     │         │
│  ┌──────▼───────┐   ┌──────────────┐         │         │
│  │  Alarma      │   │  NVS Storage │◄─────────┘         │
│  │  Buzzer/OLED │   │  Persistencia│                    │
│  │  INACTIVA    │   │  de params   │                    │
│  │  SONANDO     │   └──────────────┘                    │
│  │  ENFRIANDO   │                                       │
│  └──────┬───────┘                                       │
│         │ UDP Alert                                      │
└─────────┼───────────────────────────────────────────────┘
          │
          ▼  UDP Broadcast (192.168.4.255)
┌─────────────────────┐
│   ESP8266 Receptor  │
│   Muestra alerta    │
│   LED / Serial      │
└─────────────────────┘
```

---

## 🔌 Diagrama de Conexiones

### ESP32 — Pinout Principal

```
ESP32 GPIO  │  Componente
────────────┼──────────────────────
GPIO  2     │  LED Rojo
GPIO  4     │  LED Verde
GPIO  5     │  LED Amarillo
GPIO 23     │  Sensor IR MH-B (OUT)
GPIO 19     │  Buzzer
GPIO 21     │  OLED SDA (I2C)
GPIO 22     │  OLED SCL (I2C)
3.3V        │  VCC sensor / OLED
GND         │  GND común
```

> **Nota:** Los GPIOs pueden variar según tu esquema. Verifica los `#define` al inicio del código fuente.

---

## 🔄 Flujo de la Máquina de Estados

### Ciclo del Semáforo

```
        ┌─────────────────────────────────────────┐
        │                                         │
        ▼                                         │
  ┌──────────┐  tiempo_rojo    ┌──────────┐       │
  │  🔴 ROJO │──────────────►  │ 🟢 VERDE │       │
  │          │                 │          │       │
  │ Sensor   │                 │          │       │
  │ IR activo│                 └────┬─────┘       │
  └──────────┘                      │             │
        ▲                     tiempo_verde        │
        │                           │             │
        │                    ┌──────▼─────┐       │
        │    tiempo_amarillo  │ 🟡 AMARILLO│       │
        └────────────────────│            │───────┘
                             └────────────┘
```

### Máquina de Estados — Alarma IR

```
                 ┌─────────────────────────────────────┐
                 │         Fase ROJA activa             │
                 └───────────────────┬─────────────────┘
                                     │
                              IR detecta objeto
                                     │
                                     ▼
  ┌────────────────────────────────────────────────────┐
  │               INACTIVA (estado inicial)            │
  └──────────────────────┬─────────────────────────────┘
                         │ objeto detectado en ROJO
                         ▼
  ┌────────────────────────────────────────────────────┐
  │    SONANDO (buzzer ON, OLED alerta, UDP enviado)   │
  └──────────────────────┬─────────────────────────────┘
                         │ duración_alarma alcanzada
                         ▼
  ┌────────────────────────────────────────────────────┐
  │         ENFRIANDO (cooldown, sin re-disparar)      │
  └──────────────────────┬─────────────────────────────┘
                         │ tiempo_enfriamiento alcanzado
                         ▼
                      INACTIVA
```

> Si la fase cambia a Verde o Amarillo durante SONANDO/ENFRIANDO, la alarma se cancela inmediatamente.

---

## 🌐 Dashboard Web

Accesible desde cualquier dispositivo conectado a la red WiFi del ESP32.

**URL:** `http://192.168.4.1`

### Funcionalidades del Dashboard

- **Estado en vivo** del semáforo (color actual + tiempo restante)
- **Contador de invasiones** detectadas en la sesión
- **Gráfica por horas** — estadísticas de invasiones acumuladas por hora del día
- **Actualizaciones WebSocket** — sin necesidad de recargar la página
- **Diseño responsivo** — funciona en móvil y computador

### Tecnologías del Dashboard

| Capa | Tecnología |
|---|---|
| Servidor | `WebServer.h` (HTTP) — Core 0 vía FreeRTOS |
| Tiempo real | `WebSocketsServer.h` (puerto 81) |
| Frontend | HTML + CSS + JavaScript vanilla |
| Datos estáticos | `PROGMEM` (evita agotamiento de RAM dinámica) |
| Entrega | Chunked streaming (evita buffers grandes) |

---

## 🔵 Configuración por Bluetooth

Antes de conectar al WiFi, el ESP32 expone un menú de configuración por **Bluetooth Classic** usando la app **Serial Bluetooth Terminal**.

### Nombre del dispositivo BT: `ESP32_Semaforo`

### Estructura del Menú

```
MENÚ PRINCIPAL
├── [1] Tiempos del semáforo
│   ├── [1] Tiempo Rojo     (segundos)
│   ├── [2] Tiempo Verde    (segundos)
│   └── [3] Tiempo Amarillo (segundos)
├── [2] Configuración OLED
│   ├── [1] Mensaje línea 1
│   ├── [2] Mensaje línea 2
│   └── [3] Velocidad de scroll
├── [3] Parámetros de alarma
│   ├── [1] Duración del buzzer (ms)
│   └── [2] Tiempo de enfriamiento (ms)
└── [btoff] Desactivar Bluetooth y activar WiFi AP
```

> Todos los parámetros se guardan en **NVS (Non-Volatile Storage)** y persisten tras reinicios.

### Comando especial: `btoff`

```
Usuario → btoff
ESP32   → "Bluetooth desactivado. Conecta al WiFi: Semaforo_Demo"
         [SerialBT.end() + btStop() + WiFi.softAP()]
```

Este comando es **obligatorio** antes de conectar al WiFi, ya que Bluetooth Classic y WiFi AP tienen conflicto de coexistencia en el ESP32.

---

## 📤 Protocolo UDP (ESP8266 Receptor)

Cuando el sensor IR detecta una invasión en fase roja, el ESP32 envía un datagrama UDP al ESP8266 receptor.

### Parámetros UDP

| Parámetro | Valor |
|---|---|
| IP destino | `192.168.4.255` (broadcast de la red AP) |
| Puerto | `4210` (configurable en código) |
| Payload | String JSON o texto plano con timestamp |

### Ejemplo de payload

```json
{ "evento": "invasion", "hora": 14, "duracion_ms": 1200 }
```

### ESP8266 Receptor — Comportamiento

El ESP8266 se conecta a la red `Semaforo_Demo` y escucha en el puerto UDP. Al recibir el paquete:
1. Enciende un LED de alerta
2. Imprime el evento en Serial Monitor
3. Puede activar un buzzer local

---

## ⚙️ Instalación y Configuración

### 1. Requisitos previos

- Arduino IDE 2.x
- ESP32 Board Package (recomendado: **2.x**, no 3.x salvo que uses la API nueva de `ledcAttach`)
- Librerías necesarias (instalar desde el Library Manager):

```
WebServer          (incluida en el core ESP32)
WebSocketsServer   (Markus Sattler)
Adafruit SSD1306
Adafruit GFX
BluetoothSerial    (incluida en el core ESP32)
WiFiUdp            (incluida en el core ESP32)
Preferences        (NVS, incluida en el core ESP32)
```

### 2. Configuración de particiones

El proyecto requiere el esquema **"Huge APP (3MB No OTA/1MB SPIFFS)"** debido al tamaño del firmware con WiFi + BT + WebSocket.

```
Arduino IDE → Tools → Partition Scheme → Huge APP (3MB No OTA/1MB SPIFFS)
```

### 3. Clonar y cargar

```bash
git clone https://github.com/tu-usuario/semaforo-esp32.git
cd semaforo-esp32
```

Abrir `semaforo_esp32.ino` en Arduino IDE, seleccionar la placa y el puerto correcto, y cargar.

### 4. Configurar el ESP8266 Receptor

Abrir `receptor_esp8266/receptor_esp8266.ino`, verificar que el SSID y contraseña coincidan con la red AP del ESP32 (`Semaforo_Demo`, sin contraseña), y cargar en el ESP8266.

---

## 🎬 Flujo de Demo Recomendado

```
1. Encender el ESP32
        │
        ▼
2. Conectar app "Serial Bluetooth Terminal" al dispositivo "ESP32_Semaforo"
        │
        ▼
3. Navegar el menú BT y ajustar tiempos/mensajes según la demo
        │
        ▼
4. Enviar comando: btoff
        │
        ▼
5. En el celular: desactivar datos móviles (evita auto-desconexión del AP)
        │
        ▼
6. Conectar el celular a la red WiFi "Semaforo_Demo" (sin contraseña)
        │
        ▼
7. Abrir navegador → http://192.168.4.1
        │
        ▼
8. Observar el dashboard en tiempo real
        │
        ▼
9. Acercar objeto al sensor IR durante fase ROJA
        → Alarma activa (buzzer + OLED)
        → Contador de invasiones actualizado en el dashboard
        → Alerta UDP enviada al ESP8266 receptor
```

---

## 🛠️ Solución de Problemas

| Síntoma | Causa probable | Solución |
|---|---|---|
| `Sketch too large` al compilar | Partición por defecto | Cambiar a **Huge APP (3MB)** |
| Dashboard no carga / se congela | RAM agotada por HTML dinámico | Usar `PROGMEM` + chunked streaming |
| WebServer no responde | Loop principal saturado | Pinear WebServer a Core 0 con `xTaskCreatePinnedToCore` |
| Android se desconecta del AP | SO cierra redes sin internet | Desactivar datos móviles antes de conectar |
| WiFi AP falla con BT activo | Conflicto coexistencia BT/WiFi | Enviar `btoff` antes de activar el AP |
| Error WPA2 auth | BT + WPA2 en conflicto | Usar AP sin contraseña (`NULL` como password) |
| `ledcAttach` no reconocido | Core 3.x vs 2.x API | Verificar versión del board package y usar la API correcta |

---

## 📁 Estructura del Repositorio

```
semaforo-esp32/
├── semaforo_esp32/
│   └── semaforo_esp32.ino      # Código principal ESP32
├── receptor_esp8266/
│   └── receptor_esp8266.ino   # Código receptor UDP ESP8266
├── diagrams/
│   ├── pinout.png              # Diagrama de conexiones
│   └── state_machine.png      # Diagrama de estados
└── README.md
```

---

## 🤝 Créditos

Desarrollado por **Jose** como proyecto para hackathon.  
Basado en el ecosistema **Arduino para ESP32/ESP8266** y librerías de la comunidad open source.

---

> *"Un semáforo que no solo controla el tráfico, sino que lo entiende."*
