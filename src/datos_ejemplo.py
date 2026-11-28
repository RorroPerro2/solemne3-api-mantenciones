"""Vehículos de ejemplo con datos FICTICIOS.

Representan casos que se repiten en el taller: un furgón de reparto que anda
mucho, un auto que casi no se usa, un auto antiguo con mantención más seguida,
un cliente que no autorizó mensajes, etc. La API los carga solo si la tabla
está vacía, para que /vehiculos y /vehiculos/1 siempre muestren algo.
"""

VEHICULOS = [
    # patente, modelo, tipo_cliente, fecha_mantencion, km_mantencion, km_mensual, intervalo_km, acepta_avisos
    ("AUTO19", "Toyota Yaris 2016",        "Particular", "2026-06-10",  58_000, 1_200, 10_000, True),
    ("FURG04", "Hyundai H-1 2019",         "Flota",      "2026-08-20", 141_500, 4_200, 10_000, True),
    ("RUTA27", "Chevrolet Sail 2018",      "Particular", "2026-09-05",  96_300, 3_000, 10_000, True),
    ("CASA30", "Suzuki Swift 2020",        "Particular", "2025-11-20",  25_000,   600, 10_000, False),
    ("OBRA52", "Toyota Hilux 2021",        "Flota",      "2026-10-02",  78_900, 2_500, 10_000, True),
    ("LUNA61", "Kia Morning 2015",         "Particular", "2026-04-15", 103_000, 1_500,  7_500, True),
    ("SOLA75", "Mazda 3 2022",             "Particular", "2026-11-02",  18_400, 1_000, 10_000, True),
    ("REPA93", "Peugeot Partner 2017",     "Flota",      "2026-09-25", 162_000, 3_500, 10_000, True),
]
