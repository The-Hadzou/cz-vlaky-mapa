# Železniční mapa ČR

Interaktivní mapa železnice v Česku: vlakové linky (S, R, U, T, L, dálkové…), tramvaje, metro,
lanové dráhy a lanovky, všechny tratě včetně vleček, nefunkčních a zrušených, stanice a nástupiště.

**Mapa:** https://the-hadzou.github.io/cz-vlaky-mapa/

## Co umí

- linky z OpenStreetMap s vyhledáváním a filtrem; klik na úsek ukáže všechny linky, které po něm jezdí
- koleje od přiblížení 11 s detailem (číslo trati a koleje, rozchod, elektrizace, rychlost, zabezpečení)
- filtr podle stavu (v provozu, nefunkční, zrušené, ve výstavbě, plánované), druhu
  (hlavní, vedlejší, vlečky, důlní, vojenské, soukromé, muzejní, úzkorozchodné…) a polohy (na zemi, násep, zářez, most, tunel)
- obarvení tratí podle druhu, elektrizace (3 kV DC, 25 kV AC…) nebo maximální rychlosti
- stanice a od přiblížení 14 nástupiště, tramvajové zastávky a vstupy do metra
- podkladová vrstva OpenRailwayMap

## Spuštění u sebe

```sh
./run.sh            # http://localhost:8765
```

## Aktualizace dat

Data v `data/` jsou vygenerovaná z exportu OpenStreetMap pro ČR (Geofabrik).
Pro nová data je potřeba `osmium-tool` (`sudo dnf install osmium-tool`):

```sh
./update_data.sh    # stáhne export (~950 MB) a přestaví data/
```

## Zdroje

Data © přispěvatelé [OpenStreetMap](https://www.openstreetmap.org/copyright) (ODbL), export [Geofabrik](https://download.geofabrik.de/).
Dlaždice: [OpenRailwayMap](https://www.openrailwaymap.org/) (CC-BY-SA), OpenStreetMap, Esri.
