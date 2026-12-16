# Seoul Bike Digital Twin — az első desktop verzió indítása (Hungarian Instruction)

## Mit készítettünk el?

A `Final/application_proposal.md` összes use case-e elkészült, mindegyik külön fülön:

- **UC1 — Annual:** teljes 12 hónap vagy részleges naptári év; havi oszlopdiagram.
- **UC2 — Monthly:** egy hónap napi bontásban.
- **UC3 — Weekly:** egy hét (hétfő–vasárnap); a hiányzó napok „(no data)” jelölést kapnak, nem nullát.
- **UC4 — Seasonal:** évszakok összehasonlítása (összes bérlés, óránkénti átlag, órák száma).
- **UC5 — Future Forecast:** 24/48/72 órás előrejelzés az Open-Meteo Forecast API időjárásával (internet kell). Választható modell: Week 5, Week 6 + felhőzet, B1 Direct AI, B3 Hybrid AI.
- **UC6 — Model Comparison:** modellek összehasonlítása a 2018. október 15–28. tesztidőszakon.
- **UC7 — Export CSV:** minden fülön van **Export CSV** gomb.
- **UC8 — Weather Simulation:** egy múltbeli nap időjárásának módosítása, eredeti és módosított előrejelzés összehasonlítása (különbség darabban és %-ban).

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

- **UC1–UC4** fülek: válassz időszakot (évszakot) a legördülő listából.
- **UC5** fül: válassz horizontot és modellt, majd **Generate Forecast**.
- **UC8** fül: módosítsd az időjárási értékeket, majd **Run Simulation**.
- **UC6 · Model Comparison** fül: válassz kezdőnapot és 1, 3 vagy 7 napos időszakot, majd kattints a **Train & Compare Models** gombra. A grafikon óránként mutatja a becsléseket, a táblázatban pedig a MAE és RMSE értékek láthatók.
- **Refresh chart**: statisztikák újrarajzolása.
- **File → Open Seoul Bike CSV…**: másik történelmi adatsor betöltése.

A 2017. december – 2018. november adatok 12 hónapot fednek le, de **nem alkotnak teljes 2018-as naptári évet**. A felület ezt megjegyzésként kiírja. Hiányzó napot vagy hónapot nem írunk át nullás bérlésszámmá.

## Ellenőrzés

```powershell
py -m pip install pytest
py -m pytest -q
```

Az automatizált tesztek az UC1–UC4 statisztikákat, az UC5/UC8 előrejelzést, valamint az UC6 modelleket és a grafikus felület működését ellenőrzik. Az UC6 tesztek a repó eredeti CSV-jét használják.
