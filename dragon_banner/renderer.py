# Retro 16-bit Pygame renderer for the Strategic Map and Event Illustrations
import math
import random
from typing import Dict, List, Optional, Tuple

import pygame

from .engine import total_troops
from .paths import resource_path

OWNER_COLORS = {
    "ming": {"fill": (196, 48, 42, 163), "border": (255, 114, 107), "badge": (196, 48, 42)},
    "qing": {"fill": (38, 108, 214, 163), "border": (118, 178, 255), "badge": (36, 94, 194)},
    "rebel": {"fill": (102, 108, 115, 194), "border": (174, 182, 191), "badge": (90, 97, 104)},
}

MAP_MOUNTAINS = [
    (332, 165), (348, 175), (322, 260), (340, 295), (140, 415),
    (158, 430), (176, 485), (538, 172), (202, 285),
]
MAP_FORESTS = [
    (795, 85), (818, 128), (708, 92), (588, 378), (575, 495),
    (642, 512), (442, 478), (342, 465), (248, 490),
]


def _quad_bezier_pts(p0, p1, p2, steps: int = 16) -> List[Tuple[int, int]]:
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0]
        y = mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]
        pts.append((int(round(x)), int(round(y))))
    return pts


def draw_star(surface: pygame.Surface, color, cx: int, cy: int, outer_r: float = 6.5, inner_r: float = 2.8) -> None:
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * (math.pi / 5)
        r = outer_r if i % 2 == 0 else inner_r
        pts.append((int(round(cx + math.cos(ang) * r)), int(round(cy + math.sin(ang) * r))))
    pygame.draw.polygon(surface, color, pts)


def draw_dashed_line(surface: pygame.Surface, color, p1, p2, width: int = 2, dash: int = 6, gap: int = 4, offset: int = 0) -> None:
    x1, y1 = p1
    x2, y2 = p2
    dx = x2 - x1
    dy = y2 - y1
    dist = math.hypot(dx, dy)
    if dist < 1:
        return
    ux, uy = dx / dist, dy / dist
    period = dash + gap
    pos = -(offset % period)
    while pos < dist:
        s = max(0.0, pos)
        e = min(dist, pos + dash)
        if e > s:
            pygame.draw.line(
                surface,
                color,
                (int(round(x1 + ux * s)), int(round(y1 + uy * s))),
                (int(round(x1 + ux * e)), int(round(y1 + uy * e))),
                width,
            )
        pos += period


class AssetStore:
    def __init__(self) -> None:
        self.flags: Dict[str, pygame.Surface] = {}
        self.portraits: Dict[str, pygame.Surface] = {}

    def get_flag(self, key: str) -> Optional[pygame.Surface]:
        if key not in self.flags:
            path = resource_path(f"assets/flag_{key}.png")
            try:
                self.flags[key] = pygame.image.load(path).convert_alpha()
            except Exception:
                return None
        return self.flags[key]

    def get_portrait(self, key: str) -> Optional[pygame.Surface]:
        if key not in self.portraits:
            path = resource_path(f"assets/portraits/{key}.png")
            try:
                self.portraits[key] = pygame.image.load(path).convert_alpha()
            except Exception:
                return None
        return self.portraits[key]


ASSETS = AssetStore()


