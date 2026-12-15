#!/usr/bin/env python3
"""Construye los datos estructurados de la portada desde el catálogo.

Google arma la ficha de un alojamiento con estos campos, y escribirlos a mano
es garantía de que envejezcan. Las habitaciones salen de
docs/habitaciones-airtable.csv, el mismo archivo del que se pobló Airtable.

OJO con el alcance de esa garantía: el CSV es una exportación manual, no un
espejo de Airtable. La tarifa que muestra la página viene del Worker en vivo;
la que va acá viene del CSV. Si la propietaria sube una tarifa en Airtable y
nadie reexporta el CSV, la página dirá lo nuevo y esto lo viejo, y el test que
compara ambos no puede detectarlo porque compara contra el mismo CSV del que
se generó. Al cambiar tarifas: reexportar el CSV y volver a correr esto.

Los datos del negocio no salen del CSV porque no están ahí: son del sitio
—teléfono y correo de contacto, coordenadas del mapa— y se declaran acá.

Uso: python3 tools/schema-hotel.py
"""
import csv
import json
import pathlib
import re
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
CATALOGO = RAIZ / "docs" / "habitaciones-airtable.csv"
PORTADA = RAIZ / "index.html"

NEGOCIO = {
    "@context": "https://schema.org",
    "@type": "Hotel",
    # El mismo nombre de la ficha de Google: Google cruza nombre, dirección y
    # teléfono del sitio con los del Perfil de Empresa, y "Flor del Bosque" a
    # secas no calzaba con "Hostal Flor Del Bosque". La marca corta queda
    # como nombre alternativo.
    "name": "Hostal Flor del Bosque",
    "alternateName": "Flor del Bosque",
    "description": "Alojamiento en entorno natural a orillas del Río Toltén, "
                   "con vista al Volcán Villarrica.",
    "url": "https://flordelbosque.cl/",
    "image": "https://flordelbosque.cl/images/og-image.jpg",
    "telephone": "+56985488233",
    "email": "hola@flordelbosque.cl",
    # "$$" y no "CLP 50.000–55.000": el punto es separador de miles en Chile
    # pero decimal en inglés, así que ese texto se lee «CLP 50–55» y
    # contradice los `price` de más abajo. El precio exacto va en
    # makesOffer, que es el campo que las máquinas leen; esto es sólo
    # la banda orientativa.
    "priceRange": "$$",
    "currenciesAccepted": "CLP",
    # Sin `streetAddress` a propósito. Ese campo espera calle y número, y lo
    # único que hay es el rótulo "Orillas Río Toltén", que además aparece
    # escrito distinto en los directorios ("K2 Villarrica-Freire s/n",
    # "Camino km 2"). Google castiga que la dirección del sitio no calce con
    # la del Perfil de Empresa, así que hasta que haya UNA dirección oficial
    # es mejor no afirmar ninguna: las coordenadas de abajo ubican el lugar
    # con más precisión que cualquiera de esas frases.
    "address": {
        "@type": "PostalAddress",
        "addressLocality": "Villarrica",
        "addressRegion": "La Araucanía",
        "addressCountry": "CL",
    },
    # Del mapa incrustado en pages/contacto.html.
    "geo": {"@type": "GeoCoordinates", "latitude": -39.2614638, "longitude": -72.2383335},
    # La ficha de Google Maps, por su CID: es el enlace que no cambia aunque
    # se edite el nombre o la dirección de la ficha. Va también en sameAs
    # porque es lo que le dice a Google que el sitio y la ficha son el mismo
    # negocio.
    "hasMap": "https://maps.google.com/?cid=10436415304186130931",
    "sameAs": [
        "https://maps.google.com/?cid=10436415304186130931",
        "https://instagram.com/hostalflordelbosque",
        "https://www.facebook.com/hostalflordelbosque/",
        "https://www.tripadvisor.com/Hotel_Review-g294303-d8460011-Reviews-Hostal_Flor_del_Bosque-Villarrica_Araucania_Region.html",
    ],
    "amenityFeature": [
        {"@type": "LocationFeatureSpecification", "name": n, "value": True}
        # "Piscina" lleva el matiz porque pages/alojamiento.html dice
        # "Temporada verano": prometerla los doce meses es una promesa que no
        # se cumple en julio. El desayuno sí es del año entero, pero opcional:
        # no va en la tarifa, se cobra aparte ($4.000 por persona, dic. 2026).
        for n in ["WiFi", "Estacionamiento", "Piscina (temporada de verano)",
                  "CoWork", "Desayuno", "Cocina compartida", "Jardín"]
    ],
}


def habitaciones():
    with CATALOGO.open(encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            if fila["activa"].strip().lower() != "true":
                continue
            yield {
                "@type": "Offer",
                "itemOffered": {
                    # Doble tipo a propósito. HotelRoom desciende de Place, y
                    # el rango de `itemOffered` admite Product o Service, no
                    # Place, así que hace falta un segundo tipo. Service y no
                    # Product: Google lee cualquier Product como ficha de
                    # tienda y le exige `offers`, `review` o
                    # `aggregateRating`. Con Product, Search Console marcaba
                    # las siete piezas como "Fragmentos de productos no
                    # válidos" (octubre de 2026).
                    "@type": ["HotelRoom", "Service"],
                    "name": fila["nombre"],
                    "description": fila["descripcion_es"],
                    "occupancy": {
                        "@type": "QuantitativeValue",
                        # IE = persona, en el código de unidades UN/CEFACT.
                        "unitCode": "IE",
                        "maxValue": int(fila["capacidad"]),
                    },
                },
                # `price` a secas no dice que sea por noche: un consumidor
                # estricto lo lee como el precio de la estadía entera. La
                # unidad va explícita.
                "priceSpecification": {
                    "@type": "UnitPriceSpecification",
                    "price": fila["precio_noche"],
                    "priceCurrency": "CLP",
                    "unitCode": "DAY",
                },
            }


def main():
    if not CATALOGO.is_file():
        sys.exit(f"No existe {CATALOGO.relative_to(RAIZ)}.")

    datos = dict(NEGOCIO)
    datos["makesOffer"] = list(habitaciones())
    bloque = json.dumps(datos, ensure_ascii=False, indent=2)

    texto = PORTADA.read_text(encoding="utf-8")
    patron = re.compile(
        r'(<script type="application/ld\+json">)[\s\S]*?(</script>)')
    if not patron.search(texto):
        sys.exit("index.html no tiene un bloque de datos estructurados que reemplazar.")
    # Sólo el primero: si mañana la portada suma otro bloque —unas preguntas
    # frecuentes, por ejemplo— no hay que pisarlo.
    nuevo = patron.sub(lambda m: f"{m.group(1)}\n{bloque}\n  {m.group(2)}", texto, count=1)
    PORTADA.write_text(nuevo, encoding="utf-8")
    print(f"Hotel con {len(datos['makesOffer'])} habitaciones -> index.html")


if __name__ == "__main__":
    main()
