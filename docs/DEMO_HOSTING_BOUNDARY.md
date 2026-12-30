# Demo estática frente a piloto local

Existen dos experiencias deliberadamente distintas.

1. **Demostración estática guiada.** Sólo archivos sintéticos públicos y
   salidas previamente generadas y verificadas. Sin API, subida de
   expedientes, modelo externo, ejecución ni persistencia. Puede servirse
   desde un servidor de archivos o un host estático. La carpeta
   `frontend/public/demo` se prepara como raíz autónoma; no necesita el
   backend. No se presenta una reproducción como procesamiento en vivo.
2. **Piloto funcional local.** Usar [LOCAL_PILOT](../LOCAL_PILOT.md) y las
   herramientas confiables de operador local documentadas por separado.
   Requiere originales expresamente autorizados, CPU/memoria adecuadas,
   límite de concurrencia, revisión del entorno y confirmaciones humanas.

## Vercel: decisión de arquitectura, no despliegue efectuado

El frontend React/estático puede alojarse en Vercel. El backend actual no
debe exponerse en una función pública o túnel sin diseño de seguridad y
prueba específica. Según la [documentación de límites de Functions](https://vercel.com/docs/functions/limitations)
consultada 29-12-2026, el límite usual de cuerpo es 4,5 MB; el [opt-in beta](https://vercel.com/changelog/vercel-functions-now-support-request-bodies-up-to-20mib)
en ciertos planes/entornos amplía la solicitud hasta 20 MiB, no la convierte
en el límite de la aplicación ni es una garantía de soporte. Edivetra
trabaja con cargas de geometría seleccionada de hasta 96 MiB en un operador
independiente y no debe reducir las barreras de fuentes originales,
aislamiento y concurrencia por comodidad del hosting.

Una demo interactiva real que procese archivos requerirá decidir un
backend separado, acceso autorizado, política de retención, almacenamiento,
límites, recursos y protección de costes antes de publicar. No reutilizar
un servidor de otro producto o datos privados por conveniencia. El piloto
local sirve para evaluación sin una nueva suscripción. Los [términos de
Vercel](https://vercel.com/legal/terms) reservan Hobby para uso personal/no
comercial; no se supone que una presentación a compradores esté cubierta
por dicho plan. No se ha contratado servicio ni realizado despliegue.