class MapRenderer:
    def __init__(self) -> None:
        self.map_tick = 0
        self.map_popups: List[Dict] = []
        self.map_marches: List[Dict] = []
        self.map_arrows: List[Dict] = []
        self.map_flames: List[Dict] = []
        self.junk_ships = [
            {"x": 685.0, "y": 235.0, "vx": 0.35, "vy": 0.12, "minX": 655, "maxX": 775, "minY": 215, "maxY": 295, "faction": "qing"},
            {"x": 755.0, "y": 375.0, "vx": -0.28, "vy": 0.18, "minX": 695, "maxX": 845, "minY": 320, "maxY": 455, "faction": "ming"},
            {"x": 735.0, "y": 495.0, "vx": 0.32, "vy": -0.14, "minX": 700, "maxX": 855, "minY": 440, "maxY": 545, "faction": "ming"},
        ]
        self.map_clouds = [
            {"x": 140.0, "y": 95, "spd": 0.45, "w": 72},
            {"x": 460.0, "y": 240, "spd": 0.32, "w": 88},
            {"x": 280.0, "y": 410, "spd": 0.5, "w": 66},
            {"x": 680.0, "y": 155, "spd": 0.38, "w": 78},
        ]
        self.weather_particles = [
            {
                "x": random.random() * 900,
                "y": random.random() * 580,
                "spd": 0.4 + random.random() * 0.8,
                "drift": (random.random() - 0.5) * 0.4,
            }
            for _ in range(28)
        ]
        self._font_11: Optional[pygame.font.Font] = None
        self._font_12: Optional[pygame.font.Font] = None
        self._font_13: Optional[pygame.font.Font] = None
        self._font_14: Optional[pygame.font.Font] = None

    def _ensure_fonts(self) -> None:
        if self._font_11 is None:
            self._font_11 = pygame.font.SysFont("couriernew,consolas,monospace", 11, bold=True)
            self._font_12 = pygame.font.SysFont("couriernew,consolas,monospace", 12, bold=True)
            self._font_13 = pygame.font.SysFont("couriernew,consolas,monospace", 13, bold=True)
            self._font_14 = pygame.font.SysFont("couriernew,consolas,monospace", 14, bold=True)

    def add_map_popup(self, x: float, y: float, text: str, color=(255, 232, 163)) -> None:
        self.map_popups.append({"x": float(x), "y": float(y), "text": text, "color": color, "life": 55})

    def add_map_march(self, from_prov, to_prov, faction: str) -> None:
        if not from_prov or not to_prov:
            return
        self.map_marches.append({
            "x1": from_prov["x"], "y1": from_prov["y"],
            "x2": to_prov["x"], "y2": to_prov["y"],
            "faction": faction, "t": 0.0,
        })

    def add_map_flame(self, prov) -> None:
        if not prov:
            return
        self.map_flames.append({"x": prov["x"], "y": prov["y"], "life": 75})

    def add_map_arrow(self, from_prov, to_prov, faction: str) -> None:
        if not from_prov or not to_prov:
            return
        self.map_arrows.append({
            "x1": from_prov["x"], "y1": from_prov["y"],
            "x2": to_prov["x"], "y2": to_prov["y"],
            "faction": faction, "life": 24,
        })

    def draw_map(self, surface: pygame.Surface, state: Dict, valid_targets: List[str]) -> None:
        if not state:
            return
        self._ensure_fonts()
        self.map_tick += 1
        W, H = surface.get_size()

        # 1. Sea & Landmass
        surface.fill((34, 80, 125))
        land_poly = [
            (60, 30), (875, 30), (875, 190), (715, 225), (645, 250),
            (665, 340), (710, 460), (705, 555), (75, 555),
        ]
        pygame.draw.polygon(surface, (52, 89, 60), land_poly)

        # Sea grid lines
        grid_surf = pygame.Surface((W, H), pygame.SRCALPHA)
        for x in range(0, W, 40):
            pygame.draw.line(grid_surf, (120, 170, 220, 20), (x, 0), (x, H), 1)
        for y in range(0, H, 40):
            pygame.draw.line(grid_surf, (120, 170, 220, 20), (0, y), (W, y), 1)
        surface.blit(grid_surf, (0, 0))

        # Sea labels
        sea_lbl1 = self._font_13.render("BOHAI SEA", True, (155, 195, 235))
        sea_lbl1.set_alpha(95)
        sea_lbl2 = self._font_13.render("EAST CHINA SEA", True, (155, 195, 235))
        sea_lbl2.set_alpha(95)
        surface.blit(sea_lbl1, (660, 245))
        surface.blit(sea_lbl2, (725, 407))

        # 1B. Sailing Junk Ships
        for sh in self.junk_ships:
            sh["x"] += sh["vx"]
            sh["y"] += sh["vy"]
            if sh["x"] < sh["minX"] or sh["x"] > sh["maxX"]:
                sh["vx"] *= -1
            if sh["y"] < sh["minY"] or sh["y"] > sh["maxY"]:
                sh["vy"] *= -1
            bob = math.sin(self.map_tick * 0.25 + sh["x"] * 0.05) * 1.5
            sx = int(round(sh["x"]))
            sy = int(round(sh["y"] + bob))
            wake = pygame.Surface((20, 2), pygame.SRCALPHA)
            wake.fill((165, 215, 255, 90))
            surface.blit(wake, (sx - 10, sy + 6))
            pygame.draw.rect(surface, (92, 59, 30), (sx - 8, sy + 1, 16, 5))
            pygame.draw.rect(surface, (92, 59, 30), (sx - 10, sy - 1, 4, 3))
            sail_col = (230, 184, 76) if sh["faction"] == "qing" else (217, 74, 63)
            pygame.draw.rect(surface, sail_col, (sx - 4, sy - 11, 9, 11))
            pygame.draw.rect(surface, (58, 37, 18), (sx - 4, sy - 7, 9, 1))
            pygame.draw.rect(surface, (58, 37, 18), (sx - 4, sy - 3, 9, 1))

        # 2. Province Polygons
        provs = list(state["provinces"].values())
        poly_layer = pygame.Surface((W, H), pygame.SRCALPHA)
        for p in provs:
            col = OWNER_COLORS.get(p["owner"], OWNER_COLORS["rebel"])
            pts = [(int(pt[0]), int(pt[1])) for pt in p["poly"]]
            pygame.draw.polygon(poly_layer, col["fill"], pts)
            if p["owner"] == "rebel":
                # Diagonal hatch inside bounding box masked by polygon
                xs = [pt[0] for pt in pts]
                ys = [pt[1] for pt in pts]
                min_x, max_x = min(xs), max(xs)
                min_y, max_y = min(ys), max(ys)
                bw, bh = max(1, max_x - min_x), max(1, max_y - min_y)
                mask_s = pygame.Surface((bw, bh), pygame.SRCALPHA)
                local_pts = [(pt[0] - min_x, pt[1] - min_y) for pt in pts]
                pygame.draw.polygon(mask_s, (255, 255, 255, 255), local_pts)
                hatch_s = pygame.Surface((bw, bh), pygame.SRCALPHA)
                for d in range(-bh, bw + bh, 12):
                    pygame.draw.line(hatch_s, (30, 32, 36, 115), (d, 0), (d + bh // 2, bh), 2)
                hatch_s.blit(mask_s, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
                poly_layer.blit(hatch_s, (min_x, min_y))
        surface.blit(poly_layer, (0, 0))

        for p in provs:
            col = OWNER_COLORS.get(p["owner"], OWNER_COLORS["rebel"])
            pts = [(int(pt[0]), int(pt[1])) for pt in p["poly"]]
            is_sel = p["id"] == state["selectedId"]
            bcol = (255, 216, 107) if is_sel else col["border"]
            bw = 3 if is_sel else 2
            pygame.draw.polygon(surface, bcol, pts, bw)

        # 2B. Mountains & Pine Forests
        for mx, my in MAP_MOUNTAINS:
            pygame.draw.polygon(surface, (77, 86, 102), [(mx - 12, my + 8), (mx, my - 10), (mx + 12, my + 8)])
            pygame.draw.polygon(surface, (106, 117, 138), [(mx - 12, my + 8), (mx, my - 10), (mx + 2, my + 8)])
            pygame.draw.polygon(surface, (230, 238, 248), [(mx - 4, my - 4), (mx, my - 10), (mx + 4, my - 4)])

        for tx, ty in MAP_FORESTS:
            for k in range(2):
                fx = tx + k * 10
                fy = ty + (k % 2) * 4
                pygame.draw.polygon(surface, (34, 77, 41), [(fx - 6, fy + 6), (fx, fy - 7), (fx + 6, fy + 6)])
                pygame.draw.rect(surface, (52, 112, 60), (fx - 2, fy - 2, 4, 5))

        # 3. Rivers & Shimmer
        r1 = _quad_bezier_pts((160, 235), (300, 200), (355, 290)) + _quad_bezier_pts((355, 290), (435, 330), (610, 285))[1:]
        r2 = _quad_bezier_pts((120, 470), (280, 490), (415, 455)) + _quad_bezier_pts((415, 455), (540, 425), (665, 410))[1:]
        pygame.draw.lines(surface, (58, 120, 181), False, r1, 4)
        pygame.draw.lines(surface, (58, 120, 181), False, r2, 4)
        for s in range(5):
            sh_x1 = 195 + ((self.map_tick * 4 + s * 85) % 390)
            sh_y1 = 270 + int(round(math.sin(sh_x1 * 0.03) * 14))
            pygame.draw.rect(surface, (140, 211, 255), (sh_x1, sh_y1, 6, 2))
            sh_x2 = 160 + ((self.map_tick * 5 + s * 95) % 480)
            sh_y2 = 450 - int(round((sh_x2 - 160) * 0.08))
            pygame.draw.rect(surface, (140, 211, 255), (sh_x2, sh_y2, 7, 2))
            sea_x = 685 + ((self.map_tick * 3 + s * 38) % 160)
            sea_y = 275 + s * 46
            pygame.draw.rect(surface, (140, 211, 255), (sea_x, sea_y, 8, 2))

        # 4. Great Wall
        gw_pts = [(295, 195), (375, 185), (485, 215), (565, 200), (625, 165)]
        for i in range(len(gw_pts) - 1):
            draw_dashed_line(surface, (201, 191, 166), gw_pts[i], gw_pts[i + 1], 3, 7, 4)

        # 5. Connections / Roads
        drawn_edges = set()
        for p in provs:
            for nid in p["neighbors"]:
                key = tuple(sorted((p["id"], nid)))
                if key in drawn_edges:
                    continue
                drawn_edges.add(key)
                nb = state["provinces"][nid]
                draw_dashed_line(surface, (150, 145, 120), (p["x"], p["y"]), (nb["x"], nb["y"]), 2, 4, 4)

        # Highlight valid march or raid targets
        if state["marchMode"] and valid_targets and state["selectedId"]:
            origin = state["provinces"][state["selectedId"]]
            for tid in valid_targets:
                target = state["provinces"][tid]
                if state["raidModeType"]:
                    lcol = (255, 184, 77)
                elif target["owner"] == state["playerFaction"]:
                    lcol = (82, 196, 123)
                else:
                    lcol = (255, 107, 91)
                pygame.draw.line(surface, lcol, (origin["x"], origin["y"]), (target["x"], target["y"]), 3)

        # 6. City Nodes & Badges
        for p in provs:
            is_sel = p["id"] == state["selectedId"]
            is_target = p["id"] in valid_targets
            is_cap = p["id"] == state["capitals"]["ming"] or p["id"] == state["capitals"]["qing"]
            col = OWNER_COLORS.get(p["owner"], OWNER_COLORS["rebel"])
            total = total_troops(p["troops"])

            if is_sel or is_target:
                rcol = (255, 224, 125) if is_sel else ((255, 184, 77) if state["raidModeType"] else (255, 107, 91))
                pygame.draw.circle(surface, rcol, (p["x"], p["y"]), 20, 3)

            if state.get("lastFlash") and state["lastFlash"]["provId"] == p["id"] and state["lastFlash"]["timer"] > 0:
                fcol = (213, 219, 224) if state["lastFlash"]["type"] == "rebel" else (255, 155, 66)
                pygame.draw.circle(surface, fcol, (p["x"], p["y"]), 24, 3)

            size = 11 if p["maxWall"] > 0 else 8
            pygame.draw.rect(surface, col["badge"], (p["x"] - size, p["y"] - size, size * 2, size * 2))
            pygame.draw.rect(surface, (244, 233, 204), (p["x"] - size, p["y"] - size, size * 2, size * 2), 2)

            if p["maxWall"] > 0:
                pygame.draw.rect(surface, (244, 233, 204), (p["x"] - size, p["y"] - size - 4, 5, 4))
                pygame.draw.rect(surface, (244, 233, 204), (p["x"] - 2, p["y"] - size - 4, 4, 4))
                pygame.draw.rect(surface, (244, 233, 204), (p["x"] + size - 5, p["y"] - size - 4, 5, 4))

            # Waving Pixelated Faction Flag
            flag_key = (
                ("mongol" if (p["id"] == "chahar" or p.get("rebelType") == "mongol") else "rebel")
                if p["owner"] == "rebel"
                else p["owner"]
            )
            f_img = ASSETS.get_flag(flag_key)
            if f_img:
                fx = p["x"] + size + 4
                fy = p["y"] - 13
                pygame.draw.rect(surface, (232, 220, 192), (fx - 1, fy - 1, 2, 19))
                scaled_flag = pygame.transform.scale(f_img, (21, 14))
                for s in range(3):
                    wave_y = int(round(math.sin(self.map_tick * 0.4 + s * 1.1 + p["x"] * 0.03) * 1.3))
                    surface.blit(scaled_flag, (fx + s * 7, fy + wave_y), pygame.Rect(s * 7, 0, 7, 14))

            # Golden Pagoda Roof + Capital Star
            if is_cap:
                roof_pts = [
                    (p["x"] - size - 4, p["y"] - size - 2),
                    (p["x"], p["y"] - size - 11),
                    (p["x"] + size + 4, p["y"] - size - 2),
                ]
                pygame.draw.polygon(surface, (255, 216, 77), roof_pts)
                pygame.draw.polygon(surface, (92, 59, 30), roof_pts, 1)
                draw_star(surface, (255, 216, 77), p["x"], p["y"], 6.5, 2.8)
            elif p["owner"] == "rebel":
                excl = self._font_12.render("!", True, (230, 232, 235))
                surface.blit(excl, (p["x"] - excl.get_width() // 2, p["y"] - excl.get_height() // 2))

            # City Name Label
            name_surf = self._font_12.render(p["name"], True, (194, 199, 204) if p["owner"] == "rebel" else (247, 240, 220))
            nw = name_surf.get_width()
            bg_rect = pygame.Surface((nw + 8, 15), pygame.SRCALPHA)
            bg_rect.fill((8, 12, 22, 216))
            surface.blit(bg_rect, (p["x"] - nw // 2 - 4, p["y"] + 13))
            surface.blit(name_surf, (p["x"] - nw // 2, p["y"] + 14))

            # Troop Count Pill above city
            t_surf = self._font_11.render(str(total), True, (255, 255, 255))
            tw = t_surf.get_width()
            pill_r = pygame.Rect(p["x"] - tw // 2 - 5, p["y"] - 29, tw + 10, 14)
            pygame.draw.rect(surface, col["badge"], pill_r)
            pygame.draw.rect(surface, (200, 200, 200), pill_r, 1)
            surface.blit(t_surf, (p["x"] - tw // 2, p["y"] - 28))

        # 7. Drifting Clouds & Seasonal Weather
        cloud_surf = pygame.Surface((W, H), pygame.SRCALPHA)
        for cl in self.map_clouds:
            cl["x"] = (cl["x"] + cl["spd"]) % (W + 100)
            cx = int(round(cl["x"] - 50))
            pygame.draw.rect(cloud_surf, (12, 24, 46, 56), (cx, cl["y"] + 12, cl["w"], 14))
            pygame.draw.rect(cloud_surf, (235, 244, 255, 36), (cx + 6, cl["y"], cl["w"] - 14, 10))
            pygame.draw.rect(cloud_surf, (235, 244, 255, 36), (cx + 16, cl["y"] - 5, cl["w"] - 34, 6))

        season_cols = [(255, 183, 213, 122), (255, 232, 117, 122), (255, 150, 66, 122), (232, 244, 255, 122)]
        scol = season_cols[(state.get("turn", 1)) % 4]
        for wp in self.weather_particles:
            wp["y"] = (wp["y"] + wp["spd"]) % H
            wp["x"] = (wp["x"] + wp["drift"] + W) % W
            pygame.draw.rect(cloud_surf, scol, (int(round(wp["x"])), int(round(wp["y"])), 3, 3))
        surface.blit(cloud_surf, (0, 0))

        # 7B. Animated Arrows & Marching Sprites
        for i in range(len(self.map_arrows) - 1, -1, -1):
            ar = self.map_arrows[i]
            ar["life"] -= 1
            acol = (107, 164, 255) if ar["faction"] == "qing" else (255, 122, 115)
            draw_dashed_line(surface, acol, (ar["x1"], ar["y1"]), (ar["x2"], ar["y2"]), 4, 8, 6, -self.map_tick * 2)
            ang = math.atan2(ar["y2"] - ar["y1"], ar["x2"] - ar["x1"])
            ax = ar["x2"] - math.cos(ang) * 20
            ay = ar["y2"] - math.sin(ang) * 20
            hcol = (255, 216, 77) if ar["faction"] == "qing" else (255, 224, 125)
            head = [
                (ax, ay),
                (ax - math.cos(ang - 0.45) * 11, ay - math.sin(ang - 0.45) * 11),
                (ax - math.cos(ang + 0.45) * 11, ay - math.sin(ang + 0.45) * 11),
            ]
            pygame.draw.polygon(surface, hcol, head)
            if ar["life"] <= 0:
                self.map_arrows.pop(i)

        for i in range(len(self.map_marches) - 1, -1, -1):
            m = self.map_marches[i]
            m["t"] += 0.045
            mx = int(round(m["x1"] + (m["x2"] - m["x1"]) * m["t"]))
            my = int(round(m["y1"] + (m["y2"] - m["y1"]) * m["t"]))
            stride = 0 if (self.map_tick % 4 < 2) else -2
            mcol = (59, 130, 246) if m["faction"] == "qing" else ((220, 63, 56) if m["faction"] == "ming" else (123, 131, 140))
            pygame.draw.rect(surface, mcol, (mx - 4, my - 4 + stride, 8, 9))
            pygame.draw.rect(surface, (242, 198, 160), (mx - 2, my - 8 + stride, 5, 4))
            pygame.draw.rect(surface, (255, 216, 77), (mx + 4, my - 13 + stride, 2, 12))
            pygame.draw.rect(surface, (255, 216, 77), (mx + 6, my - 13 + stride, 6, 4))
            if m["t"] >= 1.0:
                self.map_marches.pop(i)

        # 7C. Flickering Smoke & Fire
        for i in range(len(self.map_flames) - 1, -1, -1):
            fl = self.map_flames[i]
            fl["life"] -= 1
            flicker = (self.map_tick + i) % 3
            smoke = pygame.Surface((30, 30), pygame.SRCALPHA)
            pygame.draw.circle(smoke, (200, 205, 215, 122), (11, 18 - ((75 - fl["life"]) % 16)), 5)
            pygame.draw.circle(smoke, (200, 205, 215, 122), (20, 14 - ((75 - fl["life"] + 6) % 16)), 4)
            surface.blit(smoke, (fl["x"] - 15, fl["y"] - 34))
            fcol = (255, 87, 34) if flicker == 0 else (255, 152, 0)
            pygame.draw.rect(surface, fcol, (fl["x"] - 7, fl["y"] - 4 - flicker, 5, 7 + flicker))
            pygame.draw.rect(surface, (255, 235, 59), (fl["x"] + 2, fl["y"] - 3, 4, 5 + (2 - flicker)))
            if fl["life"] <= 0:
                self.map_flames.pop(i)

        # 8. Floating Popups
        for i in range(len(self.map_popups) - 1, -1, -1):
            mp = self.map_popups[i]
            mp["life"] -= 1
            mp["y"] -= 0.45
            sh_s = self._font_13.render(mp["text"], True, (0, 0, 0))
            tx_s = self._font_13.render(mp["text"], True, mp["color"])
            px, py = int(mp["x"] - 24), int(mp["y"] - 12)
            surface.blit(sh_s, (px + 1, py + 1))
            surface.blit(tx_s, (px, py))
            if mp["life"] <= 0:
                self.map_popups.pop(i)


def draw_event_art(surface: pygame.Surface, art_type: str) -> None:
    W, H = surface.get_size()
    skies = {
        "harvest": (36, 77, 60),
        "edict": (43, 36, 77),
        "rebel": (61, 29, 29),
        "mongol": (29, 53, 87),
        "flood": (29, 59, 77),
        "defection": (61, 51, 29),
        "capital": (77, 29, 29),
    }
    surface.fill(skies.get(art_type, (30, 43, 69)))
    pygame.draw.rect(surface, (214, 168, 79), (6, 6, W - 12, H - 12), 2)

    if art_type == "harvest":
        pygame.draw.circle(surface, (255, 216, 77), (W - 65, 36), 20)
        pygame.draw.rect(surface, (77, 124, 43), (8, H - 44, W - 16, 36))
        for x in range(24, W - 30, 26):
            pygame.draw.rect(surface, (230, 184, 76), (x, 96, 8, 22))
            pygame.draw.rect(surface, (230, 184, 76), (x - 3, 92, 14, 6))
    elif art_type in ("rebel", "capital"):
        pygame.draw.rect(surface, (28, 18, 18), (8, 88, W - 16, 44))
        for x in range(60, W - 20, 72):
            pygame.draw.rect(surface, (92, 59, 30), (x, 76, 6, 26))
            pygame.draw.circle(surface, (255, 107, 43), (x + 3, 72), 10)
            pygame.draw.circle(surface, (255, 224, 102), (x + 3, 72), 5)
    elif art_type == "mongol":
        pygame.draw.circle(surface, (232, 241, 255), (W - 65, 34), 16)
        pygame.draw.rect(surface, (77, 69, 43), (8, H - 40, W - 16, 32))
        pygame.draw.rect(surface, (38, 89, 173), (W // 2 - 21, 32, 42, 26))
        pygame.draw.circle(surface, (255, 255, 255), (W // 2, 45), 7)
    elif art_type == "flood":
        pygame.draw.rect(surface, (45, 76, 102), (8, 76, W - 16, 56))
        for x in range(16, W - 24, 36):
            pygame.draw.rect(surface, (108, 180, 232), (x, 92, 24, 5))
            pygame.draw.rect(surface, (108, 180, 232), (x + 10, 108, 24, 5))
    else:
        pygame.draw.rect(surface, (242, 223, 179), (60, 22, W - 120, H - 44))
        pygame.draw.rect(surface, (184, 50, 39), (46, 18, 14, H - 36))
        pygame.draw.rect(surface, (184, 50, 39), (W - 60, 18, 14, H - 36))
        pygame.draw.rect(surface, (184, 50, 39), (W - 102, H - 54, 24, 24))
        pygame.draw.rect(surface, (58, 42, 24), (82, 36, W - 180, 6))
        pygame.draw.rect(surface, (58, 42, 24), (82, 52, W - 160, 6))
        pygame.draw.rect(surface, (58, 42, 24), (82, 68, W - 200, 6))
