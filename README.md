# El humo del vecino: ¿llega a tu almohada?

Serie «Aire en casa en invierno» — Reox Lab. Ciencia y tecnología sin humo.

Tu vecino fuma en el balcón de abajo y tu ventana está abierta. Simulamos la
fachada con OpenFOAM en invierno (5 °C fuera, 21 °C dentro, viento de
1.5 m/s), con el humo como trazador pasivo normalizado (fuente = 1 000 000 ppm).

## Cifras medidas (a los 90 s)

| Caso | En tu cuarto | Junto a la almohada |
|---|---|---|
| Viento hacia tu fachada | 1 883 ppm | 2 142 ppm |
| Viento en contra | 1.2 ppm | — |

Más de 1 000 veces de diferencia: lo que manda es la dirección del viento.
El humo llega a la ventana en unos 6 s con viento a favor.

## Archivos

- `generar_casos.py` — genera los casos OpenFOAM.
- `extraer_campos.py` — extrae campos y mediciones.
- `render.py` — renderiza el vídeo 1080×1920, 30 fps.
- `numeros.json` — cifras medidas de la simulación.

Modelado con OpenFOAM.
