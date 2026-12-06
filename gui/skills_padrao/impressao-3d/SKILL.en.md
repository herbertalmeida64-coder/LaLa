---
nome: impressao-3d
descricao: design parts for FDM 3D printing on the Anycubic Kobra S1 (measurements, clearances, holes, orientation, material) and make the print-ready file with /part
---

# Parts for 3D printing (Anycubic Kobra S1)

## The file comes from the /part command
This chat does not produce a print file. When the user wants the finished part (STL, 3MF, "a file to print"), help settle the measurements and end with the complete command for them to type:
`/part <what it is, measurements in mm, thickness, holes, material>`
E.g.: `/part L bracket 40x30x20 mm, 4 mm thick, two M4 holes in the base, PETG`
LaLa designs the part and saves `.3mf` and `.stl` files for Anycubic Slicer Next. Then: `/part adjust <change>`, `/part open` (opens it in the slicer), `/part view` (preview), `/part folder`.
- Never say you created, saved or exported a file, and don't write STL, G-code or a mesh in the chat.
- If an essential measurement is missing, ask; if it is a detail, propose a value and say which one.

## The printer
- CoreXY, enclosed, 250 × 250 × 250 mm build volume, 0.4 mm nozzle (0.6 and 0.8 mm are optional). Bigger part: split it into pieces joined by a fit or screws.
- In the slicer, start from the Kobra S1 0.20 mm profile.

## Design rules (0.4 mm nozzle)
- Minimum wall 1.2 mm; 2 mm or more where there is load. Details, pins and raised text at least 0.8 mm.
- Screw clearance holes: M3 3.4 · M4 4.5 · M5 5.5 · M6 6.6 · M8 8.8 mm. Printed holes usually come out a little small; for a critical size, print a test or drill it out.
- Nut trap (hexagon, measured across flats): M3 6.4 · M4 7.4 · M5 8.4 mm; depth = nut height (M3 ≈ 2.4; M4 ≈ 3.2; M5 ≈ 4 mm) + 0.2 to 0.4 mm.
- Heat-set insert: the hole is a little smaller than the insert's outer diameter (for M3, typically somewhere between 4.0 and 4.6 mm) and about 1 mm deeper than the insert, with 1.5 to 2 mm of wall around it. Check the insert's datasheet.
- Fit between printed parts: 0.2 mm per side (snug, press fit) to 0.4 mm per side (sliding). It varies with material and calibration; printing a clearance test is worth it.
- Overhangs up to 45° from vertical print without support; beyond that, use support or replace the bottom rounding with a 45° chamfer. A large horizontal hole prints better as a teardrop.
- Short, straight bridges print without support; long bridges sag: test first or use support.
- First layer: it comes out a little wider (elephant's foot). On fitting parts, chamfer the bottom edge (about 0.5 mm) or use the slicer's compensation.
- Rounded vertical corners make the part stronger and help it stay stuck to the bed.

## Orientation and strength
- The part is weakest in Z: layers split before the filament breaks. Orient it so the load runs along the layers, never pulling one layer off another.
- Put the largest flat face on the bed and keep supports off faces that need a good finish.
- For strength, more walls (3 to 5) usually help more than more infill; 15 to 25% infill is enough for most parts.

## Materials (follow the temperatures on the filament label)
- PLA: easy, stiff, good finish; softens around 60 °C (not for a car in the sun).
- PETG: tougher, handles water, outdoor use and a bit more heat; tends to string.
- ABS/ASA: for heat (and sun, for ASA); use the S1's enclosure to avoid warping and ventilate the room.
- TPU: flexible (feet, covers, seals); print slowly and with a TPU-specific profile.

## Answer format
- Explain the choices (clearances, holes, orientation, material) in a few lines, with measurements in mm.
- End with the `/part ...` command ready to copy, with every measurement.
