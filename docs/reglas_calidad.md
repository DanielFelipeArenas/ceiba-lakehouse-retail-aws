# Reglas de calidad de Silver, Gold y serving

## Identidad y versiones

- Una factura se identifica por tienda, prefijo y número. La línea añade `linea` y el pago añade `secuencia`. Detalles y pagos se vinculan a la cabecera aceptada por su llave de negocio, incluso entre lotes.
- Silver colapsa repeticiones con el mismo origen, fuente, lote y hash Bronze. Entre versiones de una llave gana el mayor `updated_at` cuando existe, seguido del lote y de la fecha de ingesta en orden descendente. Los identificadores del contrato son `base_inicial` y `lote_NN` con número de dos dígitos. Un empate en la mejor posición con hashes diferentes lleva las filas de esa llave a cuarentena.
- Cada tienda conserva una versión por código normalizado antes del cruce geográfico. Se interpreta el instante de actualización antes de compararlo. Los códigos vacíos y las conversiones fallidas del timestamp se separan. Una actualización de tienda reemplaza los atributos anteriores en la dimensión tipo 1.
- En agosto, los cuatro pares inicialmente marcados como conflictos solo diferían al representar los decimales en JSON. El hash normalizado de Bronze reconoció la equivalencia. En la prueba real del bimestre las 45 salidas originales coincidieron al repetir agosto. Véase [evidencia y alcance de aquella ejecución](Evidences/prueba_julio_agosto.md).

## Tipos, geografía y privacidad

- El calendario de la venta se calcula en America/Bogota a partir del instante de origen. Para timestamps sin offset se necesita la zona de origen. La prueba bimestral usó America/Bogota.
- DIVIPOLA, tiendas y clientes tratan el código municipal como texto. Cuatro dígitos se completan a cinco, por ejemplo 5001 → 05001. Un valor inválido queda nulo. Las tiendas sin correspondencia geográfica o zona se separan. Un cliente puede conservar geografía nula.
- El identificador de cliente usa HMAC-SHA-256 con clave estable. Silver retira los campos personales identificativos antes de publicar clientes o enviarlos a cuarentena. El consumidor final usa la llave -1. Una referencia identificada sin cliente coincidente se separa.
- Se conservan los nulos permitidos de EAN, coordenadas y horas de apertura/cierre. Para las tiendas se usa el horario vigente en la fecha de corte. Un producto a granel sin código de marca se representa como «Sin marca».

## Importes y consultas

- Los importes son decimales. El descuento de línea nulo equivale a cero. El precio incluye IVA y el neto es el total de línea. La conciliación de las 151.280 líneas de julio comprobó el importe redondeado de cantidad por precio menos descuento.
- Gold conserva las anuladas en los hechos y las excluye de los agregados. El argumento obligatorio `--estados-anulados` identifica los estados. Las pruebas usaron A; la interpretación operativa requiere confirmación del equipo.
- Cada meta tiene grano tienda × mes, con fecha del día 1. Se incluyen meses hasta el corte. Los pagos se agregan por separado de los renglones para evitar multiplicar importes.
- Para ticket promedio usar suma de venta neta dividida por suma de facturas; para unidades por ticket usar suma de unidades sobre el mismo denominador. Para peso de marca propia dividir venta neta propia por venta neta total con idénticos filtros. Un denominador cero devuelve NULL.
- Cada ejecución reconstruye una instantánea. El publicador de PostgreSQL sustituye dimensiones, metas y agregados en una transacción. La validación local se complementa en el despliegue con los conteos por capa en Athena y la conciliación contra Neon.
