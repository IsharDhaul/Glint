# Sky photographs

Four public telescope images for the sky, and a fifth for Nebula's mark (WT-75), graded once to the Dune palette with `web/scripts/grade-sky.py`
(docs/design/DUNE.md §6). The footer credits them in one line: "Sky: NASA, ESA, CSA, STScI, JPL-Caltech".
Downloaded from images.nasa.gov on 8 Dec 2026; usage terms are in docs/decisions/WT-57.md.

| File | images.nasa.gov id | What | Credit, as the source gives it |
|---|---|---|---|
| `cliffs.jpg` | `carina_nebula` | Webb NIRCam, the "Cosmic Cliffs" in NGC 3324, Carina Nebula (2022) | NASA, ESA, CSA, STScI |
| `orion.jpg` | `PIA01322` | Spitzer and Hubble, "Chaos at the Heart of Orion" (2006) | NASA/JPL-Caltech/STScI |
| `lagoon.jpg` | `GSFC_20171208_Archive_e000671` | Hubble, the centre of the Lagoon Nebula ("Stormy seas in Sagittarius") | NASA, ESA, J. Trauger (Jet Propulsion Laboratory) |
| `cluster.jpg` | `GSFC_20171208_Archive_e000191` | Hubble, the globular cluster NGC 362 | ESA/Hubble & NASA |
| `mark.jpg` | `southern_ring_nebula` | Webb NIRCam, the Southern Ring Nebula (NGC 3132), the near-infrared half of the side-by-side release (2022); Nebula's mark beside "Let's invest" | NASA, ESA, CSA, STScI |

The originals are not committed. To regrade, download each `~orig` file from
`https://images-assets.nasa.gov/image/<id>/<id>~orig.<ext>` into one folder, name them as the
script's docstring says, and run `uv run --script web/scripts/grade-sky.py --raw <folder>`.
The grading is the only change: no image is composited with another or retouched.

**Modified.** All five are recoloured and given a soft edge (the mark is also cropped to the ring, from the left half only) by Glint (`web/scripts/grade-sky.py`),
as the ESA/Hubble and ESA/Webb terms (CC BY 4.0) ask a modified image to say after its credit.
No agency endorses Glint, and no agency logo is used.
