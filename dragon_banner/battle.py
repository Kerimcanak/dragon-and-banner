# Real-time North & South style tactical battle & siege engine
import math
import random
from typing import Any, Callable, Dict, List, Optional

import pygame

from .audio import SFX
from .data import TERRAIN, TROOPS
from .engine import GameEngine, js_round
from .fx import FX_RNG


def get_obstacles(terrain: str) -> Dict[str, Any]:
    if terrain == "river":
        return {"riverX": [314, 366], "bridges": [[96, 134], [194, 232]], "rocks": []}
    if terrain == "mountain":
        return {
            "riverX": None,
            "bridges": [],
            "rocks": [
                {"x": 280, "y": 78, "w": 58, "h": 48},
                {"x": 345, "y": 176, "w": 62, "h": 52},
            ],
        }
    return {"riverX": None, "bridges": [], "rocks": []}


def is_blocked(x: float, y: float, obs: Dict[str, Any], is_siege_wall_active: bool) -> bool:
    if x < 22 or x > 658 or y < 74 or y > 246:
        return True
    if is_siege_wall_active and x > 542:
        return True
    if obs["riverX"] and obs["riverX"][0] <= x <= obs["riverX"][1]:
        on_bridge = any(by1 <= y <= by2 for by1, by2 in obs["bridges"])
        if not on_bridge:
            return True
    for r in obs["rocks"]:
        if r["x"] <= x <= r["x"] + r["w"] and r["y"] <= y <= r["y"] + r["h"]:
            return True
    return False


def make_squads(army: Dict[str, int], faction: str, side: str, start_x: float) -> List[Dict[str, Any]]:
    dir_v = 1 if side == "left" else -1
    base = [
        {"type": "inf", "y": 112.0, "speed": 0.55, "range": 128, "cdMax": 72},
        {"type": "arc", "y": 162.0, "speed": 0.45, "range": 255, "cdMax": 85},
        {"type": "cav", "y": 212.0, "speed": 1.05, "range": 44, "cdMax": 52},
    ]
    squads = []
    for b in base:
        sx = start_x - 38 * dir_v if b["type"] == "arc" else (start_x + 20 * dir_v if b["type"] == "cav" else start_x)
        squads.append({
            **b,
            "faction": faction,
            "side": side,
            "dir": dir_v,
            "x": float(sx),
            "y": b["y"],
            "tx": None,
            "ty": None,
            "count": int(army.get(b["type"], 0)),
            "cd": random.randint(0, 14),
            "hitFlash": 0,
        })
    return squads


