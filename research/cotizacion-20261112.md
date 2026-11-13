# Cotización RunPod — paquete Jiu 12 nov 2026 (solo lectura, sin gasto)

Consultado el 12 nov 2026, ~11:31 AM CST (America/Mexico_City), GraphQL `myself` + `gpuTypes`. Saldo **$24.4707552882**, 0 pods, $0/h. Disco: $0.014 / 100 GB / h (igual que el paquete del 10 nov); 120 GB → $0.0168/h.

| GPU (comunidad) | VRAM | $/h GPU | All-in 120 GB | Uso en este paquete |
|---|---:|---:|---:|---|
| RTX 3090 | 24 | 0.22 | 0.2368 | Corridas A (bolt) y C (VRAM) |
| RTX A6000 | 48 | 0.33 | 0.3468 | **Recomendado** para corrida B (más barato ≥40 GB) |
| A40 | 48 | 0.35 | 0.3668 | Respaldo de B si no hay A6000 |
| L40S | 48 | 0.79 | 0.8068 | No elegir automáticamente |
| A100 SXM 40 GB | 40 | 1.00 | 1.0168 | No elegir automáticamente |

Estimados (incluye armado y descargas, no solo la hora de prueba):

- A bolt ~1 h: $0.24–0.50. Tope recomendado **$1.00**.
- B dos 30B ~2 h + pulls: $0.85–1.40. Tope recomendado **$2.00**.
- C VRAM (opcional) ~0.5–1.5 h: $0.15–0.40. Tope recomendado **$0.75**.

A+B ≈ $1.10–1.90 (el plan de ~3 h, < $3). A+B+C ≈ $1.25–2.30. Topes A+B = $3.00; con C, techo de saldo de los supervisores $3.50. Nada se lanza sin `--approve-cap` aprobado por Alejandro.
