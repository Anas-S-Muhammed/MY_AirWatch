# Map outline source

`malaysia.geojson` contains the Malaysia country outline extracted from Natural Earth 1:110m Admin 0 Countries, version 5.1.1. Natural Earth describes this dataset as public domain. The simplified outline is used only for geographic context; configured coordinates and pollutant readings still come from MY AirWatch's location configuration and API.

Source: [Natural Earth — Admin 0 Countries](https://www.naturalearthdata.com/downloads/110m-cultural-vectors/110m-admin-0-countries/). Natural Earth map data is public domain under its [terms of use](https://www.naturalearthdata.com/about/terms-of-use/).

The optional raster background uses the standard [OpenStreetMap tile service](https://operations.osmfoundation.org/policies/tiles/) with visible contributor attribution. It is best-effort and can be changed with `VITE_MAP_TILE_URL`. The local country outline and data markers remain available if remote tiles fail.
