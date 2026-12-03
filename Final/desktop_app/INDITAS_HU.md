# Seoul Bike Digital Twin — az első desktop verzió indítása

## Mit készítettünk el?

A GitHub-repó `Final/application_proposal.md` specifikációjából három use case valósult meg:

- **UC1 — View Annual Rental Statistics:** teljes elérhető 12 hónap, illetve külön a 2017-es és 2018-as **részleges** naptári év; óraszám, összes bérlés, óránkénti átlag, legforgalmasabb hónap és havi oszlopdiagram.
- **UC2 — View Monthly Rental Statistics:** a megfigyelt hónapok kiválasztása; összes bérlés, óránkénti átlag, legforgalmasabb nap, napi oszlopdiagram és adatok lefedettsége.

- **UC6 — Model Comparison:** a Week 5 kalibrált modell és a Week 7 B1/B3 modellek összehasonlítása a 2018. október 15–28. közötti tesztidőszakon. A modellek a CSV-ben rögzített időjárást tökéletes előrejelzésként használják.

## Telepítés és futtatás Windows / PyCharm alatt

1. Másold a `desktop_app` mappát a projekt `Final` mappájába.
2. A repo gyökerében már létező `SeoulBikeData.csv` fájlt **hagyd a helyén**.
3. Nyiss terminált a projekt `Final/desktop_app` mappájában.
4. Futtasd:

```powershell
py -m pip install -r requirements.txt
py app.py
```

Ha a `py` parancs nem érhető el, helyette használd a `python` parancsot.

Ha a CSV nem található automatikusan, válaszd a **File → Open Seoul Bike CSV…** lehetőséget, vagy indítsd így:

```powershell
py app.py --data ../../SeoulBikeData.csv
```

## Felület

- **UC1 · Annual Statistics** fül: teljes megfigyelt időszak vagy részleges naptári év.
- **UC2 · Monthly Statistics** fül: konkrét `YYYY-MM` hónap.
- **UC6 · Model Comparison** fül: válassz kezdőnapot és 1, 3 vagy 7 napos időszakot, majd kattints a **Train & Compare Models** gombra. A grafikon óránként mutatja a becsléseket, a táblázatban pedig a MAE és RMSE értékek láthatók.
- **Refresh chart**: statisztikák újrarajzolása.
- **File → Open Seoul Bike CSV…**: másik történelmi adatsor betöltése.

A 2017. december – 2018. november adatok 12 hónapot fednek le, de **nem alkotnak teljes 2018-as naptári évet**. A felület ezt megjegyzésként kiírja. Hiányzó napot vagy hónapot nem írunk át nullás bérlésszámmá.

## Ellenőrzés

```powershell
py -m pip install pytest
py -m pytest -q
```

Az automatizált tesztek az UC1 és UC2 statisztikáit, valamint az UC6 modelleket és a grafikus felület működését ellenőrzik. Az UC6 tesztek a repó eredeti CSV-jét használják.

## Következő iteráció

- UC3: heti statisztika, majd UC4: évszakok összehasonlítása, a meglévő `statistics.py` kiegészítésével.
- UC5: jövőbeli előrejelzés az Open-Meteo Forecast API-val.
- UC7: CSV-export.
