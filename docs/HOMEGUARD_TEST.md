# HomeGuard on five real indoor photos
YOLOv8n, confidence 0.25, default walking path (x 25-75%, y 50-100%). Judged by eye by one reviewer (Claude); no labelled ground truth, so no accuracy figure.
These are tidy, styled rooms, not hazardous homes. No before/after pair of a real room was tested.

| Photo | Detected | Missed or wrong | Flagged now |
|---|---|---|---|
| artchapiz1 | chairs, dining table, couch, vase, books | sofa also labelled "bed"; statue labelled "vase" | 1 chair |
| artchapiz2 | chairs, dining tables (duplicate boxes) | couch, TV, basket missed; transparent chairs partly missed | 1 chair |
| office | chair, laptop, table, vase | phone, printer, boxes, cables missed | 1 chair; laptop "uncertain" (was a false hazard before the furniture rule) |
| living | 2 chairs, vase | round table, lamp, tea set missed | 1 chair |
| dining | chairs, dining table | most of the chairs and the people at the left edge missed | none |

A flagged chair means "its base is in the marked zone", not that it actually blocks anyone.
No reliable, licensed model for cables, spills, rugs or steps was added or evaluated.

## Photo credits (Wikimedia Commons)
"Artchapiz1/2 artchapiz.es apartment rental granada" (CC0 / CC BY-SA 4.0); "Brooklyn Home Office, Minimized, At Night" (CC BY-SA 2.0); "Interior of living room 01" (CC BY-SA 4.0); "Basildon Park, Dining Room Table" (CC BY-SA 2.0). See each file page for the author.
