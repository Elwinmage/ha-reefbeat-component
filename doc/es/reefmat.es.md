[← Volver a la página principal](README.es.md)

# ReefMat:
- Interruptor de avance automático (activar/desactivar)
- Avance programado
- Valor de avance personalizado: permite seleccionar el valor de avance del rollo
- Avance manual
- Cambiar el rollo.
>[!TIP]
> Para un rollo nuevo completo, ajuste "Diámetro del rollo" al mínimo (4,0 cm). El tamaño se ajustará según su versión de RSMAT. Para un rollo parcialmente usado, introduzca el valor en cm.
- Dos parámetros ocultos: modelo y posición, si necesita reconfigurar su RSMAT
<p align="center">
<img src="../img/rsmat_ctr.png" alt="Image">
<img src="../img/rsmat_sensors.png" alt="Image">
<img src="../img/rsmat_diag.png" alt="Image">
</p>

### Vigilancia del avance desbocado

Una manta que avanza mucho más de lo habitual rara vez es una manta sucia: el
rodillo persigue un agua que no consigue evacuar — una bolsa de carbón activo
colmatada bajo el rollo, un retorno obstruido, una media al lado. El aparato
sólo ve el agua subir por encima de la manta y sigue avanzando: un rollo entero
puede irse en unas horas sin que la causa real se toque.

Un sensor de problema **Avance desbocado** lo vigila: se enciende en cuanto se
han avanzado más de **Umbral de avance desbocado** cm durante los últimos
minutos de la **Ventana de vigilancia**. **Uso reciente** es lo que esa ventana
ha medido, y ambos sensores llevan la medición en sus atributos
(`recent_usage`, `window_minutes`, `measured_span_minutes`, `samples`,
`threshold`).

| Ajuste | Por defecto | Rango |
| ------ | ----------- | ----- |
| Umbral de avance desbocado | 5 cm | 0 – 100 cm (0: vigilancia apagada) |
| Ventana de vigilancia | 20 min | 10 – 180 min |

>[!TIP]
> Deja al menos dos consultas en la ventana (un RSMAT se lee cada 5 min), y
> sube el umbral si una alimentación copiosa lo dispara. En el historial con el
> que se escribió esta vigilancia, una manta sana avanzó como máximo 3,7 cm en
> 20 min, y una manta desbocada tras un carbón colmatado de 20 a 30 cm.

Al ser un sensor de problema, se une a la alarma común de la tarjeta reef y se
notifica como cualquier otra alarma. Su ventana vive en memoria: un reinicio de
Home Assistant, un rollo nuevo o un aparato que deja de responder la reinician,
y se llena en una ventana.

### Tareas de mantenimiento
| Tarea | Por defecto | Rango |
| ----- | ----------- | ----- |
| Sustituir el carbón activo | 25 días | 2 – 5 semanas |

Consulta la sección [Mantenimiento](maintenance.es.md#mantenimiento).

---

[← Volver a la página principal](README.es.md)
