# JARVIS TRADER — MVP de simulación

Dashboard de paper trading con saldo virtual de $60. No envía órdenes reales y no necesita API keys.

## Qué hace
- Consulta mercados spot públicos denominados en USDT.
- Ordena hasta 100 mercados por volumen disponible.
- Busca velas de 15 minutos con retorno negativo y cierre por debajo de su media corta.
- Simula hasta dos posiciones SHORT sin apalancamiento.
- Estima comisiones, P&L, equity e historial.
- Permite cerrar posiciones manualmente.

## Ejecutar localmente
Requiere Python 3.10 o superior.

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

Abre la URL local que muestra Streamlit.

## Publicar en la nube
1. Crea un repositorio GitHub y sube `app.py`, `requirements.txt` y `README.md`.
2. Entra a https://share.streamlit.io/ e inicia sesión con GitHub.
3. Selecciona el repositorio, rama y `app.py`.
4. Despliega la aplicación.

## Limitaciones importantes del primer MVP
- La app solo escanea cuando la sesión de dashboard está activa y se actualiza; no es un proceso 24/7 garantizado.
- El estado se guarda en la sesión de Streamlit. Reiniciar la app o perder la sesión puede reiniciar el saldo y borrar el historial.
- La estrategia y los stops son demostrativos; no han sido validados con backtesting ni modelan con precisión financiación, deslizamiento o liquidación.
- Los mercados spot se usan como fuente de precios; los SHORT son posiciones virtuales internas, no operaciones spot reales.
- No introduzcas claves API ni habilites órdenes reales en este prototipo.

Antes de considerar uso continuado, añade base de datos persistente, scheduler cloud, pruebas automatizadas y validación histórica/forward-test.
