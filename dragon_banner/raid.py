# Autoplayed North & South style Supply Caravan Raid & Small Town Raid engine
import math
import random
from typing import Any, Callable, Dict, Optional

import pygame

from .audio import SFX
from .fx import FX_RNG


class NorthSouthRaid:
    def __init__(self) -> None:
        self.active = False
        self.st: Optional[Dict[str, Any]] = None
        self._font_9: Optional[pygame.font.Font] = None
        self._font_10: Optional[pygame.font.Font] = None
        self._font_11: Optional[pygame.font.Font] = None
        self._font_12: Optional[pygame.font.Font] = None
        self._coin_fx: list = []
        self._fx_layer = pygame.Surface((680, 260), pygame.SRCALPHA)

    def _ensure_fonts(self) -> None:
        if self._font_9 is None:
            self._font_9 = pygame.font.SysFont("couriernew,consolas,monospace", 9, bold=True)
            self._font_10 = pygame.font.SysFont("couriernew,consolas,monospace", 10, bold=True)
            self._font_11 = pygame.font.SysFont("couriernew,consolas,monospace", 11, bold=True)
            self._font_12 = pygame.font.SysFont("couriernew,consolas,monospace", 12, bold=True)

    def start(
        self,
        pending: Dict[str, Any],
        on_update_hud: Callable[[Dict[str, Any]], None],
        on_finish: Callable[[Dict[str, Any]], None],
    ) -> None:
        self.stop()
        self.active = True
        self._coin_fx = []

        total_raiders = pending["raiders"].get("inf", 0) + pending["raiders"].get("arc", 0) + pending["raiders"].get("cav", 0)
        total_def = pending["defenders"].get("inf", 0) + pending["defenders"].get("arc", 0)

        intensity_roll = random.random()
        is_ambush = intensity_roll < 0.28
        is_light = intensity_roll > 0.72
        guard_scale = 0.55 if is_ambush else (1.35 if is_light else 0.85)

        if pending["raidType"] == "caravan":
            wagons = []
            for i in range(4):
                hp = round((26 + random.randint(0, 23)) * (1.25 if is_ambush else 1.0))
                loot_val = (24 + random.randint(0, 19)) if i == 3 else (10 + random.randint(0, 21))
                wagons.append({
                    "idx": i,
                    "x": 250 + i * 88,
                    "y": 162,
                    "hp": hp,
                    "maxHp": hp,
                    "lootVal": loot_val,
                    "looted": False,
                    "guardCd": round((18 + random.randint(0, 23)) * guard_scale),
                    "guardRate": round((42 + random.randint(0, 25)) * guard_scale),
                })
        else:
            labels = ["MARKET STALL", "TEA HOUSE", "TOWN TREASURY"]
            wagons = []
            for i in range(3):
                hp = round((28 + random.randint(0, 25)) * (1.25 if is_ambush else 1.0))
                loot_val = (25 + random.randint(0, 21)) if i == 2 else (12 + random.randint(0, 19))
                wagons.append({
                    "idx": i,
                    "x": 280 + i * 135,
                    "y": 164,
                    "hp": hp,
                    "maxHp": hp,
                    "lootVal": loot_val,
                    "looted": False,
                    "guardCd": round((20 + random.randint(0, 23)) * guard_scale),
                    "guardRate": round((44 + random.randint(0, 25)) * guard_scale),
                    "label": labels[i],
                })

        from_right = random.random() < 0.4
        if from_right:
            wagons.reverse()

        self.st = {
            "pending": pending,
            "onUpdateHUD": on_update_hud,
            "onFinish": on_finish,
            "tick": 0,
            "maxTicks": (280 + random.randint(0, 139)) if is_ambush else (340 + random.randint(0, 259)),
            "isAmbush": is_ambush,
            "raiderX": 625.0 if from_right else 115.0,
            "raiderY": 184.0,
            "fromRight": from_right,
            "raidersHp": max(14, total_raiders),
            "raidersStart": max(14, total_raiders),
            "defHp": max(12, total_def),
            "raiderCd": 18 + random.randint(0, 11),
            "raiderSpd": 1.4 + random.random() * 0.6,
            "wagons": wagons,
            "loot": 0,
            "projectiles": [],
            "sparks": [],
            "finished": False,
        }
        on_update_hud({
            "raidersLeft": self.st["raidersHp"],
            "loot": 0,
            "wagonsLeft": len(wagons),
            "totalWagons": len(wagons),
        })

    def stop(self) -> None:
        self.active = False

    def update(self) -> None:
        if not self.active or not self.st or self.st["finished"]:
            return
        st = self.st
        st["tick"] += 1

        target_wagon = next((w for w in st["wagons"] if not w["looted"]), None)
        if not target_wagon:
            self.finish_raid(True)
            return

        goal_x = target_wagon["x"] + (18 if st["fromRight"] else -18)
        goal_y = 194 if st["pending"]["raidType"] == "caravan" else 182
        if abs(st["raiderX"] - goal_x) > 4:
            st["raiderX"] += st["raiderSpd"] if st["raiderX"] < goal_x else -st["raiderSpd"]
        if abs(st["raiderY"] - goal_y) > 2:
            st["raiderY"] += 0.8 if st["raiderY"] < goal_y else -0.8

        if st["raiderCd"] > 0:
            st["raiderCd"] -= 1
        elif abs(st["raiderX"] - goal_x) <= 34:
            st["raiderCd"] = 22 + random.randint(0, 13)
            dmg = max(6, round(st["raidersHp"] * (0.55 + random.random() * 0.5)))
            target_wagon["hp"] = max(0, target_wagon["hp"] - dmg)
            st["sparks"].append({"x": target_wagon["x"], "y": target_wagon["y"] - 10, "life": 16, "text": f"-{dmg}"})
            SFX.clash()

            if target_wagon["hp"] <= 0 and not target_wagon["looted"]:
                target_wagon["looted"] = True
                empty = random.random() < 0.12
                gold_chunk = 0 if empty else target_wagon["lootVal"]
                st["loot"] += gold_chunk
                st["sparks"].append({
                    "x": target_wagon["x"],
                    "y": target_wagon["y"] - 26,
                    "life": 28,
                    "text": "EMPTY!" if empty else f"+{gold_chunk}g!",
                })
                if not empty:
                    SFX.recruit()

        for w in st["wagons"]:
            if w["looted"]:
                continue
            if w["guardCd"] > 0:
                w["guardCd"] -= 1
            elif abs(w["x"] - st["raiderX"]) < 230:
                w["guardCd"] = w["guardRate"] + random.randint(0, 19)
                st["projectiles"].append({
                    "x1": w["x"], "y1": w["y"] - 12,
                    "x2": st["raiderX"], "y2": st["raiderY"],
                    "t": 0.0,
                })
                SFX.volley()

        for i in range(len(st["projectiles"]) - 1, -1, -1):
            pr = st["projectiles"][i]
            pr["t"] += 0.055
            if pr["t"] >= 1.0:
                dodge_chance = 0.14 if st["isAmbush"] else 0.25
                if random.random() < dodge_chance:
                    st["sparks"].append({"x": st["raiderX"], "y": st["raiderY"] - 12, "life": 12, "text": "DODGE!"})
                else:
                    loss = (2 if st["isAmbush"] else 1) + (1 if random.random() < 0.45 else 0)
                    st["raidersHp"] = max(0, st["raidersHp"] - loss)
                    st["sparks"].append({"x": st["raiderX"], "y": st["raiderY"] - 12, "life": 12, "text": f"-{loss}"})
                st["projectiles"].pop(i)

        for i in range(len(st["sparks"]) - 1, -1, -1):
            st["sparks"][i]["life"] -= 1
            if st["sparks"][i]["life"] <= 0:
                st["sparks"].pop(i)

        if st["tick"] % 8 == 0:
            st["onUpdateHUD"]({
                "raidersLeft": st["raidersHp"],
                "loot": st["loot"],
                "wagonsLeft": sum(1 for w in st["wagons"] if not w["looted"]),
                "totalWagons": len(st["wagons"]),
            })

        if st["raidersHp"] <= 0 or st["tick"] >= st["maxTicks"]:
            self.finish_raid(st["loot"] > 0)

    def fast_resolve(self) -> None:
        st = self.st
        if not st or st["finished"]:
            return
        rem_ticks = st["maxTicks"] - st["tick"]
        while st["raidersHp"] > 0 and rem_ticks > 40 and any(not w["looted"] for w in st["wagons"]):
            w = next(x for x in st["wagons"] if not x["looted"])
            cost_ticks = 55 + random.randint(0, 54)
            rem_ticks -= cost_ticks
            loss = 2 + random.randint(0, 4)
            st["raidersHp"] = max(0, st["raidersHp"] - loss)
            if st["raidersHp"] > 0 and rem_ticks > 0 and random.random() < 0.85:
                w["looted"] = True
                w["hp"] = 0
                if random.random() >= 0.12:
                    st["loot"] += w["lootVal"]
            else:
                break
        self.finish_raid(st["loot"] > 0)

    def finish_raid(self, success: bool) -> None:
        st = self.st
        if not st or st["finished"]:
            return
        st["finished"] = True
        self.stop()

        ratio = st["raidersHp"] / max(1, st["raidersStart"])
        r = st["pending"]["raiders"]
        raiders_end = {
            "inf": round(r.get("inf", 0) * ratio),
            "arc": round(r.get("arc", 0) * ratio),
            "cav": round(r.get("cav", 0) * ratio),
        }
        st["onFinish"]({
            "kind": "raid",
            "raidType": st["pending"]["raidType"],
            "atkFaction": st["pending"]["atkFaction"],
            "defFaction": st["pending"]["defFaction"],
            "fromId": st["pending"].get("fromId"),
            "targetId": st["pending"]["targetId"],
            "targetName": st["pending"]["targetName"],
            "villageName": st["pending"].get("villageName"),
            "isBanditEvent": st["pending"].get("isBanditEvent", False),
            "raidersEnd": raiders_end,
            "loot": st["loot"],
            "success": success,
        })

    def render(self, surface: pygame.Surface) -> None:
        st = self.st
        if not st:
            return
        self._ensure_fonts()
        W, H = surface.get_size()
        is_caravan = st["pending"]["raidType"] == "caravan"

        surface.fill((77, 74, 50) if is_caravan else (58, 54, 48))
        pygame.draw.rect(surface, (43, 70, 104) if is_caravan else (34, 46, 72), (0, 0, W, 88))

        if is_caravan:
            scroll = (st["tick"] * 2.2) % W
            for x in range(-80, W + 80, 90):
                px = int(((x - scroll + W * 2) % (W + 90)) - 45)
                pygame.draw.rect(surface, (43, 64, 42), (px, 66, 12, 22))
                pygame.draw.polygon(surface, (43, 64, 42), [(px - 10, 74), (px + 6, 44), (px + 22, 74)])
            pygame.draw.rect(surface, (122, 100, 67), (0, 145, W, 56))
            for x in range(0, W + 40, 40):
                rx = int(((x - scroll * 1.4 + W * 2) % (W + 40)) - 20)
                pygame.draw.rect(surface, (92, 74, 48), (rx, 170, 18, 4))

            lead_w = st["wagons"][-1]
            pygame.draw.rect(surface, (92, 59, 30), (lead_w["x"] + 48, 154, 24, 12))
            pygame.draw.rect(surface, (92, 59, 30), (lead_w["x"] + 68, 146, 8, 10))

            for w in st["wagons"]:
                wr = pygame.Rect(w["x"] - 28, w["y"] - 14, 56, 26)
                pygame.draw.rect(surface, (61, 56, 50) if w["looted"] else (138, 90, 43), wr)
                pygame.draw.rect(surface, (85, 85, 85) if w["looted"] else (214, 168, 79), wr, 2)
                pygame.draw.circle(surface, (43, 29, 18), (w["x"] - 16, w["y"] + 14), 7)
                pygame.draw.circle(surface, (43, 29, 18), (w["x"] + 16, w["y"] + 14), 7)
                if not w["looted"]:
                    gcol = (218, 172, 44) if st["pending"]["defFaction"] == "qing" else ((220, 63, 56) if st["pending"]["defFaction"] == "ming" else (123, 131, 140))
                    pygame.draw.rect(surface, gcol, (w["x"] - 3, w["y"] - 24, 7, 10))
                    pygame.draw.rect(surface, (242, 198, 160), (w["x"] - 2, w["y"] - 29, 5, 5))
        else:
            pygame.draw.rect(surface, (84, 76, 67), (0, 152, W, 62))
            pygame.draw.rect(surface, (107, 66, 38), (28, 92, 16, 85))
            for i, w in enumerate(st["wagons"]):
                bw = 84 if i == 2 else 68
                bh = 64 if i == 2 else 48
                bcol = (59, 53, 48) if w["looted"] else ((122, 43, 36) if i == 2 else (110, 78, 50))
                pygame.draw.rect(surface, bcol, (w["x"] - bw // 2, 148 - bh, bw, bh))
                roof = [
                    (w["x"] - bw // 2 - 8, 148 - bh),
                    (w["x"], 148 - bh - 18),
                    (w["x"] + bw // 2 + 8, 148 - bh),
                ]
                pygame.draw.polygon(surface, (43, 48, 58), roof)
                if not w["looted"]:
                    pygame.draw.rect(surface, (255, 77, 77), (w["x"] - 3, 148 - bh + 4, 6, 8))
                    gcol = (218, 172, 44) if st["pending"]["defFaction"] == "qing" else ((220, 63, 56) if st["pending"]["defFaction"] == "ming" else (123, 131, 140))
                    pygame.draw.rect(surface, gcol, (w["x"] - 4, 152, 8, 12))
                    pygame.draw.rect(surface, (242, 198, 160), (w["x"] - 3, 147, 6, 5))
                lbl = self._font_9.render(w["label"], True, (255, 232, 163))
                surface.blit(lbl, (w["x"] - bw // 2 + 4, 148 - bh - 31))

        # Raiders
        r_col = (
            (218, 172, 44) if st["pending"]["atkFaction"] == "qing"
            else ((220, 63, 56) if st["pending"]["atkFaction"] == "ming" else (123, 131, 140))
        )
        bob = 0 if (st["tick"] % 10 < 5) else -2
        for i in range(3):
            rx = int(st["raiderX"] - i * 20)
            ry = int(st["raiderY"] + (i % 2) * 8 + bob)
            pygame.draw.rect(surface, (107, 68, 35), (rx - 7, ry + 3, 14, 6))
            pygame.draw.rect(surface, r_col, (rx - 2, ry - 4, 6, 8))
            pygame.draw.rect(surface, (255, 216, 77), (rx + 2, ry - 10, 2, 10))
        rlbl = self._font_10.render(f"RAIDERS:{st['raidersHp']}", True, (255, 255, 255))
        surface.blit(rlbl, (int(st["raiderX"] - 24), int(st["raiderY"] - 24)))

        self._fx_layer.fill((0, 0, 0, 0))
        for w in st["wagons"]:
            if not w["looted"]:
                continue
            wy_base = w["y"] - 14 if is_caravan else 112
            # Smoke puffs rising above looted wagon/building
            s_off = (st["tick"] + w["idx"] * 7) % 24
            pygame.draw.circle(self._fx_layer, (190, 195, 205, max(20, 125 - s_off * 4)), (w["x"] - 4, wy_base - 8 - s_off), 5)
            pygame.draw.circle(self._fx_layer, (175, 180, 190, max(20, 110 - s_off * 4)), (w["x"] + 6, wy_base - 14 - s_off), 4)
            # Flickering flames
            for fi in range(3):
                fh = 5 + FX_RNG.randint(0, 5)
                fx_x = w["x"] - 12 + fi * 10 + FX_RNG.randint(-1, 1)
                fcol = (255, 110, 32) if fi % 2 == 0 else (255, 214, 62)
                pygame.draw.rect(surface, fcol, (fx_x, wy_base - fh + 2, 5, fh))

        for pr in st["projectiles"]:
            px = pr["x1"] + (pr["x2"] - pr["x1"]) * pr["t"]
            py = pr["y1"] + (pr["y2"] - pr["y1"]) * pr["t"] - math.sin(pr["t"] * math.pi) * 20
            pygame.draw.rect(surface, (255, 209, 102), (int(px - 3), int(py - 1), 7, 2))

        for sp in st["sparks"]:
            if sp["text"].endswith("g!") and sp["life"] >= 26 and not sp.get("_coinSpawned"):
                sp["_coinSpawned"] = True
                for _ in range(8):
                    if len(self._coin_fx) < 40:
                        self._coin_fx.append({
                            "x": float(sp["x"]),
                            "y": float(sp["y"] - 10),
                            "vx": (FX_RNG.random() - 0.5) * 3.2,
                            "vy": -1.8 - FX_RNG.random() * 1.6,
                            "life": 24,
                        })
            scol = (123, 227, 158) if "g" in sp["text"] else (255, 223, 107)
            stxt = self._font_12.render(sp["text"], True, scol)
            surface.blit(stxt, (int(sp["x"] - 14), int(sp["y"] - (20 - sp["life"]) * 0.5 - 12)))

        for i in range(len(self._coin_fx) - 1, -1, -1):
            cp = self._coin_fx[i]
            cp["life"] -= 1
            if cp["life"] <= 0:
                self._coin_fx.pop(i)
                continue
            cp["x"] += cp["vx"]
            cp["y"] += cp["vy"]
            cp["vy"] += 0.16
            pygame.draw.rect(surface, (255, 224, 92), (int(cp["x"]), int(cp["y"]), 3, 3))

        surface.blit(self._fx_layer, (0, 0))

        title = (
            f"SUPPLY CARAVAN RAID • {st['pending']['targetName'].upper()}"
            if is_caravan
            else f"LOOT VILLAGE • {(st['pending'].get('villageName') or st['pending']['targetName']).upper()}"
        )
        tsurf = self._font_11.render(title, True, (255, 232, 163))
        bg = pygame.Surface((tsurf.get_width() + 14, 18), pygame.SRCALPHA)
        bg.fill((8, 12, 22, 216))
        surface.blit(bg, (8, 8))
        surface.blit(tsurf, (15, 11))
