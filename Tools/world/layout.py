"""Layout of the Bliskuch world: the island from map.png, scaled to a 64 x 64 km map.

All authored coordinates are map.png pixels (1254 x 1254) and converted with P() to kilometres:
x = east, y = south, origin at the map centre (UE: X = x*1e5 cm, Y = y*1e5 cm). 1 px = 51 m.
The island is ~41 x 56 km (~1230 km2 of land, ~15x GTA V).
"""

WORLD_KM = 64.0
HALF = WORLD_KM / 2
MAP_PX = 1254
KM_PER_PX = WORLD_KM / MAP_PX


def P(x, y):
    return (x * KM_PER_PX - HALF, y * KM_PER_PX - HALF)


def PL(pts):
    return [P(x, y) for x, y in pts]


# Coastline comes from map.png (RawAssets/World/map_land.png, extracted by gen_terrain).
# Mountains as drawn on the map: one range forming a corner. The north arm (Ash Mountains National
# Park) runs east to Mount Ash, turns south and continues as Storm Ridge. The highest, snowy peaks
# are in the corner around Mount Ash; both arms get lower towards their ends.
# (map px polyline, half width km per vertex, relative height per vertex)
RANGES = [
    ([(548, 205), (585, 200), (625, 196), (700, 212), (775, 236), (845, 282), (815, 350), (765, 420),
      (728, 500), (712, 590), (712, 680), (722, 770)],
     [3.0, 3.8, 4.6, 5.0, 5.4, 6.0, 5.0, 3.4, 2.6, 2.4, 2.3, 2.0],
     [0.32, 0.42, 0.52, 0.62, 0.78, 1.0, 0.85, 0.62, 0.5, 0.45, 0.4, 0.3]),
]
RANGE_PEAK_M = 2900.0        # Mount Ash and the peaks around it

# Rivers as drawn (polyline, width m, depth m).
RIVERS = [
    ("Синяя река", PL([(742, 605), (742, 700), (762, 760), (776, 815), (772, 860), (748, 895), (700, 925),
                      (640, 942), (585, 946)]), 70.0, 5.0),
    ("Эш-Крик", PL([(690, 360), (650, 410), (612, 440),
                   (580, 478), (556, 510), (528, 522)]), 50.0, 4.0),
    ("Северный канал", PL([(886, 418), (888, 480), (886, 560)]), 45.0, 3.0),
]

