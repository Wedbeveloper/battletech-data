# battletech-data

Per-variant BattleMech data in JSON, built from MegaMek's `.mtf` unit files, for on-demand lookup
(e.g. from a Tabletop Simulator script via `WebRequest.get`).

## Layout

| Path | Contents |
|---|---|
| `models.json` | `{ "AS7-D": ["atlas-as7-d"], ... }` model code → slug(s). A few codes are shared by several chassis. |
| `index.json` | `models` map plus `units`: one summary row per variant (slug, chassis, model, mass, config, techbase, era, mul_id). |
| `mechs/<slug>.json` | One variant: weapons (name, location, `rear`, `one_shot`), armor per location (front/rear), ammo locations, full critical slots, engine, structure, heat sinks, walk/jump MP, quirks. |

Location codes: `HD CT LT RT LA RA LL RL`, with `FLL FRL RLL RRL` for quads and `CL` for tripods.

## Rebuilding

```
git clone --depth 1 --filter=blob:none --sparse https://github.com/MegaMek/mm-data.git ../mm-data-src
git -C ../mm-data-src sparse-checkout set data/mekfiles/meks
python -I tools/build_mechs.py ../mm-data-src/data/mekfiles/meks .
```

## License

Unit data is derived from **MegaMek Data © The MegaMek Team**, licensed under
[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). This derived dataset is
distributed under the same license: non-commercial use only, with attribution.

MechWarrior, BattleMech, 'Mech and AeroTech are registered trademarks of The Topps Company, Inc.
This project is not affiliated with or endorsed by Topps, Catalyst Game Labs or Microsoft.
