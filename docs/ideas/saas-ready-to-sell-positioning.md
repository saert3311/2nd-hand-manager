# Posicionamiento SaaS: Todo Listo para Publicar Bajo Tu Control (Fusión 1 + 2 + 6)

## Problem Statement
¿Cómo podríamos lograr que vendedores activos (15–100+ artículos/mes) perciban la velocidad de recibir sus anuncios, fotos e inventario completamente listos con 1 toque bajo su control, eliminando lenguaje defensivo ("manual", "a mano", "no somos un bot") arriba del embudo y evitando falsas expectativas de autopublicación?

## Recommended Direction
Posicionar Rápido Pack en la landing (`landing.html` y `views_saas.py`) como el espacio que prepara todo el material de venta al instante (**título optimizado, ficha estructurada, fotos WebP recortadas y estado de stock**) para que el vendedor lo revise y lo lance en sus Marketplaces en 1 toque cuando lo decida.

Cambios clave de copy por sección:
- **Hero & Meta Description:** De *"publica manualmente... sin bots"* → *"Controla tu inventario, redacta anuncios con IA de verdad y ten cada artículo listo para publicar en Marketplaces en segundos, siempre bajo tu control."* / *"Sin tarjeta de crédito · Configuración en 1 minuto · Tu cuenta y valoraciones siempre bajo tu control"*.
- **Mockup Smartphone:** Estado `"Material listo + fotos WebP"` + botón `"Anuncio listo · 1 toque"` (eliminando `"Pegado manual"`).
- **Paso 3:** Badge `"Control total · 1 toque"` · Titular *"Todo listo para lanzar en cualquier Marketplace"* · Copy *"Abre tu ficha preparada, llévate título, descripción y fotos WebP en un toque, lánzalo directamente en tu Marketplace y guarda el enlace para seguir ventas y cambios."*
- **Prueba Gratis checks (`views_saas.py`):** *"Salida lista en 1 toque para cualquier Marketplace"* (sustituyendo *"Copia y pega manual en 1 toque"*).
- **FAQ #1 (único punto con aclaración técnica):** Responde con serenidad *"¿Cómo se publican los anuncios en Marketplaces?"*: explica que Rápido Pack no conecta automatismos externos a los perfiles ni realiza envíos masivos desatendidos, sino que prepara título, descripción y fotos WebP optimizadas para lanzar cada anuncio directamente desde la cuenta del vendedor con total seguridad.

## Key Assumptions to Validate
- [ ] Al leer Hero + Paso 3 en ES/EN, queda claro que 1 toque entrega título/texto/fotos preparados sin prometer autopublicación por API ni hacer que suene lento o "manual".
- [ ] Tasa de conversión a registro desde Hero mantiene o mejora la claridad percibida de velocidad + seguridad de cuenta.

## MVP Scope
- Actualización de copy en `inventory/templates/saas/landing.html`, `inventory/views_saas.py`, pruebas (`tests/test_ai_photo_limit_and_landing.py`, `tests/test_saas_auth.py`), PRD/SPEC de posicionamiento y traducción ES/EN compilada.
- Cero cambios de funcionalidad backend, cero migraciones, cero cambios en `storefront/` ni en `terms.html`.

## Not Doing (and Why)
- **No volver a usar "manual" / "a mano" en Hero, Mockup, Paso 3 ni checks de Prueba Gratis** — devalúa la automatización real que hace la IA y el optimizador WebP.
- **No mencionar "bot" en titulares ni tarjetas** — evita plantar miedo innecesario arriba del embudo (queda solo en aclaración serena dentro de FAQ #1 y `/terms/`).
- **No prometer autopublicación directa por API** — evita frustración al entrar en la app y protege frente a incumplimientos de ToS.