# City: skyline heights follow smooth density fields around these centres (tallest at Downtown).
CITY_CENTRES = [
    # name, centre, radius km (to ~zero density), peak floors
    ("Даунтаун", P(575, 530), 3.6, 72),
    ("Midtown", P(560, 452), 2.6, 42),
    ("Брикелл", P(548, 590), 2.0, 48),
    ("North Shore", P(872, 480), 2.8, 34),
    ("South Beach", P(872, 650), 2.4, 26),
    ("Southport", P(755, 1040), 2.2, 14),
    ("Riverton", P(812, 825), 1.6, 6),
    ("Northfield", P(462, 195), 1.6, 5),
]
# Urban zones (map px polygons) -> kind decides architecture; heights come from CITY_CENTRES.
ZONES = [
    ("core", [(505, 470), (600, 455), (665, 500), (660, 590), (590, 600), (520, 580), (500, 520)]),
    ("deco", [(380, 425), (505, 405), (600, 420), (600, 455), (505, 470), (500, 520), (440, 535), (385, 510)]),
    ("resi", [(600, 420), (680, 410), (700, 470), (690, 560), (665, 590), (665, 500), (600, 455)]),
    ("resi", [(500, 580), (590, 600), (660, 590), (650, 660), (560, 665), (505, 640)]),
    ("beach", [(285, 430), (330, 420), (380, 425), (385, 510), (350, 500), (300, 480)]),
    ("port", [(410, 590), (505, 585), (505, 640), (470, 665), (415, 645)]),
    ("resi", [(420, 160), (505, 160), (510, 230), (430, 235)]),          # Northfield
    ("beach", [(874, 420), (905, 425), (897, 560), (870, 560)]),          # North Shore strip (Miami Beach)
    ("resi", [(830, 425), (872, 420), (868, 560), (835, 555)]),
    ("beach", [(864, 595), (892, 600), (882, 720), (857, 715)]),          # South Beach
    ("deco", [(825, 600), (862, 595), (855, 715), (828, 705)]),           # Ocean Drive art deco
    ("resi", [(765, 795), (860, 790), (865, 860), (770, 870)]),           # Riverton
    ("resi", [(700, 990), (800, 985), (805, 1090), (720, 1100)]),         # Southport
    ("port", [(725, 1095), (790, 1090), (790, 1140), (730, 1140)]),       # Harbor
    ("resi", [(305, 735), (390, 690), (405, 720), (335, 800), (300, 800)]),  # Bayview
    # villages (15..22): small settlements of detached houses in the countryside; Pine Cove is the hero's home
    ("village", [(632.6, 884.4), (631.4, 886.9), (628.0, 888.1), (625.3, 887.0), (622.9, 884.7), (623.8, 881.5), (625.3, 878.4), (627.8, 878.7), (631.3, 878.1), (632.9, 881.2)]),   # Pine Cove
    ("village", [(569.1, 304.0), (567.0, 306.7), (562.8, 308.4), (559.1, 308.1), (555.8, 304.2), (556.1, 299.8), (559.2, 296.6), (562.6, 294.1), (566.0, 295.7), (568.2, 299.5)]),   # Ashwood
    ("village", [(715.5, 326.8), (714.0, 330.5), (710.1, 330.5), (706.8, 329.4), (703.5, 326.5), (703.9, 323.1), (706.5, 319.8), (709.9, 318.2), (713.0, 320.0), (715.2, 322.5)]),   # Hillcrest
    ("village", [(644.6, 96.5), (643.4, 100.3), (639.7, 100.2), (635.8, 99.9), (634.2, 96.7), (633.9, 92.6), (636.4, 90.2), (639.5, 88.8), (642.9, 89.1), (645.6, 92.8)]),   # North Point
    ("village", [(1016.7, 271.1), (1013.9, 273.9), (1010.1, 274.6), (1006.1, 274.9), (1003.6, 272.0), (1004.8, 268.0), (1006.2, 265.3), (1009.9, 264.3), (1013.9, 264.2), (1016.3, 267.9)]),   # East Point
    ("village", [(548.3, 749.1), (546.4, 752.1), (542.9, 753.7), (539.6, 752.6), (538.1, 749.1), (537.3, 745.7), (538.8, 742.8), (542.7, 740.2), (546.0, 741.6), (549.2, 745.2)]),   # Salt Marsh
    ("village", [(434.4, 1042.8), (432.9, 1045.1), (429.0, 1047.1), (425.4, 1044.9), (424.4, 1042.7), (422.9, 1039.3), (425.5, 1036.6), (428.8, 1034.3), (432.1, 1035.4), (433.4, 1038.8)]),   # Palm Key
    ("village", [(308.6, 935.7), (306.8, 938.2), (303.5, 939.9), (299.9, 938.7), (298.1, 935.6), (297.2, 932.1), (299.5, 928.4), (303.3, 926.7), (306.6, 929.2), (309.7, 931.8)]),   # Coral Bay
]
# (key, name, centre px, zone index)
VILLAGES = [("pinecove", "Pine Cove", (627.9, 882.9), 15), ("ashwood", "Ashwood", (562.7, 301.9), 16),
            ("hillcrest", "Hillcrest", (710.0, 324.8), 17), ("northpoint", "North Point", (639.6, 94.6), 18),
            ("eastpoint", "East Point", (1010.0, 269.7), 19), ("saltmarsh", "Salt Marsh", (542.8, 747.3), 20),
            ("palmkey", "Palm Key", (428.9, 1040.9), 21), ("coralbay", "Coral Bay", (303.4, 933.8), 22)]
# Farmland as painted on the map (patchwork of fields).
FARMLAND = [
    [(765, 430), (835, 425), (845, 560), (840, 700), (820, 790), (770, 790), (752, 700), (758, 600), (762, 520)],
    [(700, 880), (800, 880), (790, 980), (720, 985)],
    [(545, 690), (640, 690), (690, 800), (640, 860), (560, 820)],
    [(340, 240), (420, 215), (470, 250), (430, 330), (350, 330)],
]
PARKS = [("park", [(495, 440), (540, 440), (540, 490), (495, 490)])]   # City Park
STADIUM = P(632, 612) + (0.14,)
AIRPORT = {"runways": [(P(368, 305), P(432, 262)), (P(372, 320), P(424, 285))],
           "apron": PL([(380, 298), (420, 271), (436, 292), (396, 318)])}