class NorthSouthBattle:
    def __init__(self, engine: GameEngine) -> None:
        self.engine = engine
        self.active = False
        self.state: Optional[Dict[str, Any]] = None
        self._font_10: Optional[pygame.font.Font] = None
        self._font_11: Optional[pygame.font.Font] = None
        self._fx_layer = pygame.Surface((680, 260), pygame.SRCALPHA)
        self._hills_surf = pygame.Surface((680, 74), pygame.SRCALPHA)
        pygame.draw.polygon(self._hills_surf, (20, 35, 25, 115), [(0, 68), (180, 44), (360, 68), (520, 46), (680, 68)])
        self._prev_pos: Dict[Tuple[str, str], Tuple[float, float]] = {}
        self._weather_pts: List[Dict[str, Any]] = []

    def _ensure_fonts(self) -> None:
        if self._font_10 is None:
            self._font_10 = pygame.font.SysFont("couriernew,consolas,monospace", 10, bold=True)
            self._font_11 = pygame.font.SysFont("couriernew,consolas,monospace", 11, bold=True)

    def start(
        self,
        pending: Dict[str, Any],
        player_faction: str,
        on_update_hud: Callable[[Dict[str, Any]], None],
        on_finish: Callable[[Dict[str, Any]], None],
    ) -> None:
        self.stop()
        self.active = True
        player_side = "left" if pending["atkFaction"] == player_faction else "right"
        obs = get_obstacles(pending["terrain"])
        left_squads = make_squads(pending["atkArmy"], pending["atkFaction"], "left", 95)
        right_squads = make_squads(pending["defArmy"], pending["defFaction"], "right", 585)

        w_pick = FX_RNG.choice(["clear", "clear", "rain", "snow", "fog", "wind"])
        if w_pick == "snow" and pending.get("terrain") not in ("steppe", "mountain", "fortress"):
            w_pick = "clear"

        self._prev_pos = {}
        self._weather_pts = []
        if w_pick == "rain":
            self._weather_pts = [{"x": FX_RNG.random() * 680, "y": FX_RNG.random() * 260, "spd": 4.5 + FX_RNG.random() * 2.0} for _ in range(55)]
        elif w_pick == "snow":
            self._weather_pts = [{"x": FX_RNG.random() * 680, "y": FX_RNG.random() * 260, "spd": 0.5 + FX_RNG.random() * 0.5, "ph": FX_RNG.random() * 6.28} for _ in range(45)]
        elif w_pick == "wind":
            self._weather_pts = [{"x": FX_RNG.random() * 680, "y": FX_RNG.random() * 260, "spd": 5.0 + FX_RNG.random() * 3.0, "len": 16 + FX_RNG.randint(0, 16)} for _ in range(18)]

        self.state = {
            "pending": pending,
            "playerFaction": player_faction,
            "playerSide": player_side,
            "onUpdateHUD": on_update_hud,
            "onFinish": on_finish,
            "obs": obs,
            "leftSquads": left_squads,
            "rightSquads": right_squads,
            "wall": pending["wall"],
            "maxWall": pending["maxWall"],
            "selectedType": "inf",
            "autoPlay": True,
            "projectiles": [],
            "sparks": [],
            "tick": 0,
            "wallCd": 65,
            "shakeFrames": 0,
            "breachShown": False,
            "finished": False,
            "fxWeather": w_pick,
            "fx": [],
            "fxTimer": 0,
        }
        self.pick_first_alive_squad()
        on_update_hud(self.get_hud_snapshot())

    def stop(self) -> None:
        self.active = False

    def pick_first_alive_squad(self) -> None:
        st = self.state
        if not st:
            return
        my_squads = st["leftSquads"] if st["playerSide"] == "left" else st["rightSquads"]
        cur = next((s for s in my_squads if s["type"] == st["selectedType"] and s["count"] > 0), None)
        if not cur:
            alive = next((s for s in my_squads if s["count"] > 0), None)
            if alive:
                st["selectedType"] = alive["type"]

    def handle_key(self, key: int) -> None:
        if not self.active or not self.state or self.state["finished"]:
            return
        if key == pygame.K_1:
            self.select_squad("inf")
        elif key == pygame.K_2:
            self.select_squad("arc")
        elif key == pygame.K_3:
            self.select_squad("cav")
        elif key == pygame.K_SPACE:
            self.trigger_manual_attack()

    def handle_canvas_click(self, mx: float, my: float) -> None:
        if not self.active or not self.state or self.state["finished"]:
            return
        st = self.state
        my_squads = st["leftSquads"] if st["playerSide"] == "left" else st["rightSquads"]
        clicked_self = next((s for s in my_squads if s["count"] > 0 and math.hypot(mx - s["x"], my - s["y"]) < 20), None)
        if clicked_self:
            self.select_squad(clicked_self["type"])
            SFX.voice_select()
            return
        sel = next((s for s in my_squads if s["type"] == st["selectedType"] and s["count"] > 0), None)
        if sel:
            sel["tx"] = mx
            sel["ty"] = max(76.0, min(242.0, my))
            SFX.voice_ack()

    def select_squad(self, s_type: str) -> None:
        st = self.state
        if not st:
            return
        my_squads = st["leftSquads"] if st["playerSide"] == "left" else st["rightSquads"]
        target = next((s for s in my_squads if s["type"] == s_type and s["count"] > 0), None)
        if target:
            st["selectedType"] = s_type
            st["onUpdateHUD"](self.get_hud_snapshot())

    def toggle_auto_play(self) -> bool:
        if not self.state:
            return False
        self.state["autoPlay"] = not self.state["autoPlay"]
        return self.state["autoPlay"]

    def trigger_manual_attack(self) -> None:
        st = self.state
        if not st or st["finished"]:
            return
        my_squads = st["leftSquads"] if st["playerSide"] == "left" else st["rightSquads"]
        sel = next((s for s in my_squads if s["type"] == st["selectedType"] and s["count"] > 0), None)
        if not sel:
            return
        enemies = st["rightSquads"] if st["playerSide"] == "left" else st["leftSquads"]
        siege_active = self.is_siege_layer_active()
        if sel["cd"] <= 8:
            sel["cd"] = 0
            self.fire_or_strike(sel, enemies, siege_active, True)

    def is_siege_layer_active(self) -> bool:
        st = self.state
        if not st:
            return False
        right_alive = any(s["count"] > 0 for s in st["rightSquads"])
        return not right_alive and st["wall"] > 0

    def get_hud_snapshot(self) -> Dict[str, Any]:
        st = self.state
        assert st is not None
        def sum_sq(arr):
            return {"inf": arr[0]["count"], "arc": arr[1]["count"], "cav": arr[2]["count"]}
        return {
            "atk": sum_sq(st["leftSquads"]),
            "def": sum_sq(st["rightSquads"]),
            "wall": st["wall"],
            "maxWall": st["maxWall"],
            "selectedType": st["selectedType"],
            "siegeActive": self.is_siege_layer_active(),
            "autoPlay": st["autoPlay"],
        }

    def update(self, pressed_keys) -> None:
        if not self.active or not self.state or self.state["finished"]:
            return
        st = self.state
        st["tick"] += 1
        siege_active = self.is_siege_layer_active()
        obs = st["obs"]

        my_squads = st["leftSquads"] if st["playerSide"] == "left" else st["rightSquads"]
        enemy_squads = st["rightSquads"] if st["playerSide"] == "left" else st["leftSquads"]

        for sq in my_squads:
            if sq["count"] <= 0:
                continue
            if sq["hitFlash"] > 0:
                sq["hitFlash"] -= 1
            if sq["cd"] > 0:
                sq["cd"] -= 1

            if not st["autoPlay"] and sq["type"] == st["selectedType"]:
                dx, dy = 0.0, 0.0
                if pressed_keys[pygame.K_w] or pressed_keys[pygame.K_UP]:
                    dy -= 1
                if pressed_keys[pygame.K_s] or pressed_keys[pygame.K_DOWN]:
                    dy += 1
                if pressed_keys[pygame.K_a] or pressed_keys[pygame.K_LEFT]:
                    dx -= 1
                if pressed_keys[pygame.K_d] or pressed_keys[pygame.K_RIGHT]:
                    dx += 1

                if dx != 0 or dy != 0:
                    sq["tx"] = None
                    sq["ty"] = None
                    length = math.hypot(dx, dy)
                    self.move_squad(sq, (dx / length) * sq["speed"], (dy / length) * sq["speed"], obs, siege_active)
                elif sq["tx"] is not None:
                    self.step_toward_target(sq, obs, siege_active)
            else:
                self.run_squad_ai(sq, enemy_squads, obs, siege_active)
            self.fire_or_strike(sq, enemy_squads, siege_active, False)

        for sq in enemy_squads:
            if sq["count"] <= 0:
                continue
            if sq["hitFlash"] > 0:
                sq["hitFlash"] -= 1
            if sq["cd"] > 0:
                sq["cd"] -= 1
            self.run_squad_ai(sq, my_squads, obs, siege_active)
            self.fire_or_strike(sq, my_squads, siege_active, False)

        if siege_active:
            if st["wallCd"] > 0:
                st["wallCd"] -= 1
            else:
                target = next((s for s in st["leftSquads"] if s["count"] > 0), None)
                if target:
                    st["wallCd"] = 75
                    self.spawn_projectile(565, 92, target["x"], target["y"], "right", "wall", max(4, math.ceil(st["wall"] * 0.08)))
                    SFX.volley()

        for i in range(len(st["projectiles"]) - 1, -1, -1):
            pr = st["projectiles"][i]
            pr["t"] += pr["speed"]
            if pr["t"] >= 1.0:
                self.apply_projectile_hit(pr)
                st["projectiles"].pop(i)

        for i in range(len(st["sparks"]) - 1, -1, -1):
            st["sparks"][i]["life"] -= 1
            if st["sparks"][i]["life"] <= 0:
                st["sparks"].pop(i)

        self.pick_first_alive_squad()
        if st["tick"] % 6 == 0:
            st["onUpdateHUD"](self.get_hud_snapshot())

        left_alive = any(s["count"] > 0 for s in st["leftSquads"])
        right_alive = any(s["count"] > 0 for s in st["rightSquads"])
        if not left_alive or (not right_alive and st["wall"] <= 0):
            self.finish_battle(not right_alive and st["wall"] <= 0 and left_alive)

    def move_squad(self, sq, vx: float, vy: float, obs, siege_active: bool) -> None:
        terr = TERRAIN.get(self.state["pending"]["terrain"], TERRAIN["plains"])
        mod = terr.get(f"{sq['type']}Mod", 1.0)
        nx = sq["x"] + vx * mod
        ny = sq["y"] + vy * mod
        if not is_blocked(nx, sq["y"], obs, siege_active):
            sq["x"] = nx
        if not is_blocked(sq["x"], ny, obs, siege_active):
            sq["y"] = ny
        if abs(vx) > 0.05:
            sq["dir"] = 1 if vx > 0 else -1

    def step_toward_target(self, sq, obs, siege_active: bool) -> None:
        dx = sq["tx"] - sq["x"]
        dy = sq["ty"] - sq["y"]
        dist = math.hypot(dx, dy)
        if dist < 4:
            sq["tx"] = None
            sq["ty"] = None
            return
        self.move_squad(sq, (dx / dist) * sq["speed"], (dy / dist) * sq["speed"], obs, siege_active)

    def run_squad_ai(self, sq, enemies, obs, siege_active: bool) -> None:
        target_x, target_y = None, None
        alive = [e for e in enemies if e["count"] > 0]
        if alive:
            if sq["type"] == "cav":
                arc_t = next((e for e in alive if e["type"] == "arc"), None)
                chosen = arc_t or alive[0]
                target_x, target_y = chosen["x"], chosen["y"]
            else:
                alive.sort(key=lambda e: math.hypot(e["x"] - sq["x"], e["y"] - sq["y"]))
                target_x, target_y = alive[0]["x"], alive[0]["y"]
        elif siege_active and sq["side"] == "left":
            target_x, target_y = 540.0, 166.0

        if target_x is None:
            return

        dist = math.hypot(target_x - sq["x"], target_y - sq["y"])
        if siege_active and sq["side"] == "left":
            desired = 165 if sq["type"] == "arc" else (45 if sq["type"] == "inf" else 14)
        else:
            desired = 185 if sq["type"] == "arc" else (95 if sq["type"] == "inf" else 26)

        goal_x, goal_y = target_x, target_y
        if obs["riverX"] and (
            (sq["x"] < obs["riverX"][0] and target_x > obs["riverX"][1])
            or (sq["x"] > obs["riverX"][1] and target_x < obs["riverX"][0])
        ):
            b0 = (obs["bridges"][0][0] + obs["bridges"][0][1]) / 2
            b1 = (obs["bridges"][1][0] + obs["bridges"][1][1]) / 2
            b = b0 if abs(sq["y"] - obs["bridges"][0][0]) < abs(sq["y"] - obs["bridges"][1][0]) else b1
            goal_x = (obs["riverX"][0] + obs["riverX"][1]) / 2
            goal_y = b

        if dist > desired:
            dx = goal_x - sq["x"]
            dy = goal_y - sq["y"]
            d = max(1.0, math.hypot(dx, dy))
            self.move_squad(sq, (dx / d) * sq["speed"] * 0.9, (dy / d) * sq["speed"] * 0.9, obs, siege_active)

    def fire_or_strike(self, sq, enemies, siege_active: bool, is_manual_boost: bool) -> None:
        if sq["cd"] > 0:
            return
        st = self.state
        alive = [e for e in enemies if e["count"] > 0]
        if alive:
            alive.sort(key=lambda e: math.hypot(e["x"] - sq["x"], e["y"] - sq["y"]))
            tgt = alive[0]
            dist = math.hypot(tgt["x"] - sq["x"], tgt["y"] - sq["y"])
            if dist <= sq["range"]:
                sq["cd"] = sq["cdMax"]
                spec = TROOPS[sq["type"]]
                counter = spec["counters"].get(tgt["type"], 1.0)
                boost = 1.35 if is_manual_boost else 1.0
                dmg = max(1, js_round(sq["count"] * 0.11 * spec["atk"] * counter * boost))

                if sq["type"] == "cav":
                    tgt["count"] = max(0, tgt["count"] - dmg)
                    tgt["hitFlash"] = 10
                    st["sparks"].append({"x": tgt["x"], "y": tgt["y"], "life": 12, "text": f"-{dmg}"})
                    if dmg >= 10:
                        st["shakeFrames"] = 6
                        st["sparks"].append({"x": sq["x"], "y": sq["y"] - 18, "life": 18, "text": "CHARGE!"})
                        SFX.hoofbeat()
                    else:
                        SFX.clash()
                else:
                    self.spawn_projectile(sq["x"], sq["y"], tgt["x"], tgt["y"], sq["side"], sq["type"], dmg)
                    SFX.volley()
                return

        if siege_active and sq["side"] == "left" and abs(542 - sq["x"]) <= sq["range"] + 14:
            sq["cd"] = sq["cdMax"]
            spec = TROOPS[sq["type"]]
            boost = 1.35 if is_manual_boost else 1.0
            wall_dmg = max(2, js_round(sq["count"] * 0.16 * spec["siegeAtk"] * boost))
            if sq["type"] == "cav":
                prev_wall = st["wall"]
                st["wall"] = max(0, st["wall"] - wall_dmg)
                st["shakeFrames"] = 5
                st["sparks"].append({"x": 562, "y": 162, "life": 14, "text": f"-{wall_dmg} WALL"})
                if not st["breachShown"] and prev_wall > 0 and st["maxWall"] > 0 and st["wall"] <= st["maxWall"] * 0.3:
                    st["breachShown"] = True
                    st["sparks"].append({"x": 560, "y": 122, "life": 26, "text": "BREACH!"})
                SFX.cannon()
            else:
                self.spawn_projectile(sq["x"], sq["y"], 565, 165, "left", sq["type"], wall_dmg, True)
                SFX.siege_hit()

    def spawn_projectile(self, x1, y1, x2, y2, side: str, kind: str, dmg: int, hits_wall: bool = False) -> None:
        self.state["projectiles"].append({
            "x1": x1, "y1": y1, "x2": x2, "y2": y2,
            "t": 0.0,
            "speed": 0.032 if kind in ("arc", "wall") else 0.052,
            "side": side, "kind": kind, "dmg": dmg, "hitsWall": hits_wall,
        })

    def apply_projectile_hit(self, pr: Dict[str, Any]) -> None:
        st = self.state
        if pr["hitsWall"]:
            prev_wall = st["wall"]
            st["wall"] = max(0, st["wall"] - pr["dmg"])
            st["shakeFrames"] = 6
            st["sparks"].append({"x": 565, "y": 155, "life": 14, "text": f"-{pr['dmg']} WALL"})
            if not st["breachShown"] and prev_wall > 0 and st["maxWall"] > 0 and st["wall"] <= st["maxWall"] * 0.3:
                st["breachShown"] = True
                st["sparks"].append({"x": 560, "y": 118, "life": 26, "text": "BREACH!"})
            SFX.cannon()
            return
        targets = st["rightSquads"] if pr["side"] == "left" else st["leftSquads"]
        hit = next((s for s in targets if s["count"] > 0 and math.hypot(s["x"] - pr["x2"], s["y"] - pr["y2"]) < 34), None)
        if hit:
            slow_mod = 0.88 if (st["pending"].get("rebelSlowdown") and pr["side"] == "left") else 1.0
            final_dmg = max(1, js_round(pr["dmg"] * slow_mod))
            hit["count"] = max(0, hit["count"] - final_dmg)
            hit["hitFlash"] = 10
            st["sparks"].append({"x": hit["x"], "y": hit["y"] - 8, "life": 12, "text": f"-{final_dmg}"})

    def fast_resolve(self) -> None:
        st = self.state
        if not st or st["finished"]:
            return
        snap = self.get_hud_snapshot()
        p = st["pending"]
        temp_prov = {
            "id": p["targetId"],
            "name": p["targetName"],
            "terrain": p["terrain"],
            "owner": p["defFaction"],
            "troops": snap["def"],
            "wall": st["wall"],
            "maxWall": st["maxWall"],
            "neighbors": [],
        }
        sim = self.engine.simulate_battle(p["atkFaction"], p["defFaction"], snap["atk"], temp_prov, None)
        sim["isChaharSecondWave"] = bool(p.get("isChaharSecondWave"))
        st["finished"] = True
        self.stop()
        st["onFinish"](sim)

    def finish_battle(self, attacker_won: bool) -> None:
        st = self.state
        if not st or st["finished"]:
            return
        st["finished"] = True
        snap = self.get_hud_snapshot()
        p = st["pending"]
        report = {
            "atkFaction": p["atkFaction"],
            "defFaction": p["defFaction"],
            "fromId": p.get("fromId"),
            "targetId": p["targetId"],
            "targetName": p["targetName"],
            "terrain": p["terrain"],
            "atkStart": p["atkArmy"],
            "defStart": p["defArmy"],
            "wallStart": p["wall"],
            "maxWall": p["maxWall"],
            "atkEnd": snap["atk"],
            "defEnd": snap["def"],
            "wallEnd": st["wall"],
            "siegeTriggered": p["wall"] > 0,
            "isChaharSecondWave": bool(p.get("isChaharSecondWave")),
            "attackerWon": attacker_won,
            "steps": [],
        }
        self.stop()
        st["onFinish"](report)

    def render(self, surface: pygame.Surface) -> None:
        st = self.state
        if not st:
            return
        self._ensure_fonts()
        W, H = surface.get_size()
        terrain = st["pending"].get("terrain", "plains")
        siege_active = self.is_siege_layer_active()

        ox, oy = 0, 0
        if st["shakeFrames"] > 0:
            st["shakeFrames"] -= 1
            ox = int(round((FX_RNG.random() - 0.5) * 5))
            oy = int(round((FX_RNG.random() - 0.5) * 5))

        sky = {
            "plains": (41, 70, 107), "steppe": (74, 56, 79),
            "mountain": (33, 51, 77), "river": (43, 84, 126), "fortress": (35, 46, 66),
        }
        ground = {
            "plains": (47, 84, 43), "steppe": (97, 83, 52),
            "mountain": (68, 66, 62), "river": (47, 87, 45), "fortress": (60, 59, 56),
        }
        surface.fill(ground.get(terrain, (47, 84, 43)))
        pygame.draw.rect(surface, sky.get(terrain, (41, 70, 107)), (0, 0, W, 68 + oy))

        # Horizon hills (pre-allocated)
        surface.blit(self._hills_surf, (ox, oy))

        # River & Bridges
        if st["obs"]["riverX"]:
            rx1, rx2 = st["obs"]["riverX"]
            pygame.draw.rect(surface, (38, 104, 163), (rx1 + ox, 68 + oy, rx2 - rx1, H - 68))
            for ry in range(80, H, 20):
                pygame.draw.rect(surface, (107, 184, 240), (rx1 + 8 + ((st["tick"] + ry) % 24) + ox, ry + oy, 14, 2))
            for by1, by2 in st["obs"]["bridges"]:
                r = pygame.Rect(rx1 - 6 + ox, by1 + oy, rx2 - rx1 + 12, by2 - by1)
                pygame.draw.rect(surface, (133, 88, 50), r)
                pygame.draw.rect(surface, (69, 42, 20), r, 2)

        # Mountain Boulders
        for r in st["obs"]["rocks"]:
            rr = pygame.Rect(r["x"] + ox, r["y"] + oy, r["w"], r["h"])
            pygame.draw.rect(surface, (92, 89, 84), rr)
            pygame.draw.rect(surface, (135, 130, 123), rr, 2)

        # City Wall
        if st["wall"] > 0:
            wr = pygame.Rect(558 + ox, 60 + oy, 122, H - 60)
            pygame.draw.rect(surface, (92, 87, 79), wr)
            pygame.draw.rect(surface, (163, 153, 139), wr, 2)
            for x in range(558, 680, 22):
                pygame.draw.rect(surface, (110, 104, 95), (x + ox, 48 + oy, 12, 12))
            gate_col = (122, 35, 29) if st["wall"] / max(1, st["maxWall"]) > 0.3 else (24, 16, 12)
            gr = pygame.Rect(560 + ox, 136 + oy, 26, 62)
            pygame.draw.rect(surface, gate_col, gr)
            pygame.draw.rect(surface, (214, 168, 79), gr, 1)

        st["fxTimer"] += 1
        self._fx_layer.fill((0, 0, 0, 0))

        all_sq = sorted([s for s in (*st["leftSquads"], *st["rightSquads"]) if s["count"] > 0], key=lambda s: s["y"])
        for sq in all_sq:
            key = (sq["side"], sq["type"])
            prev = self._prev_pos.get(key)
            moved = prev is not None and math.hypot(sq["x"] - prev[0], sq["y"] - prev[1]) > 0.15
            self._prev_pos[key] = (sq["x"], sq["y"])
            if sq["type"] == "cav" and moved and st["fxTimer"] % 3 == 0 and len(st["fx"]) < 60:
                st["fx"].append({
                    "kind": "dust",
                    "x": sq["x"] - sq["dir"] * 10 + (FX_RNG.random() - 0.5) * 6,
                    "y": sq["y"] + 8 + (FX_RNG.random() - 0.5) * 4,
                    "vx": -sq["dir"] * 0.3,
                    "vy": -0.25,
                    "life": 14,
                    "maxLife": 14,
                })
            if sq["hitFlash"] == 10 and len(st["fx"]) < 60:
                st["fx"].append({
                    "kind": "impact",
                    "x": sq["x"],
                    "y": sq["y"],
                    "life": 12,
                    "maxLife": 12,
                })

            is_sel = not st["autoPlay"] and sq["side"] == st["playerSide"] and sq["type"] == st["selectedType"]
            if is_sel:
                pygame.draw.ellipse(surface, (255, 216, 77), (int(sq["x"] - 22 + ox), int(sq["y"] + 1 + oy), 44, 18), 2)
            self._draw_live_squad(surface, sq, st["tick"], ox, oy)

        # Render & update dust / impact FX
        fx_list = st["fx"]
        for i in range(len(fx_list) - 1, -1, -1):
            fx = fx_list[i]
            fx["life"] -= 1
            if fx["life"] <= 0:
                fx_list.pop(i)
                continue
            frac = fx["life"] / fx["maxLife"]
            if fx["kind"] == "dust":
                fx["x"] += fx["vx"]
                fx["y"] += fx["vy"]
                r = max(2, int(round(5 - frac * 2)))
                pygame.draw.circle(self._fx_layer, (148, 124, 92, int(140 * frac)), (int(fx["x"] + ox), int(fx["y"] + oy)), r)
            else:
                r = int(round(4 + (1.0 - frac) * 14))
                pygame.draw.circle(self._fx_layer, (255, 240, 160, int(190 * frac)), (int(fx["x"] + ox), int(fx["y"] + oy)), r, 2)

        for pr in st["projectiles"]:
            px = pr["x1"] + (pr["x2"] - pr["x1"]) * pr["t"]
            arc = math.sin(pr["t"] * math.pi) * 34 if pr["kind"] in ("arc", "wall") else 0
            py = pr["y1"] + (pr["y2"] - pr["y1"]) * pr["t"] - arc
            pcol = (255, 243, 161) if pr["kind"] == "inf" else (255, 209, 102)
            pygame.draw.rect(surface, pcol, (int(px - 3 + ox), int(py - 1 + oy), 7, 2))

        for sp in st["sparks"]:
            txt = self._font_11.render(sp["text"], True, (255, 223, 107))
            surface.blit(txt, (int(sp["x"] - 10 + ox), int(sp["y"] - (12 - sp["life"]) + oy - 10)))

        # Battle weather overlay
        bw = st.get("fxWeather", "clear")
        if bw == "rain":
            for wp in self._weather_pts:
                wp["y"] = (wp["y"] + wp["spd"]) % H
                wp["x"] = (wp["x"] - 1.2 + W) % W
                pygame.draw.line(self._fx_layer, (165, 210, 255, 130), (int(wp["x"]), int(wp["y"])), (int(wp["x"]) - 2, int(wp["y"]) + 6), 1)
        elif bw == "snow":
            for wp in self._weather_pts:
                wp["y"] = (wp["y"] + wp["spd"]) % H
                wp["x"] = (wp["x"] + math.sin(st["fxTimer"] * 0.05 + wp["ph"]) * 0.4 + W) % W
                pygame.draw.rect(self._fx_layer, (242, 248, 255, 185), (int(wp["x"]), int(wp["y"]), 2, 2))
        elif bw == "fog":
            fx_off = int((st["fxTimer"] * 0.4) % 240) - 120
            pygame.draw.ellipse(self._fx_layer, (218, 230, 242, 38), (fx_off, 95, 340, 64))
            pygame.draw.ellipse(self._fx_layer, (218, 230, 242, 34), (360 - fx_off, 165, 320, 60))
        elif bw == "wind":
            for wp in self._weather_pts:
                wp["x"] = (wp["x"] + wp["spd"]) % W
                pygame.draw.line(self._fx_layer, (235, 244, 255, 85), (int(wp["x"]), int(wp["y"])), (int(wp["x"]) + wp["len"], int(wp["y"]) + 1), 1)

        surface.blit(self._fx_layer, (0, 0))

        label = (
            f"SIEGE LAYER • {st['pending']['targetName'].upper()}"
            if siege_active
            else f"{terrain.upper()} • {st['pending']['targetName'].upper()}"
        )
        lbl_s = self._font_11.render(label, True, (255, 232, 163))
        bg = pygame.Surface((lbl_s.get_width() + 12, 18), pygame.SRCALPHA)
        bg.fill((8, 12, 22, 204))
        surface.blit(bg, (8, 8))
        surface.blit(lbl_s, (14, 11))

    def _draw_live_squad(self, surface: pygame.Surface, sq: Dict, tick: int, ox: int, oy: int) -> None:
        if sq["hitFlash"] > 0:
            body_col = (255, 255, 255)
        elif sq["faction"] == "qing":
            body_col = (218, 172, 44)
        elif sq["faction"] == "ming":
            body_col = (220, 63, 56)
        else:
            body_col = (123, 131, 140)
        trim_col = (255, 244, 180) if sq["faction"] == "qing" else (255, 214, 165)
        bob = 0 if (tick % 12 < 6) else -1
        offsets = [(-8, -4), (8, 0), (-2, 6)]
        n_sprites = min(3, max(1, math.ceil(sq["count"] / 20)))
        for i in range(n_sprites):
            x = int(sq["x"] + offsets[i][0] + ox)
            y = int(sq["y"] + offsets[i][1] + bob + oy)
            if sq["type"] == "cav":
                pygame.draw.rect(surface, (107, 68, 35), (x - 6, y + 3, 12, 6))
                pygame.draw.rect(surface, body_col, (x - 2, y - 3, 5, 7))
                pygame.draw.rect(surface, trim_col, (x + 2 * sq["dir"], y - 8, 2, 9))
            elif sq["type"] == "arc":
                pygame.draw.rect(surface, body_col, (x - 3, y, 6, 8))
                pygame.draw.rect(surface, (242, 198, 160), (x - 2, y - 4, 4, 4))
                arc_r = pygame.Rect(x + 3 * sq["dir"] - 4, y - 1, 8, 8)
                if sq["dir"] > 0:
                    pygame.draw.arc(surface, (214, 168, 79), arc_r, -1.1, 1.1, 2)
                else:
                    pygame.draw.arc(surface, (214, 168, 79), arc_r, 2.0, 4.2, 2)
            else:
                pygame.draw.rect(surface, body_col, (x - 3, y, 6, 8))
                pygame.draw.rect(surface, (242, 198, 160), (x - 2, y - 4, 4, 4))
                pygame.draw.line(surface, (226, 232, 240), (x + 3 * sq["dir"], y + 8), (x + 6 * sq["dir"], y - 8), 2)

        # Faction banner pole above squad
        bx = int(sq["x"] + 12 * sq["dir"] + ox)
        by = int(sq["y"] - 16 + bob + oy)
        pygame.draw.line(surface, (232, 220, 192), (bx, by), (bx, by + 15), 1)
        wave = 1 if (tick % 8 < 4) else 0
        pygame.draw.rect(surface, body_col, (bx + (1 if sq["dir"] > 0 else -7), by + wave, 6, 5))
        pygame.draw.rect(surface, trim_col, (bx + (1 if sq["dir"] > 0 else -7), by + wave, 6, 1))

        lbl = self._font_10.render(f"{sq['type'].upper()}:{sq['count']}", True, (255, 255, 255))
        surface.blit(lbl, (int(sq["x"] - 16 + ox), int(sq["y"] - 22 + oy)))