WEATHER_STATION = P(755, 273)       # storm center on a natural mountain shelf (~1 km) in the Ash Mountains

# Main roads (map px polylines). Bridges are detected automatically over water.
ROADS = [
    ("coast_east", PL([(905, 405), (890, 470), (880, 540), (872, 600), (865, 680), (850, 760), (830, 820),
                       (812, 880), (790, 950), (770, 1010), (755, 1090)])),
    ("west_road", PL([(470, 235), (440, 300), (400, 360), (370, 410), (330, 450)])),
    ("north_road", PL([(470, 235), (540, 230), (640, 300), (700, 330), (760, 330), (848, 336), (905, 405)])),
    ("valley_road", PL([(560, 640), (580, 720), (640, 800), (720, 860), (790, 845)])),
    ("east_link", PL([(665, 540), (740, 548), (810, 560), (880, 565)])),
    ("bay_bridge", PL([(443.7, 646.0), (440, 652), (420, 690), (395, 720)])),
    ("south_road", PL([(720, 1000), (690, 940), (650, 880), (640, 800)])),
    ("city_spine", PL([(380, 420), (470, 470), (560, 520), (665, 540)])),
    ("city_north", PL([(400, 360), (480, 380), (600, 410), (700, 430), (840, 470)])),
    # village links: Pine Cove through the forest from the south road, Palm Key from the island coast road
    ("pinecove_lane", PL([(652.6, 874.2), (645, 879), (636, 881), (624, 884)])),
    ("palmkey_lane", PL([(423.9, 1014.1), (426, 1024), (428, 1034), (429.5, 1046)])),
]
# Mountain roads: only waypoints are authored, the course between them is found over the terrain
# (Tools/world/mountain_roads.py: least-cost path with a grade limit -> serpentines on steep slopes).
# (name, map px waypoints, road type)
MOUNTAIN_ROADS = [
    # Ash Mountains: from the north road up the south flank of Mount Ash to a viewpoint at ~1.5 km
    ("ash_summit_road", PL([(772, 331), (800, 312)]), "rural"),
    # Storm Ridge flank road: along the east side of the ridge (400-600 m), above the farmland, through the forest
    ("storm_ridge_road", PL([(782, 455), (755, 500), (748, 540), (735, 640), (716, 700)]), "rural"),
    # east foothills of Mount Ash up to a lookout above the coast
    ("ash_east_road", PL([(880, 380), (874, 335)]), "rural"),
]
# Authored roads whose course between these waypoint indices is routed over the terrain instead of drawn straight.
ROUTED = {}

HIGHWAYS = [
    ("I-1", PL([(470, 235), (520, 330), (560, 420), (620, 520), (640, 620), (660, 760), (700, 900), (740, 1000), (755, 1060)])),
    ("I-2", PL([(330, 450), (450, 520), (560, 560), (700, 590), (800, 610), (868, 620)])),
]

PLACES = [
    ("Blyskuch Downtown", P(575, 530)), ("Midtown", P(558, 450)), ("Old Town", P(430, 515)),
    ("Beachfront", P(330, 455)), ("Harbor District", P(460, 615)), ("Northfield", P(462, 195)),
    ("Blyskuch Airport", P(400, 285)), ("Ash Mountains", P(842, 292)), ("Weather Station", P(755, 273)),
("Storm Ridge", P(690, 600)), ("North Shore", P(872, 490)),
    ("The Pier", P(890, 565)), ("South Beach", P(868, 660)), ("Green Valley", P(590, 770)),
    ("Riverton", P(815, 825)), ("Old Bridge", P(775, 868)), ("Blue Lagoon", P(440, 880)),
    ("Bayview", P(345, 765)), ("Southport", P(755, 1040)), ("The Harbor", P(755, 1120)),
] + [(name, P(*c)) for _k, name, c, _z in VILLAGES]
